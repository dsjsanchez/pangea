"""Importación CSV masiva de productos de UN proveedor: valida todo primero; si hay errores no se aplica nada."""

import csv
import io
import re
import secrets
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.common.audit import record_audit
from apps.inventory.services import set_stock

from .models import Category, Offer, Product, ProductUnit, SaleUnit, Store
from .services import get_default_sale_unit, set_offer_unit_price

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
REQUIRED = ("name", "price")
OPTIONAL = ("sku", "brand", "unit_slug", "category_slug", "stock", "barcode", "description")
SKU_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@dataclass
class CsvReport:
    rows: int = 0
    created: int = 0
    updated: int = 0
    errors: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _err(report, row, column, message):
    report.errors.append({"row": row, "column": column, "message": message})


def validate_upload(uploaded) -> None:
    from django.core.exceptions import ValidationError

    if uploaded.size > MAX_BYTES:
        raise ValidationError("El archivo supera 2 MB.")
    if not uploaded.name.lower().endswith(".csv"):
        raise ValidationError("Solo se aceptan archivos .csv.")
    if getattr(uploaded, "content_type", "") not in ("text/csv", "application/vnd.ms-excel", "text/plain", ""):
        raise ValidationError("Tipo de contenido no permitido.")


def _generate_sku(store: Store, name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "-", f"{store.slug}-{name}").strip("-").upper()[:40]
    for _ in range(5):
        candidate = f"{base}-{secrets.token_hex(3).upper()}"
        if not Product.objects.filter(internal_sku=candidate).exists():
            return candidate
    raise RuntimeError("No se pudo generar un SKU único.")


def parse_and_validate(raw: bytes, store: Store) -> tuple[list[dict], CsvReport]:
    report = CsvReport()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        _err(report, 0, None, "El archivo debe estar codificado en UTF-8.")
        return [], report

    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in headers]
    if missing:
        _err(report, 0, None, f"Faltan columnas obligatorias: {', '.join(missing)}")
        return [], report
    unknown = [h for h in headers if h not in REQUIRED + OPTIONAL]
    if unknown:
        _err(report, 0, None, f"Columnas desconocidas: {', '.join(unknown)}")
        return [], report

    categories = {c.slug: c for c in Category.objects.all()}
    sale_units = {u.slug: u for u in SaleUnit.objects.filter(is_active=True)}
    rows, seen_skus = [], set()
    for line_no, raw_row in enumerate(reader, start=2):
        if line_no - 1 > MAX_ROWS:
            _err(report, line_no, None, f"Máximo {MAX_ROWS} filas por archivo.")
            break
        report.rows += 1
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        sku = row.get("sku", "")
        if sku:
            if not SKU_RE.match(sku):
                _err(report, line_no, "sku", "SKU inválido (1-64 caracteres: letras, números . _ -).")
            elif sku in seen_skus:
                _err(report, line_no, "sku", "SKU duplicado en el archivo.")
            seen_skus.add(sku)
        if not row.get("name") or len(row["name"]) > 255:
            _err(report, line_no, "name", "Nombre obligatorio (máx. 255).")
        try:
            price = Decimal(row.get("price", ""))
            if not price.is_finite() or price < 0 or price.as_tuple().exponent < -2 or price >= Decimal("1e10"):
                raise InvalidOperation
        except InvalidOperation:
            _err(report, line_no, "price", "Precio inválido (decimal >= 0, máx. 2 decimales).")
            price = None
        stock = 0
        if row.get("stock"):
            if row["stock"].isdigit() and int(row["stock"]) < 10**9:
                stock = int(row["stock"])
            else:
                _err(report, line_no, "stock", "Stock debe ser un entero >= 0.")
        category = None
        if row.get("category_slug"):
            category = categories.get(row["category_slug"])
            if category is None:
                _err(report, line_no, "category_slug", "Categoría inexistente.")
        sale_unit = get_default_sale_unit()
        if row.get("unit_slug"):
            sale_unit = sale_units.get(row["unit_slug"])
            if sale_unit is None:
                _err(report, line_no, "unit_slug", "Unidad de venta inexistente (el administrador debe crearla primero).")
        for col, limit in (("brand", 120), ("barcode", 32)):
            if len(row.get(col, "")) > limit:
                _err(report, line_no, col, f"Máximo {limit} caracteres.")
        rows.append({**row, "price": price, "stock": stock, "category": category, "sale_unit": sale_unit, "line": line_no})
    return rows, report


@transaction.atomic
def import_supplier_products(raw: bytes, store: Store, actor=None) -> CsvReport:
    """Cada fila crea (o actualiza, si trae un sku propio ya usado por este proveedor) un producto
    provisional + su oferta + stock inicial. No toca ofertas de otros proveedores.

    El precio se fija para la unidad de venta indicada en ``unit_slug`` (o la unidad por defecto
    "Unidad" si se omite); las unidades de venta las administra el administrador, no se crean aquí."""
    rows, report = parse_and_validate(raw, store)
    if report.errors:
        return report
    for r in rows:
        existing_offer = None
        if r.get("sku"):
            existing_offer = Offer.objects.filter(store=store, supplier_sku=r["sku"]).select_related("product").first()
        if existing_offer:
            product, created = existing_offer.product, False
            product.name = r["name"]
            product.brand = r.get("brand", "")
            product.barcode = r.get("barcode", "")
            product.description = r.get("description", "")
            product.category = r["category"]
            product.save()
            offer = existing_offer
        else:
            product = Product.objects.create(
                name=r["name"],
                brand=r.get("brand", ""),
                barcode=r.get("barcode", ""),
                description=r.get("description", ""),
                category=r["category"],
                internal_sku=_generate_sku(store, r["name"]),
                is_provisional=True,
            )
            offer = Offer.objects.create(product=product, store=store, supplier_sku=r.get("sku", ""))
            created = True
        product_unit, _ = ProductUnit.objects.get_or_create(product=product, sale_unit=r["sale_unit"])
        set_offer_unit_price(offer, product_unit, r["price"], source="csv", actor=actor)
        set_stock(offer, r["stock"], actor=actor, reason="csv import")
        report.created += int(created)
        report.updated += int(not created)
    record_audit(actor, "catalog.csv_import", store, {"rows": report.rows, "created": report.created})
    return report
