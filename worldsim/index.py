"""Build and query the disk-backed index of the repository's catalog snapshots.

The index is derived data. Build it on the machine that runs the CLI or web
API. Each build reads only one JSON shard at a time and streams the taxonomy
archive in batches. Readers open SQLite in read-only mode and can keep using
an existing index while a replacement is built.
"""

import csv
import json
import lzma
import os
import re
import sqlite3
import tempfile
import unicodedata
import zlib
from collections.abc import Iterable
from contextlib import closing
from itertools import chain, islice
from pathlib import Path

from .catalog import CATALOG_NAMES, DATA_DIR, _data_files, _read_document

INDEX_CATALOGS = (*CATALOG_NAMES, "species-full")
MAX_LIMIT = 100
_BATCH_SIZE = 4096
_CANDIDATE_LIMIT = 512
_SCHEMA_VERSION = 1
_TERMS = re.compile(r"[^\W_]+")
_SEARCH_FIELDS = (
    "name", "scientific_name", "canonical_name", "common_name", "vernacular_name",
    "symbol", "formula", "molecular_formula", "chemical_formula_reduced",
    "chemical_formula_descriptive", "inchi_key", "inchikey", "hostname", "synonyms",
)


def _json_rows(documents):
    for document in documents:
        for entry in document["entries"]:
            yield entry, entry


def _json_catalog(data_dir, name):
    directory = data_dir / name
    path = directory if directory.is_dir() else data_dir / f"{name}.json"
    parts = _data_files(path)
    if not parts:
        raise FileNotFoundError(f"No compressed catalog shards in {directory}")
    first = _read_document(parts[0])
    documents = chain((first,), map(_read_document, parts[1:]))
    return first.get("meta", {}), None, _json_rows(documents)


def _tsv_reader(source):
    # The GBIF-derived archives use plain tabs and contain literal quotes.
    return csv.reader(source, delimiter="\t", quoting=csv.QUOTE_NONE)


def _species_rows(paths, header):
    for path in paths:
        with lzma.open(path, "rt", encoding="utf-8", newline="") as source:
            reader = _tsv_reader(source)
            if next(reader, None) != header:
                raise ValueError(f"Unexpected species header in {path}")
            for values in reader:
                if len(values) != len(header):
                    raise ValueError(f"Invalid species row {reader.line_num} in {path}")
                values = [None if value in ("", r"\N") else value for value in values]
                entry = dict(zip(header, values))
                if not entry["id"] or not entry["id"].isdigit():
                    raise ValueError(f"Invalid species ID at row {reader.line_num} in {path}")
                entry["id"] = f"gbif_{entry['id']}"
                # Store values against a shared header to avoid repeating field names
                # for millions of taxa. The payload retains the raw source identifier.
                yield entry, values


def _species_catalog(data_dir):
    directory = data_dir / "species-full"
    paths = sorted(directory.glob("*.tsv.xz"))
    if not paths:
        raise FileNotFoundError(f"No taxonomy archives in {directory}")
    meta_path = data_dir / "species-full.meta.json"
    meta = _read_document(meta_path) if meta_path.is_file() else {}
    with lzma.open(paths[0], "rt", encoding="utf-8", newline="") as source:
        header = next(_tsv_reader(source), None)
    if not header or "id" not in header or "scientific_name" not in header:
        raise ValueError(f"Missing taxonomy columns in {paths[0]}")
    return meta, header, _species_rows(paths, header)


def _label(entry, entry_id):
    return (entry.get("name") or entry.get("scientific_name") or entry.get("chemical_formula_reduced")
            or entry.get("molecular_formula") or entry_id)


def _aliases(entry, label):
    values = {}
    for field in _SEARCH_FIELDS:
        value = entry.get(field)
        candidates = value if isinstance(value, (tuple, list)) else (value,)
        for candidate in candidates:
            if isinstance(candidate, dict):
                candidate = candidate.get("val") or candidate.get("name")
            if isinstance(candidate, str) and candidate and candidate != label:
                values[candidate] = None
    return " ".join(values)


def _pack(value):
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) >= 512:
        compressed = zlib.compress(raw, 1)
        if len(compressed) < len(raw):
            return compressed
    return raw


