"""Fuente SIMULADA: genera N ofertas deterministas para pruebas de volumen (sin tocar sitios reales).

config: count, page_size, day (desplaza qué ofertas cambian de precio), skip_last (omite N registros),
fail_after (lanza un error transitorio tras N registros, para simular corridas incompletas).
"""

from collections.abc import Iterator
from decimal import Decimal

from .base import SourceAdapter, SourceFetchError

NOUNS = ["Leche", "Arroz", "Aceite", "Azúcar", "Atún", "Fideos", "Galletas", "Jugo", "Cereal", "Yogur",
         "Queso", "Jabón", "Detergente", "Café", "Té", "Harina", "Sal", "Pan", "Mantequilla", "Agua"]
ADJECTIVES = ["Premium", "Clásico", "Light", "Familiar", "Orgánico", "Económico"]
BRANDS = [f"Marca{n:02d}" for n in range(40)]
UNITS = ["unidad", "kg", "l", "g"]
CATEGORIES = [("Despensa", "Granos"), ("Lácteos", "Leches"), ("Limpieza", "Hogar"), ("Bebidas", "Jugos"), ("Snacks", "Galletas")]


class SyntheticSourceAdapter(SourceAdapter):
    def fetch(self) -> Iterator[list]:
        count = int(self.config.get("count", 1000))
        page_size = int(self.config.get("page_size", 500))
        skip_last = int(self.config.get("skip_last", 0))
        fail_after = self.config.get("fail_after")
        emitted = 0
        total = max(count - skip_last, 0)
        for start in range(0, total, page_size):
            if fail_after is not None and emitted >= int(fail_after):
                raise SourceFetchError("fallo simulado de la fuente", transient=False)
            yield [self._record(i) for i in range(start, min(start + page_size, total))]
            emitted += min(page_size, total - start)

    def parse(self, page):
        return page

    def _record(self, i: int) -> dict:
        day = int(self.config.get("day", 0))
        base = Decimal(100 + (i * 7919) % 4900) / 100  # 1.00 .. 49.99
        if day and (i + day) % 20 == 0:  # ~5 % de ofertas cambian de precio cada "día"
            base += Decimal("0.25") * day
        cat = CATEGORIES[i % len(CATEGORIES)]
        return {
            "external_id": f"SYN-{i:06d}",
            "name": f"{NOUNS[i % len(NOUNS)]} {ADJECTIVES[(i // 20) % len(ADJECTIVES)]} {i}",
            "brand": BRANDS[i % len(BRANDS)],
            "unit": UNITS[i % len(UNITS)],
            "price": str(base),
            "currency": "USD",
            "availability": "in_stock" if i % 13 else "out_of_stock",
            "source_url": f"https://synthetic.invalid/p/{i}",
            "category_path": list(cat),
        }
