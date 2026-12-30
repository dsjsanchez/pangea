import pytest

from apps.catalog.models import Offer, PricingSettings, Product, ProductUnit, Store
from apps.catalog.services import set_offer_unit_price

from . import factories

pytestmark = pytest.mark.django_db


def ids(response):
    return [p["id"] for p in response.data["results"]]


def list_products(client, params=None):
    return client.get("/api/v1/products/", {"market": "sauces", **(params or {})})


def get_product(client, product_id):
    return client.get(f"/api/v1/products/{product_id}/", {"market": "sauces"})


def test_catalog_is_public_and_paginated(client):
    for i in range(30):
        factories.make_own_offer(name=f"Producto {i:02d}", stock=1)
    r = list_products(client)
    assert r.status_code == 200
    assert r.data["count"] == 30 and len(r.data["results"]) == 25  # por defecto 25
    assert len(list_products(client, {"page_size": 1000}).data["results"]) == 30  # máximo 100
    assert len(list_products(client, {"page_size": 10}).data["results"]) == 10


def test_money_is_serialized_as_decimal_strings(client):
    factories.make_own_offer(price="12.50")
    item = list_products(client).data["results"][0]
    assert item["price"] == "12.50"


def test_markup_is_applied_per_unit_and_price_filters_use_final_price(client):
    PricingSettings.objects.filter(pk=1).update(global_percentage="10")
    box = factories.make_sale_unit(name="Caja", factor=12)
    offer = factories.make_own_offer(name="Arroz", price="10.00", stock=50, sale_unit=box)
    Product.objects.filter(pk=offer.product_id).update(markup_type="FIXED", markup_value="0.25")
    unit = factories.make_sale_unit(name="Unidad", factor=1)
    single = ProductUnit.objects.create(product=offer.product, sale_unit=unit)
    set_offer_unit_price(offer, single, "9.90", source="test")
    percentage_offer = factories.make_own_offer(
        name="Aceite", price="10.00", markup_type="PERCENT", markup_value="15",
    )

    products = list_products(client, {"ordering": "price"}).data["results"]
    assert [item["id"] for item in products] == [offer.product_id, percentage_offer.product_id]
    assert [u["price"] for u in products[0]["units"]] == ["11.14", "14.00"]
    assert products[0]["price"] == "11.14"
    assert products[1]["price"] == "12.50"
    assert ids(list_products(client, {"min_price": "12.50", "max_price": "12.50"})) == [percentage_offer.product_id]
    assert get_product(client, offer.product_id).data["units"] == products[0]["units"]
    assert offer.unit_prices.get(product_unit=offer.default_unit).price == 10


def test_price_filter_uses_same_cent_rounding_as_catalog(client):
    PricingSettings.objects.filter(pk=1).update(global_percentage="0.50")
    offer = factories.make_own_offer(price="1.00")
    assert list_products(client).data["results"][0]["price"] == "1.01"
    assert ids(list_products(client, {"min_price": "1.01", "max_price": "1.01"})) == [offer.product_id]


def test_product_shows_one_price_and_provider_even_with_competing_offers(client):
    """El cliente solo ve la oferta que el administrador eligió, no todas las de los proveedores."""
    offer = factories.make_own_offer(name="Arroz", price="2.50", stock=4)
    factories.make_external_offer(product=offer.product, price="1.00")  # otro proveedor, más barato, no elegido

    item = list_products(client).data["results"][0]
    assert item["price"] == "2.50"
    assert item["offer_id"] == offer.pk
    assert item["provider_name"] == offer.store.name
    assert item["available"] is True


def test_ordering_is_stable_with_equal_keys(client):
    for _ in range(5):
        factories.make_own_offer(name="Igual", price="3.00")
    first = ids(list_products(client, {"ordering": "price"}))
    again = ids(list_products(client, {"ordering": "price"}))
    assert first == again == sorted(first)


