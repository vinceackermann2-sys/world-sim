"""Serve the indexed catalog, orbital experiments, and World Sim frontend."""

import argparse
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, unquote, urlsplit

from .experiments import ORBIT_MODEL, circular_example, run_experiment
from .index import CatalogIndex, build_index

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INDEX = Path("build/catalog.sqlite3")
PUBLIC = {"web", "data", "assets"}
MAX_REQUEST_BYTES = 64 * 1024


class WorldSimHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, index, **kwargs):
        self.index = index
        super().__init__(*args, directory=ROOT, **kwargs)

    def send_json(self, status, payload):
        data = json.dumps(payload, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _api_error(self, status, message):
        self.send_json(status, {"error": message})

    def _serve_static(self, callback):
        requested = unquote(urlsplit(self.path).path).lstrip("/")
        if requested in ("", "index.html"):
            self.path = "/index.html"
        else:
            parts = requested.split("/")
            if (parts[0] not in PUBLIC or any(part.startswith(".") for part in parts)
                    or not (ROOT / requested).is_file()
                    or not (ROOT / requested).resolve().is_relative_to(ROOT / parts[0])):
                self.send_error(HTTPStatus.NOT_FOUND)
                return
        callback()

    def do_HEAD(self):
        if urlsplit(self.path).path.startswith("/api/"):
            self.do_GET()
        else:
            self._serve_static(super().do_HEAD)

    def do_GET(self):
        url = urlsplit(self.path)
        if not url.path.startswith("/api/"):
            self._serve_static(super().do_GET)
            return
        try:
            query = parse_qs(url.query, max_num_fields=12)
            catalog = query.get("catalog", [""])[0]
            if url.path == "/api/models":
                result = {"models": [ORBIT_MODEL]}
            elif url.path == "/api/orbit-example":
                result = circular_example()
            elif url.path == "/api/catalogs":
                result = {"catalogs": self.index.catalogs()}
            elif url.path in ("/api/search", "/api/entry"):
                metadata = next((row for row in self.index.catalogs() if row["name"] == catalog), None)
                if metadata is None:
                    self.send_json(HTTPStatus.NOT_FOUND, {
                        "error": "Catalog is missing from this index",
                        "code": "catalog_not_indexed",
                    })
                    return
                if url.path == "/api/search":
                    term = query.get("q", [""])[0].strip()
                    limit = int(query.get("limit", ["20"])[0])
                    if not term or len(term) > 160 or not 1 <= limit <= 100:
                        raise ValueError("q must have 1–160 characters and limit must be 1–100")
                    result = {"entries": self.index.search(term, catalog=catalog, limit=limit)}
                else:
                    entry = self.index.get(catalog, query.get("id", [""])[0])
                    if entry is None:
                        self._api_error(HTTPStatus.NOT_FOUND, "Catalog entry not found")
                        return
                    result = {"entry": entry, "meta": metadata["meta"]}
            else:
                self._api_error(HTTPStatus.NOT_FOUND, "API route not found")
                return
            self.send_json(HTTPStatus.OK, result)
        except ValueError as exc:
            self._api_error(HTTPStatus.BAD_REQUEST, str(exc))
        except (sqlite3.Error, FileNotFoundError):
            self._api_error(HTTPStatus.SERVICE_UNAVAILABLE, "Catalog index is unavailable")

    def do_POST(self):
        if urlsplit(self.path).path != "/api/simulate":
            self._api_error(HTTPStatus.NOT_FOUND, "API route not found")
            return
        if self.headers.get_content_type() != "application/json":
            self._api_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Send application/json")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_REQUEST_BYTES:
                self._api_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Send 1–65536 bytes of JSON")
                return
            result = run_experiment(json.loads(self.rfile.read(length)))
            self.send_json(HTTPStatus.OK, result)
        except (ValueError, ArithmeticError) as exc:
            self._api_error(HTTPStatus.BAD_REQUEST, str(exc))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--build-index", action="store_true", help="build or replace the index before serving")
    parser.add_argument("--catalog", action="append", help="index this catalog only (repeatable)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args(argv)
    if args.catalog and not args.build_index:
        parser.error("--catalog requires --build-index")
    if args.build_index:
        print(f"Building {args.db} from checked-in catalog snapshots…", flush=True)
        for name, count in build_index(args.db, catalogs=args.catalog).items():
            print(f"{name}: {count:,}", flush=True)
    if not args.db.is_file():
        parser.error(f"{args.db} missing. Run with --build-index first")
    index = CatalogIndex(args.db)

    def handler(*handler_args):
        return WorldSimHandler(*handler_args, index=index)

    with ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(f"World Sim listening at http://{args.host}:{args.port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
