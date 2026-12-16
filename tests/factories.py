from decimal import Decimal

from django.contrib.auth import get_user_model

from apps.accounts.models import Address
from apps.catalog.models import Category, Offer, Product, Store
from apps.catalog.services import select_offer_for_product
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


def make_own_offer(name="Miel", price="10.00", stock=5, category=None, store=None, **product_extra):
    """Crea proveedor + producto + oferta + stock, y la marca como la oferta visible al cliente."""
    n = _n()
    store = store or make_store()
    product = Product.objects.create(
        name=name, internal_sku=f"SKU-{n}", unit="unidad", category=category, **product_extra
    )
    offer = Offer.objects.create(product=product, store=store, price=Decimal(price))
    set_stock(offer, stock, reason="test")
    select_offer_for_product(product, offer)
    return offer


def make_external_offer(product=None, price="1.50", stock=5, store=None):
    """Una segunda oferta (de otro proveedor) que el administrador NO eligió como visible al cliente."""
    n = _n()
    store = store or make_store()
    if product is None:
        product = Product.objects.create(name=f"Producto {n}", internal_sku=f"EXT-{n}", unit="unidad")
    offer = Offer.objects.create(product=product, store=store, price=Decimal(price))
    set_stock(offer, stock, reason="test")
    return offer