def _unpack(raw):
    if not raw.startswith((b"{", b"[")):
        raw = zlib.decompress(raw)
    return json.loads(raw)


def _schema(db):
    db.executescript(f"""
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA temp_store=FILE;
        PRAGMA user_version={_SCHEMA_VERSION};
        CREATE TABLE catalogs (
            catalog_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            count INTEGER NOT NULL,
            meta TEXT NOT NULL,
            columns TEXT
        );
        CREATE TABLE entries (
            entry_row INTEGER PRIMARY KEY,
            catalog_id INTEGER NOT NULL REFERENCES catalogs,
            id TEXT NOT NULL,
            name TEXT NOT NULL,
            payload BLOB NOT NULL
        );
    """)
    try:
        db.execute("""
            CREATE VIRTUAL TABLE entry_terms USING fts5(
                scope, identifier, name, aliases, content='',
                tokenize='unicode61 remove_diacritics 2'
            )
        """)
    except sqlite3.OperationalError as exc:
        if "no such module" in str(exc):
            raise RuntimeError("The catalog index requires Python's SQLite build with FTS5") from exc
        raise


def _insert_catalog(db, catalog_id, name, meta, columns, rows, rowid):
    count = 0
    scope = f"c{catalog_id}"
    while batch := list(islice(rows, _BATCH_SIZE)):
        payloads = []
        terms = []
        for entry, payload in batch:
            entry_id = entry.get("id")
            if not isinstance(entry_id, str) or not entry_id:
                raise ValueError(f"Invalid catalog ID in {name}: {entry_id!r}")
            rowid += 1
            label = str(_label(entry, entry_id))
            payloads.append((rowid, catalog_id, entry_id, label, _pack(payload)))
            terms.append((rowid, scope, entry_id, label, _aliases(entry, label)))
        db.executemany("INSERT INTO entries VALUES (?, ?, ?, ?, ?)", payloads)
        db.executemany("INSERT INTO entry_terms(rowid, scope, identifier, name, aliases) VALUES (?, ?, ?, ?, ?)", terms)
        count += len(batch)
    expected = meta.get("accepted_rows" if columns else "count")
    if isinstance(expected, int) and expected != count:
        raise ValueError(f"{name} contains {count} entries, expected {expected}")
    db.execute("INSERT INTO catalogs VALUES (?, ?, ?, ?, ?)",
               (catalog_id, name, count, json.dumps(meta), json.dumps(columns) if columns else None))
    return rowid, count


