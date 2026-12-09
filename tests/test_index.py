import gzip
import json
import lzma
import sqlite3
import tempfile
import unittest
from pathlib import Path

from worldsim.index import CatalogIndex, build_index


class CatalogIndexTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "generated" / "catalog #1.sqlite3"
        self.index = CatalogIndex(self.path)

    def write_catalog(self, name, entries, meta=None):
        path = self.root / f"{name}.json"
        path.write_text(json.dumps({"meta": meta or {}, "entries": entries}), encoding="utf-8")

    def write_parts(self, name, parts, *, compressed, count=None):
        directory = self.root / name
        directory.mkdir()
        opener = gzip.open if compressed == "gz" else lzma.open
        for number, entries in enumerate(parts, 1):
            with opener(directory / f"part-{number:05}.json.{compressed}", "wt", encoding="utf-8") as file:
                json.dump({"meta": {"count": count}, "entries": entries}, file)

    def test_scoped_search_exact_lookup_metadata_and_limit(self):
        atom = {"id": "hg", "name": "Mercury", "property": None, "details": "x" * 600}
        planet = {"id": "hg", "name": "Mercury", "kind": "planet"}
        self.write_catalog("elements", [atom], {"source": "fixture", "count": 1})
        self.write_catalog("bodies", [planet])
        self.write_catalog("cell-types", [{"id": "CL:00002320"}, {"id": "CL:0000232", "name": "erythrocyte"}])
        counts = build_index(self.path, data_dir=self.root, catalogs=["elements", "bodies", "cell-types"])
        self.assertEqual(counts, {"elements": 1, "bodies": 1, "cell-types": 2})
        self.assertEqual(self.index.catalogs()[0], {
            "name": "elements", "count": 1, "meta": {"source": "fixture", "count": 1},
        })
        self.assertEqual(self.index.get("elements", "hg"), atom)
        self.assertEqual(self.index.get("bodies", "hg"), planet)
        self.assertIsNone(self.index.get("bodies", "missing"))
        hits = self.index.search("merC")
        self.assertEqual({hit["catalog"] for hit in hits}, {"elements", "bodies"})
        self.assertEqual(len(self.index.search("merC", limit=1)), 1)
        self.assertEqual(self.index.search("Mercury", catalog="bodies"), [
            {"catalog": "bodies", "id": "hg", "name": "Mercury"},
        ])
        self.assertEqual(self.index.search("hg", catalog="missing"), [])
        self.assertEqual(self.index.search("", catalog="bodies"), self.index.search("hg", catalog="bodies"))
        self.assertEqual(self.index.search("!\"*", catalog="bodies"), [])
        self.assertEqual(self.index.search("cl:0000232", catalog="cell-types", limit=1)[0]["id"], "CL:0000232")
        with self.assertRaises(ValueError):
            self.index.search("Mercury", limit=101)

    def test_compressed_catalogs_index_every_shard(self):
        compound = {"id": "cid_962", "molecular_formula": "H2O", "synonyms": ["water", {"val": "dihydrogen monoxide"}]}
        crystal = {"id": "mp-13", "chemical_formula_reduced": "Fe", "sites": [[0.0, 0.0, 0.0]]}
        longer_id = {"id": "cid_9620", "name": "CID 962 prefix result"}
        self.write_parts("compounds", [[longer_id], [compound]], compressed="gz", count=2)
        self.write_parts("materials-phases", [[crystal]], compressed="xz", count=1)
        build_index(self.path, data_dir=self.root, catalogs=["compounds", "materials-phases"])
        self.assertEqual(self.index.get("compounds", "cid_962"), compound)
        self.assertEqual(self.index.get("materials-phases", "mp-13"), crystal)
        self.assertEqual([hit["id"] for hit in self.index.search("CID_962", catalog="compounds")], ["cid_962"])
        for query in ("cid_962", "H2O", "water", "dihydrogen monox"):
            self.assertEqual(self.index.search(query, catalog="compounds")[0]["id"], "cid_962")
        self.assertEqual(self.index.search("Fe", catalog="materials-phases")[0]["id"], "mp-13")

    def test_full_taxonomy_preserves_source_fields(self):
        directory = self.root / "species-full"
        directory.mkdir()
        header = "id\tparent_id\tscientific_name\tcanonical_name\trank\tkingdom\tconstituent_key\n"
        taxa = {
            "animalia": '2436436\t2436422\tPuma concolor (Linnaeus, 1771)\tPuma concolor\tSPECIES\tAnimalia\tcat-source\n',
            "plantae": '2930340\t2929993\t\"Quercus robur\" L.\tQuercus robur\tSPECIES\tPlantae\t\\N\n',
        }
        for kingdom, row in taxa.items():
            with lzma.open(directory / f"{kingdom}.tsv.xz", "wt", encoding="utf-8") as file:
                file.write(header + row)
        (self.root / "species-full.meta.json").write_text(json.dumps({"accepted_rows": 2}), encoding="utf-8")
        self.assertEqual(build_index(self.path, data_dir=self.root, catalogs=["species-full"]), {"species-full": 2})
        hits = self.index.search("Quércus rob", catalog="species-full")
        self.assertEqual(hits, [{"catalog": "species-full", "id": "gbif_2930340", "name": '\"Quercus robur\" L.'}])
        self.assertEqual(self.index.get("species-full", "gbif_2930340"), {
            "id": "gbif_2930340", "taxon_id": "2930340", "parent_id": "2929993",
            "scientific_name": '\"Quercus robur\" L.', "canonical_name": "Quercus robur",
            "rank": "SPECIES", "kingdom": "Plantae", "constituent_key": None,
        })
        self.assertEqual(self.index.search("gbif_2436436")[0]["id"], "gbif_2436436")

    def test_failed_build_preserves_previous_index(self):
        self.write_catalog("elements", [{"id": "h", "name": "Hydrogen"}])
        build_index(self.path, data_dir=self.root, catalogs=["elements"])
        self.write_catalog("elements", [{"id": "o"}, {"id": "o"}])
        with self.assertRaises(sqlite3.IntegrityError):
            build_index(self.path, data_dir=self.root, catalogs=["elements"])
        self.assertEqual(self.index.get("elements", "h")["name"], "Hydrogen")
        self.assertEqual(set(self.path.parent.iterdir()), {self.path})
        self.write_catalog("elements", [{"id": "o", "name": "Oxygen"}])
        build_index(self.path, data_dir=self.root, catalogs=["elements"])
        self.assertIsNone(self.index.get("elements", "h"))
        self.assertEqual(self.index.get("elements", "o")["name"], "Oxygen")
