"""Fuente SIMULADA: lee un JSON local reproducible. No accede a ningún sitio real."""

import json
from collections.abc import Iterator
from pathlib import Path

from .base import SourceAdapter, SourceFetchError

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "sample_catalog.json"


class FixtureSourceAdapter(SourceAdapter):
    def fetch(self) -> Iterator[list]:
        path = Path(self.config.get("path") or DEFAULT_PATH)
        try:
            records = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SourceFetchError(f"No se pudo leer el fixture: {exc.__class__.__name__}", transient=False)
        page_size = int(self.config.get("page_size", 10))
        for i in range(0, len(records), page_size):
            yield records[i : i + page_size]

    def parse(self, page):
        return page
