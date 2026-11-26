"""Importación CSV de productos propios: valida todo primero; si hay errores no se aplica nada."""

import csv
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.common.audit import record_audit
from apps.inventory.services import set_stock

from .models import Category, Offer, Product, Store
from .services import get_own_store, set_offer_price

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
REQUIRED = ("sku", "name", "price")
OPTIONAL = ("brand", "unit", "category_slug", "stock", "barcode", "description")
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


def parse_and_validate(raw: bytes) -> tuple[list[dict], CsvReport]:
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
    own_store = get_own_store()
    rows, seen = [], set()
    for line_no, raw_row in enumerate(reader, start=2):
        if line_no - 1 > MAX_ROWS:
            _err(report, line_no, None, f"Máximo {MAX_ROWS} filas por archivo.")
            break
        report.rows += 1
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        sku = row.get("sku", "")
        if not SKU_RE.match(sku):
            _err(report, line_no, "sku", "SKU inválido (1-64 caracteres: letras, números . _ -).")
        elif sku in seen:
            _err(report, line_no, "sku", "SKU duplicado en el archivo.")
        seen.add(sku)
        if not row.get("name") or len(row["name"]) > 255:
            _err(report, line_no, "name", "Nombre obligatorio (máx. 255).")
        try:
            price = Decimal(row.get("price", ""))
            if not price.is_finite() or price < 0 or price.as_tuple().exponent < -2 or price >= Decimal("1e10"):
                raise InvalidOperation
        except InvalidOperation:
            _err(report, line_no, "price", "Precio inválido (decimal >= 0, máx. 2 decimales).")
            price = None
        stock = None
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
        for col, limit in (("brand", 120), ("unit", 32), ("barcode", 32)):
            if len(row.get(col, "")) > limit:
                _err(report, line_no, col, f"Máximo {limit} caracteres.")
        if sku and SKU_RE.match(sku):
            existing = Product.objects.filter(internal_sku=sku).first()
            if existing and not Offer.objects.filter(
                product=existing, store=own_store, external_id=sku
            ).exists():
                _err(report, line_no, "sku", "El SKU pertenece a un producto que no es de la tienda propia.")
        rows.append({**row, "price": price, "stock": stock, "category": category, "line": line_no})
    return rows, report


@transaction.atomic
def import_own_products(raw: bytes, actor=None) -> CsvReport:
    rows, report = parse_and_validate(raw)
    if report.errors:
        return report
    store: Store = get_own_store()
    for r in rows:
        product, created = Product.objects.get_or_create(
            internal_sku=r["sku"],
            defaults={"name": r["name"]},
        )
        product.name = r["name"]
        product.brand = r.get("brand", "")
        product.unit = r.get("unit", "")
        product.barcode = r.get("barcode", "")
        product.description = r.get("description", "")
        product.category = r["category"]
        product.save()
        offer, offer_created = Offer.objects.get_or_create(
            product=product,
            store=store,
            external_id=r["sku"],
            defaults={"price": r["price"], "availability": Offer.Availability.AVAILABLE},
        )
        if not offer_created:
            set_offer_price(offer, r["price"], source="csv", actor=actor)
        if r["stock"] is not None:
            set_stock(offer, r["stock"], actor=actor, reason="csv import")
        report.created += int(created)
        report.updated += int(not created)
    record_audit(actor, "catalog.csv_import", store, {"rows": report.rows, "created": report.created})
    return report
