import unittest

from worldsim import load_catalog


class TestCellTypes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog("cell-types")

    def test_pinned_coverage_and_provenance(self):
        counts = {"CL": 0, "PO": 0}
        for entry in self.catalog.entries:
            counts[entry["source"]] += 1
            self.assertTrue(entry["id"].startswith(entry["source"] + ":"))
            self.assertFalse(entry["name"].lower().startswith("obsolete"))
        self.assertEqual(counts, {"CL": 3689, "PO": 206})
        self.assertEqual(self.catalog.meta["counts_by_source"], counts)
        self.assertEqual(len(set(self.catalog.ids())), len(self.catalog))
        for source in self.catalog.meta["sources"].values():
            self.assertEqual(source["license"], "CC-BY-4.0")
            self.assertEqual(len(source["sha256"]), 64)

    def test_typed_superclasses_and_source_definitions(self):
        red_blood_cell = self.catalog.get("CL:0000232")
        self.assertTrue(red_blood_cell["definition"].startswith("A red blood cell."))
        root_hair_cell = self.catalog.get("PO:0000256")
        self.assertIn({"id": "PO:0025164", "relation": "is_a", "catalog": "cell-types"}, root_hair_cell["parents"])
        for entry in self.catalog.entries:
            for parent in entry["parents"]:
                self.assertEqual(parent["relation"], "is_a")
                if parent.get("catalog") == "cell-types":
                    self.catalog.get(parent["id"])
                else:
                    self.assertTrue(parent["url"].startswith("https://purl.obolibrary.org/obo/"))

    def test_plant_tissues_and_obsolete_cells_stay_outside_cell_catalog(self):
        self.assertEqual(self.catalog.get("PO:0009002")["name"], "plant cell")
        for excluded in ("CL:0000002", "PO:0004008", "PO:0009025"):
            with self.assertRaises(KeyError):
                self.catalog.get(excluded)
