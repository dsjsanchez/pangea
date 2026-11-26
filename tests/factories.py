from decimal import Decimal

from django.contrib.auth import get_user_model

from apps.accounts.models import Address
from apps.catalog.models import Category, Offer, Product, Store
from apps.catalog.services import get_own_store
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


def external_store(slug="ext-store"):
    store, _ = Store.objects.get_or_create(slug=slug, defaults={"name": slug, "store_type": Store.Type.EXTERNAL})
    return store


def make_category(name="Despensa", parent=None):
    return Category.objects.create(name=name, slug=f"{name.lower()}-{_n()}", parent=parent)


def make_own_offer(name="Miel", price="10.00", stock=5, category=None, **product_extra):
    n = _n()
    product = Product.objects.create(
        name=name, internal_sku=f"SKU-{n}", unit="unidad", category=category, **product_extra
    )
    offer = Offer.objects.create(
        product=product, store=get_own_store(), external_id=product.internal_sku,
        price=Decimal(price), availability=Offer.Availability.AVAILABLE,
    )
    set_stock(offer, stock, reason="test")
    return offer


def make_external_offer(name="Leche", price="1.50", availability="AVAILABLE", store=None, external_id=None):
    n = _n()
    store = store or external_store()
    product = Product.objects.create(name=name, internal_sku=f"EXT-{n}", unit="l", is_provisional=True)
    return Offer.objects.create(
        product=product, store=store, external_id=external_id or f"E{n}",
        price=Decimal(price), availability=availability,
    )
