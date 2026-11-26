from datetime import time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.catalog.models import Offer, PriceHistory, Product, Store
from apps.integrations import services, tasks
from apps.integrations.adapters.base import RejectedRecord, normalize_record
from apps.integrations.models import ImportRun, ImportSource

from . import factories

pytestmark = pytest.mark.django_db


def make_source(adapter="synthetic", **config):
    store = factories.external_store("syn")
    return ImportSource.objects.create(
        store=store, name="Syn", slug="syn", adapter=adapter, config=config, enabled=True
    )


def test_fixture_import_is_reproducible_and_rejects_invalid_records():
    store = factories.external_store("fx")
    src = ImportSource.objects.create(store=store, name="fx", slug="fx", adapter="fixture", enabled=True)
    run = services.run_import(src)
    assert run.status == "SUCCEEDED" and run.is_complete
    assert (run.found, run.valid, run.created, run.rejected) == (15, 12, 12, 3)
    assert {s["reason"] for s in run.rejected_samples} >= {"precio fuera de rango", "moneda no soportada: EUR"}
    offer = Offer.objects.get(store=store, external_id="FX-001")
    assert offer.price == Decimal("1.15") and offer.product.unit == "l" and offer.product.is_provisional
    assert offer.product.category.parent.name == "Lácteos"

    again = services.run_import(src)
    assert (again.created, again.updated, again.unchanged) == (0, 0, 12)
    assert Offer.objects.filter(store=store).count() == 12
    assert Product.objects.count() == 12


def test_import_twice_does_not_duplicate_and_price_changes_create_history():
    src = make_source(count=1000)
    first = services.run_import(src)
    assert first.created == 1000 and PriceHistory.objects.count() == 0

    src.config = {"count": 1000, "day": 1}
    src.save()
    second = services.run_import(src)
    assert second.created == 0 and second.updated == 50 and second.unchanged == 950
    assert Offer.objects.count() == 1000 and Product.objects.count() == 1000
    assert PriceHistory.objects.count() == 50
    h = PriceHistory.objects.first()
    assert h.source == "import:syn" and h.old_price != h.new_price

    third = services.run_import(src)  # mismos datos: sin cambios, sin nuevo historial
    assert third.updated == 0 and PriceHistory.objects.count() == 50


def test_partial_import_never_marks_offers_absent():
    src = make_source(count=600)
    services.run_import(src)
    unavailable_before = Offer.objects.filter(availability="UNAVAILABLE").count()
    src.config = {"count": 600, "fail_after": 500}
    src.save()
    run = services.run_import(src)
    assert run.status == "PARTIAL" and not run.is_complete and "INCOMPLETE_RUN" in run.alerts
    assert run.found == 500 and run.absent_marked == 0
    assert Offer.objects.filter(availability="UNAVAILABLE").count() == unavailable_before


def test_complete_run_marks_absent_offers_within_thresholds():
    src = make_source(count=1000)
    services.run_import(src)
    src.config = {"count": 1000, "skip_last": 50}  # 5 % ausente < umbral 20 %
    src.save()
    run = services.run_import(src)
    expected = sum(1 for i in range(950, 1000) if i % 13)  # el resto ya estaba agotado
    assert run.status == "SUCCEEDED" and run.absent_marked == expected
    gone = Offer.objects.filter(external_id__gte="SYN-000950")
    assert gone.count() == 50 and all(o.availability == "UNAVAILABLE" for o in gone)
    assert Offer.objects.count() == 1000  # nunca se borran


def test_anomalous_drop_keeps_last_valid_version_and_alerts():
    src = make_source(count=1000)
    services.run_import(src)
    src.config = {"count": 1000, "skip_last": 600}  # 60 % ausente: anómalo
    src.save()
    run = services.run_import(src)
    assert run.status == "PARTIAL" and run.is_complete
    assert {"ANOMALOUS_DROP", "ABSENT_RATIO_EXCEEDED"} <= set(run.alerts)
    assert run.absent_marked == 0
    assert Offer.objects.exclude(availability="UNAVAILABLE").count() >= 900


def test_empty_feed_is_flagged_not_applied():
    src = make_source(count=500)
    services.run_import(src)
    src.config = {"count": 0}
    src.save()
    run = services.run_import(src)
    assert "EMPTY_FEED" in run.alerts and run.absent_marked == 0


def test_import_never_touches_own_inventory_or_own_store():
    own = factories.make_own_offer(price="9.00", stock=7)
    src = make_source(count=100)
    services.run_import(src)
    own.refresh_from_db()
    assert own.price == Decimal("9.00") and own.inventory.stock_on_hand == 7
    with pytest.raises(ValueError):
        services.run_import(ImportSource(store=Store.objects.get(store_type="OWN"), slug="x", adapter="synthetic"))


def test_lock_prevents_concurrent_runs_and_expires_when_stale(settings):
    src = make_source(count=10)
    now = timezone.now()
    ImportRun.objects.create(source=src, status="RUNNING", started_at=now, heartbeat_at=now)
    with pytest.raises(services.ImportAlreadyRunning):
        services.run_import(src)
    ImportRun.objects.update(heartbeat_at=now - timedelta(seconds=settings.IMPORT_LOCK_TTL_SECONDS + 5))
    run = services.run_import(src)  # el lock vencido se libera
    assert run.status == "SUCCEEDED"
    assert ImportRun.objects.filter(status="FAILED", error_summary__contains="lock expirado").count() == 1


def test_scheduling_runs_once_per_day_after_configured_time(monkeypatch):
    src = make_source(count=10)
    src.schedule_time = time(3, 0)
    src.save()
    local = timezone.localtime().replace(hour=2, minute=0)
    assert not tasks._due(src, local)
    local = local.replace(hour=3, minute=5)
    assert tasks._due(src, local)
    services.run_import(src, "SCHEDULED")
    assert not tasks._due(src, timezone.localtime().replace(hour=23, minute=0))


def test_dispatch_skips_disabled_sources(monkeypatch):
    src = make_source(count=10)
    src.enabled = False
    src.schedule_time = time(0, 0)
    src.save()
    sent = []
    monkeypatch.setattr(tasks.run_source_import, "delay", lambda *a, **k: sent.append(a))
    assert tasks.dispatch_due_imports() == 0 and not sent


def test_normalization_rules():
    ok = normalize_record({"external_id": "A", "name": "X", "price": "1.005", "availability": "IN_STOCK", "unit": "LT"})
    assert ok.price == Decimal("1.01") and ok.availability == "AVAILABLE" and ok.unit == "l"
    for bad in (
        {"external_id": "A", "name": "X", "price": "abc"},
        {"external_id": "A", "name": "X", "price": "NaN"},
        {"external_id": "A", "name": "X", "price": "-1"},
        {"external_id": "A", "name": "", "price": "1"},
        {"external_id": "A", "name": "X", "price": "1", "currency": "COP"},
    ):
        with pytest.raises(RejectedRecord):
            normalize_record(bad)
    assert normalize_record({"external_id": "A", "name": "X", "price": "1", "source_url": "javascript:alert(1)"}).source_url == ""


@pytest.mark.slow
def test_volume_48k_offers_twice_no_duplicates():
    src = make_source(count=48000)
    first = services.run_import(src)
    second = services.run_import(src)
    assert first.created == 48000 and second.created == 0
    assert Offer.objects.count() == 48000 and Product.objects.count() == 48000
