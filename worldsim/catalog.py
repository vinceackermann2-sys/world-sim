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

import gzip
import json
import lzma
from collections.abc import Iterable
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
    "cell-types",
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
    "traits-try",
    "proteins",
]


def _catalog_path(name: str) -> Path:
    if name not in CATALOG_NAMES:
        raise KeyError(name)
    directory = DATA_DIR / name
    return directory if directory.is_dir() else DATA_DIR / f"{name}.json"


def _data_files(path: Path) -> list[Path]:
    if path.is_dir():
        return sorted(path.glob("part-*.json.gz")) or sorted(path.glob("part-*.json.xz"))
    return [path]


def _read_document(path: Path) -> dict:
    opener = {".gz": gzip.open, ".xz": lzma.open}.get(path.suffix, open)
    with opener(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


class Catalog:
    def __init__(self, name: str, path: Path):
        self.name = name
        self.meta: dict = {}
        self.entries: list[dict] = []
        for path in _data_files(path):
            document = _read_document(path)
            if not self.meta:
                self.meta = document.get("meta", {})
            self.entries.extend(document.get("entries", []))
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


def load_catalog(name: str) -> Catalog:
    """Load a single catalog and reuse its snapshot within this process."""
    if name not in _CACHE:
        _CACHE[name] = Catalog(name, _catalog_path(name))
    return _CACHE[name]


def load_catalogs(names: Iterable[str] | None = None) -> dict[str, Catalog]:
    """Load the selected catalogs, or all catalogs when names is omitted."""
    selected = CATALOG_NAMES if names is None else names
    return {name: load_catalog(name) for name in selected}


def catalog_summary(name: str) -> tuple[dict, int]:
    """Return metadata and entry count, using the declared split total when available."""
    files = _data_files(_catalog_path(name))
    if not files:
        return {}, 0
    first = _read_document(files[0])
    meta = first.get("meta", {})
    first_count = len(first.get("entries", []))
    if len(files) == 1:
        return meta, first_count
    if type(meta.get("count")) is int and meta["count"] >= first_count:
        return meta, meta["count"]
    return meta, first_count + sum(len(_read_document(path).get("entries", [])) for path in files[1:])
