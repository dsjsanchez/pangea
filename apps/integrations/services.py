import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from apps.catalog.models import Category, Offer, PriceHistory, Product
from apps.common.alerts import send_alert

from .adapters.base import NormalizedOffer, RejectedRecord, SourceFetchError
from .adapters.registry import get_adapter
from .models import ImportRun, ImportSource

logger = logging.getLogger(__name__)
MAX_REJECTED_SAMPLES = 50
ANALYZE_THRESHOLD = 1000
REJECTED_ALERT_RATIO = 0.2


class ImportAlreadyRunning(Exception):
    pass


class TransientImportError(Exception):
    """Fallo transitorio de la fuente; la tarea Celery reintenta con backoff."""


class LockLost(Exception):
    pass


@dataclass
class Metrics:
    found: int = 0
    valid: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    rejected: int = 0
    rejected_samples: list = field(default_factory=list)

    def reject(self, external_id, reason):
        self.rejected += 1
        if len(self.rejected_samples) < MAX_REJECTED_SAMPLES:
            self.rejected_samples.append({"external_id": str(external_id)[:100], "reason": reason})


# --- Bloqueo por fuente ----------------------------------------------------------
def acquire_lock(source: ImportSource, trigger: str) -> ImportRun:
    now = timezone.now()
    stale = now - timedelta(seconds=settings.IMPORT_LOCK_TTL_SECONDS)
    ImportRun.objects.filter(source=source, status=ImportRun.Status.RUNNING, heartbeat_at__lt=stale).update(
        status=ImportRun.Status.FAILED, finished_at=now, error_summary="lock expirado (corrida sin heartbeat)"
    )
    try:
        with transaction.atomic():
            return ImportRun.objects.create(
                source=source, trigger=trigger, started_at=now, heartbeat_at=now
            )
    except IntegrityError:
        raise ImportAlreadyRunning(source.slug)


def _heartbeat(run: ImportRun, metrics: Metrics) -> None:
    updated = ImportRun.objects.filter(pk=run.pk, status=ImportRun.Status.RUNNING).update(
        heartbeat_at=timezone.now(),
        found=metrics.found,
        valid=metrics.valid,
        created=metrics.created,
        updated=metrics.updated,
        unchanged=metrics.unchanged,
        rejected=metrics.rejected,
    )
    if not updated:
        raise LockLost(run.pk)


# --- Persistencia por lotes -------------------------------------------------------
class _Categories:
    def __init__(self):
        self.cache: dict[tuple, Category] = {}

    def resolve(self, path: tuple[str, ...]) -> Category | None:
        parent = None
        for depth in range(1, len(path) + 1):
            key = path[:depth]
            if key not in self.cache:
                slug = slugify("-".join(key))[:160]
                category, _ = Category.objects.get_or_create(
                    slug=slug, defaults={"name": key[-1], "parent": parent}
                )
                self.cache[key] = category
            parent = self.cache[key]
        return parent


def _internal_sku(source: ImportSource, external_id: str) -> str:
    return f"{source.store.slug}-{external_id}"[:64]


def _process_batch(source: ImportSource, records: list[NormalizedOffer], metrics: Metrics, cats: _Categories):
    now = timezone.now()
    store = source.store
    latest = {r.external_id: r for r in records}  # el último gana dentro del lote
    existing = {o.external_id: o for o in Offer.objects.filter(store=store, external_id__in=list(latest))}

    new_records, changed, unchanged_ids, history = [], [], [], []
    source_tag = f"import:{source.slug}"[:64]
    for external_id, r in latest.items():
        offer = existing.get(external_id)
        if offer is None:
            new_records.append(r)
            continue
        price_changed = offer.price != r.price
        other_changed = offer.availability != r.availability or (r.source_url and offer.source_url != r.source_url)
        if price_changed or other_changed:
            if price_changed:
                history.append(
                    PriceHistory(offer=offer, old_price=offer.price, new_price=r.price, source=source_tag, changed_at=now)
                )
            offer.price, offer.availability = r.price, r.availability
            offer.source_url = r.source_url or offer.source_url
            offer.last_seen_at = offer.updated_at = now
            changed.append(offer)
        else:
            unchanged_ids.append(offer.pk)

    with transaction.atomic():
        if new_records:
            skus = {r.external_id: _internal_sku(source, r.external_id) for r in new_records}
            products = {p.internal_sku: p for p in Product.objects.filter(internal_sku__in=skus.values())}
            fresh = [
                Product(
                    name=r.name,
                    brand=r.brand,
                    unit=r.unit,
                    barcode=r.barcode,
                    internal_sku=skus[r.external_id],
                    category=cats.resolve(r.category_path) if r.category_path else None,
                    is_provisional=True,  # sin correspondencia revisada: no se fusiona por nombre
                )
                for r in new_records
                if skus[r.external_id] not in products
            ]
            for p in Product.objects.bulk_create(fresh):
                products[p.internal_sku] = p
            Offer.objects.bulk_create(
                Offer(
                    product=products[skus[r.external_id]],
                    store=store,
                    external_id=r.external_id,
                    price=r.price,
                    availability=r.availability,
                    source_url=r.source_url,
                    last_seen_at=now,
                    updated_at=now,
                )
                for r in new_records
            )
        if changed:
            Offer.objects.bulk_update(
                changed, ["price", "availability", "source_url", "last_seen_at", "updated_at"], batch_size=1000
            )
        if history:
            PriceHistory.objects.bulk_create(history, batch_size=1000)
        if unchanged_ids:
            Offer.objects.filter(pk__in=unchanged_ids).update(last_seen_at=now)
    metrics.created += len(new_records)
    metrics.updated += len(changed)
    metrics.unchanged += len(unchanged_ids)


