import secrets
from decimal import Decimal

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.catalog.models import Category, Offer, Product, Store
from apps.catalog.services import select_offer_for_product
from apps.delivery.models import DeliveryZone
from apps.inventory.services import set_stock

# (slug_proveedor, nombre_tienda, [(nombre_producto, marca, categoria_slug, precio, stock), ...])
SUPPLIERS = [
    ("andino", "Proveedor Andino", [
        ("Arroz Diana 1 kg", "Diana", "granos", "1.80", 50),
        ("Café de altura 250 g", "Andino", "cafe", "7.25", 25),
        ("Miel de abeja 500 g", "Andino", "miel", "6.50", 40),
    ]),
    ("costa", "Distribuidora Costa", [
        ("Arroz Diana 1 kg", "Diana", "granos", "1.65", 30),  # mismo producto, otro precio: para que el admin elija
        ("Chocolate 70% cacao 100 g", "Costa", "chocolate", "3.10", 60),
        ("Granola artesanal 400 g", "Costa", "granola", "4.80", 15),
    ]),
]


class Command(BaseCommand):
    help = (
        "Crea datos de demostración: proveedores con productos, un cliente y (opcional) un administrador. "
        "Solo con DEBUG o --force. Las contraseñas se generan al azar y se muestran una vez."
    )

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Permite ejecutar con DEBUG desactivado.")
        parser.add_argument("--admin-email", help="Crea además un superusuario con contraseña aleatoria.")

    @transaction.atomic
    def handle(self, *args, **opts):
        if not settings.DEBUG and not opts["force"]:
            raise CommandError("seed_demo está pensado para desarrollo; use --force bajo su responsabilidad.")
        call_command("setup_roles", verbosity=0)

        duplicate_offers = []
        for slug, store_name, products in SUPPLIERS:
            user, _ = self._user(f"{slug}@example.com", is_admin=False)
            store, _ = Store.objects.get_or_create(owner=user, defaults={"name": store_name, "slug": slug})
            for name, brand, cat_slug, price, stock in products:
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
                offer = Offer.objects.create(product=product, store=store, price=Decimal(price))
                set_stock(offer, stock, reason="seed_demo")
                if not is_new_product:
                    duplicate_offers.append(product)
                elif product.selected_offer_id is None:
                    select_offer_for_product(product, offer)

        # Curaduría del administrador: para el producto con dos proveedores, elige el más barato.
        for product in duplicate_offers:
            cheapest = product.offers.order_by("price").first()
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
