from decimal import Decimal

from django.contrib.auth import get_user_model

from apps.accounts.models import Address
from apps.catalog.models import Category, Offer, Product, ProductUnit, SaleUnit, Store
from apps.catalog.services import get_default_sale_unit, select_offer_for_product, set_offer_unit_price
from apps.inventory.services import set_stock

User = get_user_model()
_counter = {"n": 0}


def _n():
    _counter["n"] += 1
    return _counter["n"]


def make_user(email=None, password="Str0ng-pass-123", **extra):
    email = email or f"user{_n()}@example.com"
    return User.objects.create_user(email=email, password=password, **extra)


def make_address(user, city="Quito", **extra):
    return Address.objects.create(user=user, address_line="Av. Principal 123", city=city, reference="Casa azul", **extra)


def make_store(owner=None):
    owner = owner or make_user()
    n = _n()
    return Store.objects.create(owner=owner, name=f"Proveedor {n}", slug=f"proveedor-{n}")


def make_category(name="Despensa", parent=None):
    return Category.objects.create(name=name, slug=f"{name.lower()}-{_n()}", parent=parent)


def make_sale_unit(name="Caja", factor=1):
    return SaleUnit.objects.create(name=f"{name} {_n()}", slug=f"{name.lower()}-{_n()}", factor=factor)


def make_own_offer(name="Miel", price="10.00", stock=5, category=None, store=None, sale_unit=None, **product_extra):
    """Crea proveedor + producto + oferta + una unidad de venta con precio + stock, y la marca
    como la oferta visible al cliente. `offer.default_unit` (ProductUnit) queda disponible para
    que los tests arme líneas de carrito sin tener que repetir el setup de unidades."""
    n = _n()
    store = store or make_store()
    product = Product.objects.create(name=name, internal_sku=f"SKU-{n}", category=category, **product_extra)
    offer = Offer.objects.create(product=product, store=store)
    sale_unit = sale_unit or get_default_sale_unit()
    product_unit = ProductUnit.objects.create(product=product, sale_unit=sale_unit)
    set_offer_unit_price(offer, product_unit, Decimal(price), source="test")
    set_stock(offer, stock, reason="test")
    select_offer_for_product(product, offer)
    offer.default_unit = product_unit
    return offer


def make_external_offer(product=None, price="1.50", stock=5, store=None, sale_unit=None):
    """Una segunda oferta (de otro proveedor) que el administrador NO eligió como visible al cliente."""
    n = _n()
    store = store or make_store()
    if product is None:
        product = Product.objects.create(name=f"Producto {n}", internal_sku=f"EXT-{n}")
    offer = Offer.objects.create(product=product, store=store)
    sale_unit = sale_unit or get_default_sale_unit()
    product_unit, _ = ProductUnit.objects.get_or_create(product=product, sale_unit=sale_unit)
    set_offer_unit_price(offer, product_unit, Decimal(price), source="test")
    set_stock(offer, stock, reason="test")
    offer.default_unit = product_unit
    return offer