def build_index(path: str | Path, *, data_dir: str | Path = DATA_DIR,
                catalogs: Iterable[str] | None = None) -> dict[str, int]:
    """Build a replacement index and return the number of records per catalog.

    ``catalogs`` defaults to all runtime and full-species catalogs. Pass a
    subset by name to build a smaller index, or ``data_dir`` for fixture data.
    An incomplete source, duplicate identifier or failed build leaves any
    existing index untouched.
    """
    path, data_dir = Path(path), Path(data_dir)
    names = INDEX_CATALOGS if catalogs is None else tuple(dict.fromkeys(catalogs))
    if not names or any(name not in INDEX_CATALOGS for name in names):
        raise ValueError(f"Invalid index catalogs: {names!r}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix=f".{path.name}-", suffix=".tmp", dir=path.parent)
    os.close(fd)
    temporary = Path(filename)
    counts = {}
    try:
        with closing(sqlite3.connect(temporary)) as db:
            _schema(db)
            rowid = 0
            for catalog_id, name in enumerate(names, 1):
                if name == "species-full":
                    meta, columns, rows = _species_catalog(data_dir)
                else:
                    meta, columns, rows = _json_catalog(data_dir, name)
                rowid, counts[name] = _insert_catalog(db, catalog_id, name, meta, columns, rows, rowid)
                db.commit()
            db.execute("CREATE UNIQUE INDEX entry_identity ON entries(catalog_id, id)")
            db.execute("INSERT INTO entry_terms(entry_terms) VALUES ('optimize')")
            db.commit()
        with temporary.open("rb") as index_file:
            os.fsync(index_file.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return counts


class CatalogIndex:
    """Read an index via short-lived connections safe for concurrent callers."""

    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()

    def _connect(self):
        if not self.path.is_file():
            raise FileNotFoundError(f"Catalog index missing: {self.path}")
        db = sqlite3.connect(f"{self.path.as_uri()}?mode=ro", uri=True)
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version != _SCHEMA_VERSION:
                raise ValueError(f"Unsupported catalog index version {version}; rebuild {self.path}")
        except Exception:
            db.close()
            raise
        return closing(db)

    def catalogs(self) -> list[dict]:
        """Return the indexed catalog names, counts and source metadata."""
        with self._connect() as db:
            return [{"name": name, "count": count, "meta": json.loads(meta)}
                    for name, count, meta in db.execute("SELECT name, count, meta FROM catalogs ORDER BY catalog_id")]

    def get(self, catalog: str, entry_id: str) -> dict | None:
        """Return a complete record by catalog and stable identifier, if present."""
        with self._connect() as db:
            row = db.execute("""
                SELECT e.payload, c.columns
                FROM catalogs AS c JOIN entries AS e USING (catalog_id)
                WHERE c.name = ? AND e.id = ?
            """, (catalog, entry_id)).fetchone()
        if row is None:
            return None
        value = _unpack(row[0])
        if row[1] is not None:
            value = dict(zip(json.loads(row[1]), value))
            value["taxon_id"] = value["id"]
            value["id"] = entry_id
        return value

    def search(self, query: str, *, catalog: str | None = None, limit: int = 20) -> list[dict[str, str]]:
        """Search stable IDs, names, aliases and formulas by word prefix.

        Return compact references. Use get() to load a result's properties.
        A blank query with a catalog lists its first page in stable ID order.
        A scoped match for a namespaced ID returns its single record. Other
        queries rank a bounded set of full-text matches by name.
        """
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"Search limit must be an integer from 1 to {MAX_LIMIT}")
        if len(query) > 256:
            raise ValueError("Search query is longer than 256 characters")
        tokens = _TERMS.findall(unicodedata.normalize("NFKC", query))
        if len(tokens) > 12:
            raise ValueError("Search query has more than 12 terms")
        if not tokens and (query.strip() or catalog is None):
            return []
        with self._connect() as db:
            scope = None
            if catalog is not None:
                scope = db.execute("SELECT catalog_id FROM catalogs WHERE name = ?", (catalog,)).fetchone()
                if scope is None:
                    return []
            if not tokens:
                rows = db.execute("""
                    SELECT c.name, e.id, e.name
                    FROM entries AS e JOIN catalogs AS c USING (catalog_id)
                    WHERE e.catalog_id = ? ORDER BY e.id LIMIT ?
                """, (scope[0], limit)).fetchall()
            else:
                terms = " AND ".join(f'"{token}"*' for token in tokens)
                match = "{identifier name aliases}: (" + terms + ")"
                identifier = query.strip()
                exact = None
                if scope is not None:
                    match = f'scope: "c{scope[0]}" AND ' + match
                    exact = db.execute("""
                        SELECT entry_row, id, name FROM entries
                        WHERE catalog_id = ? AND id IN (?, ?, ?)
                        ORDER BY (id = ?) DESC LIMIT 1
                    """, (scope[0], identifier, identifier.lower(), identifier.upper(), identifier)).fetchone()
                rows = [(catalog, exact[1], exact[2])] if exact else []
                namespaced_id = exact and any(separator in identifier for separator in (":", "_", "-"))
                if limit > len(rows) and not namespaced_id:
                    rows.extend(db.execute("""
                        SELECT c.name, e.id, e.name
                        FROM (
                            SELECT rowid FROM entry_terms
                            WHERE entry_terms MATCH ? AND rowid != ?
                            ORDER BY rowid LIMIT ?
                        ) AS hits JOIN entries AS e ON e.entry_row = hits.rowid
                        JOIN catalogs AS c USING (catalog_id)
                        ORDER BY (lower(e.name) = ?) DESC, (instr(lower(e.name), ?) = 1) DESC,
                            length(e.name), e.name, e.id
                        LIMIT ?
                    """, (match, exact[0] if exact else 0, _CANDIDATE_LIMIT,
                          identifier.lower(), identifier.lower(), limit - len(rows))).fetchall())
        return [{"catalog": name, "id": entry_id, "name": label} for name, entry_id, label in rows]