# --- Corrida ----------------------------------------------------------------------
def run_import(source: ImportSource, trigger: str = ImportRun.Trigger.MANUAL) -> ImportRun:
    if source.store.store_type != "EXTERNAL":
        raise ValueError("Las importaciones no pueden alimentar la tienda propia.")
    run = acquire_lock(source, trigger)
    started = time.monotonic()
    metrics, cats = Metrics(), _Categories()
    adapter = get_adapter(source.adapter, source.config)
    batch_size = source.batch_size or settings.IMPORT_BATCH_SIZE
    buffer: list[NormalizedOffer] = []
    complete, error, transient = False, "", False

    def flush():
        if buffer:
            _process_batch(source, buffer, metrics, cats)
            buffer.clear()
            _heartbeat(run, metrics)

    try:
        for page in adapter.fetch():
            for record in adapter.parse(page):
                metrics.found += 1
                try:
                    buffer.append(adapter.normalize(record))
                    metrics.valid += 1
                except RejectedRecord as exc:
                    metrics.reject(record.get("external_id", "?") if isinstance(record, dict) else "?", str(exc))
                if len(buffer) >= batch_size:
                    flush()
        flush()
        complete = True
    except SourceFetchError as exc:
        error, transient = f"fuente: {exc}", exc.transient
        if buffer:
            try:
                flush()
            except Exception:
                logger.exception("flush after fetch error failed")
    except LockLost:
        error = "lock perdido: otra corrida tomó el control"
    except Exception as exc:
        logger.exception("import crashed", extra={"source": source.slug})
        error = f"error interno: {exc.__class__.__name__}"

    return _finalize(source, run, metrics, complete, error, transient, started)


def _finalize(source, run, metrics, complete, error, transient, started) -> ImportRun:
    alerts: list[str] = []
    absent_marked = 0
    if complete:
        absent_marked, alerts = _mark_absent(source, run, metrics)
        status = ImportRun.Status.PARTIAL if alerts else ImportRun.Status.SUCCEEDED
    else:
        status = ImportRun.Status.PARTIAL if metrics.valid else ImportRun.Status.FAILED
        alerts.append("INCOMPLETE_RUN")
    if metrics.found and metrics.rejected / metrics.found > REJECTED_ALERT_RATIO:
        alerts.append("HIGH_REJECTION_RATE")

    ImportRun.objects.filter(pk=run.pk).update(
        status=status,
        is_complete=complete,
        finished_at=timezone.now(),
        duration_seconds=round(time.monotonic() - started, 3),
        found=metrics.found,
        valid=metrics.valid,
        created=metrics.created,
        updated=metrics.updated,
        unchanged=metrics.unchanged,
        rejected=metrics.rejected,
        absent_marked=absent_marked,
        error_summary=error[:500],
        rejected_samples=metrics.rejected_samples,
        alerts=alerts,
    )
    run.refresh_from_db()
    if metrics.created + metrics.updated >= ANALYZE_THRESHOLD:
        _analyze_catalog_tables()
    if alerts or status == ImportRun.Status.FAILED:
        send_alert(
            f"import {source.slug} {status}",
            f"alerts={alerts} error={error} found={metrics.found} rejected={metrics.rejected}",
            source=source.slug,
            run_id=run.pk,
        )
    logger.info(
        "import finished",
        extra={"source": source.slug, "run_id": run.pk, "status": status, "found": metrics.found,
               "created_count": metrics.created, "updated_count": metrics.updated, "duration_s": run.duration_seconds},
    )
    if error and transient:
        raise TransientImportError(error)
    return run


def _analyze_catalog_tables() -> None:
    """Tras cargas masivas las estadísticas quedan viejas y el planner elige planes malos (medido: 1 s vs 0.4 ms)."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE catalog_product, catalog_offer")
    except Exception:
        logger.exception("ANALYZE after import failed")


def _mark_absent(source: ImportSource, run: ImportRun, metrics: Metrics) -> tuple[int, list[str]]:
    """Solo tras una corrida completa y respetando umbrales; ante anomalías no se desactiva nada."""
    alerts: list[str] = []
    previous = (
        ImportRun.objects.filter(source=source, is_complete=True, status=ImportRun.Status.SUCCEEDED)
        .exclude(pk=run.pk)
        .order_by("-started_at")
        .first()
    )
    if metrics.found == 0:
        alerts.append("EMPTY_FEED")
    elif previous and metrics.found < previous.found * (1 - float(str(source.max_drop_ratio))):
        alerts.append("ANOMALOUS_DROP")

    active = Offer.objects.filter(store=source.store).exclude(availability=Offer.Availability.UNAVAILABLE)
    absent = active.filter(Q(last_seen_at__lt=run.started_at) | Q(last_seen_at__isnull=True))
    absent_count = absent.count()
    total_active = active.count()
    if total_active and Decimal(absent_count) / Decimal(total_active) > Decimal(str(source.max_absent_ratio)):
        alerts.append("ABSENT_RATIO_EXCEEDED")
    if alerts or not absent_count:
        return 0, alerts
    now = timezone.now()
    return absent.update(availability=Offer.Availability.UNAVAILABLE, updated_at=now), alerts
