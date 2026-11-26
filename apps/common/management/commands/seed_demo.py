import secrets
from decimal import Decimal

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.catalog.models import Category, Offer, Product, Store
from apps.catalog.services import get_own_store
from apps.delivery.models import DeliveryZone
from apps.integrations.models import ImportRun, ImportSource
from apps.integrations.services import run_import
from apps.inventory.services import set_stock

DEMO_PRODUCTS = [
    ("OWN-001", "Miel de abeja 500 g", "Pangea", "500 g", "miel", "6.50", 40),
    ("OWN-002", "Café de altura 250 g", "Pangea", "250 g", "cafe", "7.25", 25),
    ("OWN-003", "Chocolate 70% cacao 100 g", "Pangea", "100 g", "chocolate", "3.10", 60),
    ("OWN-004", "Granola artesanal 400 g", "Pangea", "400 g", "granola", "4.80", 15),
    ("OWN-005", "Edición limitada (1 unidad)", "Pangea", "unidad", "especiales", "19.90", 1),
]


class Command(BaseCommand):
    help = "Crea datos de demostración (solo con DEBUG o --force). Las contraseñas se generan al azar y se muestran una vez."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Permite ejecutar con DEBUG desactivado.")
        parser.add_argument("--admin-email", help="Crea además un superusuario con contraseña aleatoria.")

    @transaction.atomic
    def handle(self, *args, **opts):
        if not settings.DEBUG and not opts["force"]:
            raise CommandError("seed_demo está pensado para desarrollo; use --force bajo su responsabilidad.")
        call_command("setup_roles", verbosity=0)
        own = get_own_store()
        for sku, name, brand, unit, cat_slug, price, stock in DEMO_PRODUCTS:
            category, _ = Category.objects.get_or_create(slug=cat_slug, defaults={"name": cat_slug.capitalize()})
            product, _ = Product.objects.get_or_create(
                internal_sku=sku, defaults={"name": name, "brand": brand, "unit": unit, "category": category}
            )
            offer, created = Offer.objects.get_or_create(
                product=product, store=own, external_id=sku,
                defaults={"price": Decimal(price), "availability": Offer.Availability.AVAILABLE},
            )
            if created:
                set_stock(offer, stock, reason="seed_demo")

        DeliveryZone.objects.get_or_create(
            name="DEMO - Quito", defaults={"city": "Quito", "fee": Decimal("2.50"), "is_active": True}
        )

        store, _ = Store.objects.get_or_create(
            slug="fixture-store", defaults={"name": "Supermercado fixture (simulado)", "store_type": Store.Type.EXTERNAL}
        )
        source, _ = ImportSource.objects.get_or_create(
            slug="fixture", defaults={"name": "Fixture simulado", "store": store, "adapter": "fixture", "enabled": True}
        )
        run = run_import(source, ImportRun.Trigger.MANUAL)
        self.stdout.write(f"Importación fixture: {run.status} created={run.created} rejected={run.rejected}")

        self._user("cliente.demo@example.com", is_admin=False)
        if opts["admin_email"]:
            self._user(opts["admin_email"], is_admin=True)
        self.stdout.write(self.style.SUCCESS("Datos de demostración listos."))

    def _user(self, email, is_admin):
        if User.objects.filter(email__iexact=email).exists():
            self.stdout.write(f"{email}: ya existe (sin cambios).")
            return
        password = secrets.token_urlsafe(14)
        if is_admin:
            User.objects.create_superuser(email=email, password=password)
        else:
            User.objects.create_user(email=email, password=password, first_name="Cliente", last_name="Demo")
        self.stdout.write(f"{email}: contraseña generada = {password}")
