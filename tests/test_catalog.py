import pytest

from apps.catalog.models import Offer, Product, Store

from . import factories

pytestmark = pytest.mark.django_db


def ids(response):
    return [p["id"] for p in response.data["results"]]


def test_catalog_is_public_and_paginated(client):
    for i in range(30):
        factories.make_own_offer(name=f"Producto {i:02d}", stock=1)
    r = client.get("/api/v1/products/")
    assert r.status_code == 200
    assert r.data["count"] == 30 and len(r.data["results"]) == 25  # por defecto 25
    assert len(client.get("/api/v1/products/?page_size=1000").data["results"]) == 30  # máximo 100
    assert len(client.get("/api/v1/products/?page_size=10").data["results"]) == 10


def test_money_is_serialized_as_decimal_strings(client):
    factories.make_own_offer(price="12.50")
    item = client.get("/api/v1/products/").data["results"][0]
    assert item["min_price"] == "12.50"


def test_ordering_is_stable_with_equal_keys(client):
    for _ in range(5):
        factories.make_own_offer(name="Igual", price="3.00")
    first = ids(client.get("/api/v1/products/?ordering=price"))
    again = ids(client.get("/api/v1/products/?ordering=price"))
    assert first == again == sorted(first)


def test_filters_search_category_store_price_availability(client):
    cat = factories.make_category("Lacteos")
    milk = factories.make_own_offer(name="Leche entera", price="1.20", stock=3, category=cat)
    factories.make_own_offer(name="Arroz", price="2.50", stock=3)
    sold_out = factories.make_own_offer(name="Queso", price="4.00", stock=0)
    ext = factories.make_external_offer(name="Leche descremada", price="1.40")

    assert set(ids(client.get("/api/v1/products/?search=leche"))) == {milk.product_id, ext.product_id}
    assert ids(client.get(f"/api/v1/products/?category={cat.slug}")) == [milk.product_id]
    assert ids(client.get(f"/api/v1/products/?category={cat.pk}")) == [milk.product_id]
    assert ids(client.get(f"/api/v1/products/?store={ext.store.slug}")) == [ext.product_id]
    assert set(ids(client.get("/api/v1/products/?min_price=1.30&max_price=3"))) == {
        ext.product_id,
        Offer.objects.get(product__name="Arroz").product_id,
    }
    unavailable = ids(client.get("/api/v1/products/?availability=UNAVAILABLE"))
    assert unavailable == [sold_out.product_id]
    assert sold_out.product_id not in ids(client.get("/api/v1/products/?availability=AVAILABLE"))


def test_invalid_filters_return_400(client):
    r = client.get("/api/v1/products/?min_price=abc&ordering=hack&availability=NOPE")
    assert r.status_code == 400
    assert r.data["code"] == "validation_error"
    assert client.get("/api/v1/products/?min_price=5&max_price=1").status_code == 400


def test_own_availability_derives_from_inventory_and_external_from_source(client):
    own = factories.make_own_offer(stock=2)
    unknown = factories.make_external_offer(availability="UNKNOWN")
    r = client.get(f"/api/v1/products/{own.product_id}/offers/")
    assert r.data["results"][0]["availability"] == "AVAILABLE"
    assert r.data["results"][0]["availability_guaranteed"] is True
    r = client.get(f"/api/v1/products/{unknown.product_id}/offers/")
    assert r.data["results"][0]["availability"] == "UNKNOWN"
    assert r.data["results"][0]["availability_guaranteed"] is False
    assert r.data["results"][0]["last_seen_at"] is None


def test_inactive_stores_and_products_are_hidden(client):
    offer = factories.make_external_offer()
    Store.objects.filter(pk=offer.store_id).update(status="INACTIVE")
    assert client.get("/api/v1/products/").data["count"] == 0
    assert client.get("/api/v1/stores/").data["count"] == 0
    Store.objects.filter(pk=offer.store_id).update(status="ACTIVE")
    Product.objects.filter(pk=offer.product_id).update(status="ARCHIVED")
    assert client.get("/api/v1/products/").data["count"] == 0
    assert client.get(f"/api/v1/products/{offer.product_id}/").status_code == 404


def test_product_detail_includes_offers_and_listing_avoids_n_plus_one(client, django_assert_max_num_queries):
    for i in range(20):
        factories.make_own_offer(name=f"P{i}", stock=1)
    detail = client.get(f"/api/v1/products/{Product.objects.first().pk}/")
    assert detail.status_code == 200 and len(detail.data["offers"]) == 1
    with django_assert_max_num_queries(4):
        assert client.get("/api/v1/products/?page_size=20").status_code == 200


def test_categories_and_stores_listing(client):
    factories.make_category("A")
    factories.make_own_offer()
    assert client.get("/api/v1/categories/").data["count"] == 1
    assert client.get("/api/v1/stores/").data["count"] == 1
