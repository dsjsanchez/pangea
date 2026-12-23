import secrets
from decimal import Decimal

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.catalog.models import Category, Offer, Product, ProductUnit, SaleUnit, Store
from apps.catalog.services import select_offer_for_product, set_offer_unit_price
from apps.delivery.models import DeliveryZone
from apps.inventory.services import set_stock

# Catálogo de unidades de venta: solo lo administra el administrador (aquí se siembra como ejemplo).
# (slug, nombre, factor = equivalencia en unidades base de inventario)
SALE_UNITS = [
    ("unidad", "Unidad", 1),
    ("caja-12", "Caja (12 u)", 12),
    ("caja-24", "Caja (24 u)", 24),
    ("saco-50kg", "Saco (50 kg)", 50),
    ("quintal-100lb", "Quintal (100 lb)", 100),
    ("funda-400g", "Funda (400 g)", 1),
]

# (slug_proveedor, nombre_tienda, [(nombre_producto, marca, categoria_slug, stock_base, [(unit_slug, precio), ...]), ...])
# stock_base está en unidades base de inventario; cada unidad de venta consume stock_base/factor por línea.
SUPPLIERS = [
    ("andino", "Proveedor Andino", [
        # Mismo producto, dos unidades de venta con precios distintos (lo decide el proveedor).
        ("Arroz Diana 1 kg", "Diana", "granos", 500, [("saco-50kg", "40.00"), ("quintal-100lb", "72.00")]),
        ("Café de altura 250 g", "Andino", "cafe", 300, [("caja-12", "7.25")]),
        ("Miel de abeja 500 g", "Andino", "miel", 40, [("unidad", "6.50")]),
    ]),
    ("costa", "Distribuidora Costa", [
        ("Arroz Diana 1 kg", "Diana", "granos", 300, [("quintal-100lb", "68.00")]),  # mismo producto, otro proveedor más barato
        ("Chocolate 70% cacao 100 g", "Costa", "chocolate", 60, [("caja-24", "3.10")]),
        ("Granola artesanal 400 g", "Costa", "granola", 15, [("funda-400g", "4.80")]),
    ]),
]


class Command(BaseCommand):
    help = (
        "Crea datos de demostración: unidades de venta, proveedores con productos, un cliente y "
        "(opcional) un administrador. Solo con DEBUG o --force. Las contraseñas se generan al azar "
        "y se muestran una vez."
    )

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Permite ejecutar con DEBUG desactivado.")
        parser.add_argument("--admin-email", help="Crea además un superusuario con contraseña aleatoria.")

    @transaction.atomic
    def handle(self, *args, **opts):
        if not settings.DEBUG and not opts["force"]:
            raise CommandError("seed_demo está pensado para desarrollo; use --force bajo su responsabilidad.")
        call_command("setup_roles", verbosity=0)

        sale_units = {}
        for slug, name, factor in SALE_UNITS:
            unit, _ = SaleUnit.objects.get_or_create(slug=slug, defaults={"name": name, "factor": factor})
            sale_units[slug] = unit

        duplicate_offers = []
        for slug, store_name, products in SUPPLIERS:
            user, _ = self._user(f"{slug}@example.com", is_admin=False)
            store, _ = Store.objects.get_or_create(owner=user, defaults={"name": store_name, "slug": slug})
            for name, brand, cat_slug, stock, unit_prices in products:
                category, _ = Category.objects.get_or_create(slug=cat_slug, defaults={"name": cat_slug.capitalize()})
                offer = Offer.objects.filter(store=store, product__name=name).first()
                if offer is not None:
                    continue  # ya sembrado en una corrida anterior
                product = Product.objects.filter(name=name).exclude(offers__store=store).first()
                is_new_product = product is None
                if is_new_product:
                    product = Product.objects.create(
                        name=name, brand=brand, category=category,
                        internal_sku=f"{slug}-{cat_slug}-{secrets.token_hex(3)}",
                    )
                offer = Offer.objects.create(product=product, store=store)
                for unit_slug, price in unit_prices:
                    product_unit, _ = ProductUnit.objects.get_or_create(product=product, sale_unit=sale_units[unit_slug])
                    set_offer_unit_price(offer, product_unit, Decimal(price), source="seed_demo")
                set_stock(offer, stock, reason="seed_demo")
                if not is_new_product:
                    duplicate_offers.append(product)
                elif product.selected_offer_id is None:
                    select_offer_for_product(product, offer)

        # Curaduría del administrador: para el producto con dos proveedores, elige el de precio más bajo.
        for product in duplicate_offers:
            cheapest = min(
                (o for o in product.offers.all() if o.cheapest_unit_price),
                key=lambda o: o.cheapest_unit_price.price,
            )
            select_offer_for_product(product, cheapest)

        DeliveryZone.objects.get_or_create(
            name="DEMO - Quito", defaults={"city": "Quito", "fee": Decimal("2.50"), "is_active": True}
        )

        self._user("cliente.demo@example.com", is_admin=False)
        if opts["admin_email"]:
            self._user(opts["admin_email"], is_admin=True)
        self.stdout.write(self.style.SUCCESS("Datos de demostración listos."))

    def _user(self, email, is_admin):
        existing = User.objects.filter(email__iexact=email).first()
        if existing:
            self.stdout.write(f"{email}: ya existe (sin cambios).")
            return existing, False
        password = secrets.token_urlsafe(14)
        if is_admin:
            user = User.objects.create_superuser(email=email, password=password)
        else:
            user = User.objects.create_user(email=email, password=password, first_name="Demo")
        self.stdout.write(f"{email}: contraseña generada = {password}")
        return user, True
