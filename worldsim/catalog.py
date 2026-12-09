"""Catalog loading for world-sim datasets.

Data files live in ``data/*.json`` and share one shape::

    {
      "meta": {"name": ..., "source": ..., "units": {"field": "unit"}, ...},
      "entries": [{"id": ..., "name": ..., <numeric fields>}, ...]
    }

Field units are declared once in ``meta.units`` instead of repeated per
parameter object; every dataset also carries a per-dataset (and where
needed per-entry) source. This is the v0 scheme; the canonical
per-value provenance schema (value + unit + uncertainty + source +
validity domain) is specified in docs/ARCHITECTURE.md and lands as
datasets are audited one by one.
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

CATALOG_NAMES = [
    "fields",
    "particles",
    "elements",
    "bodies",
    "molecules",
    "materials",
    "cells",
    "organisms",
    "foods",
    "foods-sr-legacy",
    "exoplanets",
    "isotopes",
    "materials-phases",
    "compounds",
    "species-skeleton",
    "traits",
    "traits-pantheria",
    "traits-baad",
]


class Catalog:
    def __init__(self, name: str, path: Path):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.name = name
        self.meta: dict = raw.get("meta", {})
        self.entries: list[dict] = raw.get("entries", [])
        self._by_id = {e["id"]: e for e in self.entries}

    def __len__(self) -> int:
        return len(self.entries)

    def ids(self) -> list[str]:
        return [e["id"] for e in self.entries]

    def get(self, entry_id: str) -> dict:
        try:
            return self._by_id[entry_id]
        except KeyError:
            raise KeyError(f"{self.name}: no entry {entry_id!r}") from None

    def value(self, entry_id: str, field: str) -> float:
        entry = self.get(entry_id)
        if field not in entry:
            raise KeyError(f"{self.name}/{entry_id}: no field {field!r}")
        return float(entry[field])

    def find_by_name(self, name: str) -> dict | None:
        name_l = name.lower()
        for e in self.entries:
            if e.get("name", "").lower() == name_l:
                return e
        return None


_CACHE: dict[str, Catalog] = {}


def load_catalogs() -> dict[str, Catalog]:
    # Catalogs are treated as immutable snapshots within a process; cache so
    # repeated loads (tests, World creation) don't re-parse tens of MB of JSON.
    for name in CATALOG_NAMES:
        if name not in _CACHE:
            _CACHE[name] = Catalog(name, DATA_DIR / f"{name}.json")
    return dict(_CACHE)