def test_filters_search_category_price_and_stock(client):
    cat = factories.make_category("Lacteos")
    milk = factories.make_own_offer(name="Leche entera", price="1.20", stock=3, category=cat)
    factories.make_own_offer(name="Arroz", price="2.50", stock=3)
    sold_out = factories.make_own_offer(name="Queso", price="4.00", stock=0)

    assert ids(list_products(client, {"search": "leche"})) == [milk.product_id]
    assert ids(list_products(client, {"category": cat.slug})) == [milk.product_id]
    assert ids(list_products(client, {"category": cat.pk})) == [milk.product_id]
    assert set(ids(list_products(client, {"min_price": "1.30", "max_price": "3"}))) == {
        Offer.objects.get(product__name="Arroz").product_id
    }
    assert sold_out.product_id not in ids(list_products(client, {"in_stock": True}))
    assert sold_out.product_id in ids(list_products(client))  # sigue listado, solo marcado sin stock


def test_invalid_filters_return_400(client):
    r = list_products(client, {"min_price": "abc", "ordering": "hack"})
    assert r.status_code == 400
    assert r.data["code"] == "validation_error"
    assert list_products(client, {"min_price": "5", "max_price": "1"}).status_code == 400


def test_catalog_requires_an_active_market(client):
    assert client.get("/api/v1/products/").status_code == 400
    assert client.get("/api/v1/products/?market=unknown").status_code == 404


def test_product_without_selected_offer_is_hidden(client):
    offer = factories.make_external_offer()  # nadie lo eligió para el mercado.
    assert list_products(client).data["count"] == 0
    assert get_product(client, offer.product_id).status_code == 404


def test_inactive_stores_and_products_are_hidden(client):
    offer = factories.make_own_offer()
    Store.objects.filter(pk=offer.store_id).update(status="INACTIVE")
    assert list_products(client).data["count"] == 0
    assert client.get("/api/v1/stores/").data["count"] == 0
    Store.objects.filter(pk=offer.store_id).update(status="ACTIVE")
    Product.objects.filter(pk=offer.product_id).update(status="ARCHIVED")
    assert list_products(client).data["count"] == 0
    assert get_product(client, offer.product_id).status_code == 404


def test_product_detail_has_description_and_listing_avoids_n_plus_one(client, django_assert_max_num_queries):
    for i in range(20):
        factories.make_own_offer(name=f"P{i}", stock=1)
    detail = get_product(client, Product.objects.first().pk)
    assert detail.status_code == 200 and "description" in detail.data
    # La configuración y el prefetch se consultan una sola vez, no por producto.
    with django_assert_max_num_queries(8):
        assert list_products(client, {"page_size": 20}).status_code == 200


def test_categories_and_stores_listing(client):
    factories.make_category("A")
    factories.make_own_offer()
    assert client.get("/api/v1/categories/").data["count"] == 1
    assert client.get("/api/v1/stores/").data["count"] == 1
    assert {m["slug"] for m in client.get("/api/v1/markets/").data["results"]} == {"sauces", "montebello"}


def test_catalog_offer_is_independent_per_market(client):
    sauces = factories.make_market()
    montebello = factories.make_market("Montebello", "montebello")
    sauces_offer = factories.make_own_offer(name="Arroz", price="2.50", market=sauces)
    montebello_offer = factories.make_external_offer(
        product=sauces_offer.product, price="1.75", market=montebello
    )
    from apps.catalog.services import select_offer_for_product

    select_offer_for_product(sauces_offer.product, montebello_offer, montebello)
    product_id = sauces_offer.product_id

    sauces_item = client.get("/api/v1/products/", {"market": sauces.slug}).data["results"][0]
    montebello_item = client.get("/api/v1/products/", {"market": montebello.slug}).data["results"][0]
    assert sauces_item["offer_id"] == sauces_offer.pk
    assert sauces_item["price"] == "2.50"
    assert montebello_item["offer_id"] == montebello_offer.pk
    assert montebello_item["price"] == "1.75"
    assert client.get(f"/api/v1/products/{product_id}/", {"market": montebello.slug}).status_code == 200


def test_offer_cannot_be_selected_outside_supplier_market():
    sauces = factories.make_market()
    montebello = factories.make_market("Montebello", "montebello")
    offer = factories.make_own_offer(market=sauces)

    from apps.catalog.services import select_offer_for_product

    with pytest.raises(ValueError, match="no está asignado"):
        select_offer_for_product(offer.product, offer, montebello)
