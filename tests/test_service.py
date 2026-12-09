"""Regression checks for the catalog service and orbital experiment."""

import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from worldsim.catalog import load_catalog
from worldsim.experiments import ORBIT_MODEL, circular_example, run_experiment
from worldsim.index import CatalogIndex, build_index
from worldsim.scene import run_electron_field_demo, run_elephant_ledge_demo
from worldsim.server import WorldSimHandler
from worldsim.world import World


class TestOrbitalExperiment(unittest.TestCase):
    def test_sun_earth_example_is_reproducible(self):
        spec = circular_example()
        result = run_experiment(spec)
        self.assertEqual(result, run_experiment(spec))
        self.assertEqual(result["model"]["id"], ORBIT_MODEL["id"])
        self.assertAlmostEqual(result["frames"][-1]["time_s"] / 86400, 365.25, delta=0.1)
        self.assertLess(result["diagnostics"]["relative_max_energy_deviation"], 1e-7)
        self.assertLess(len(result["frames"]), 260)

    def test_close_approach_cannot_skip_overlap_between_steps(self):
        spec = {
            "model": ORBIT_MODEL["id"],
            "dt_s": 10000,
            "steps": 1,
            "bodies": [
                {"id": "earth", "position_m": [0, 0, 0], "velocity_m_s": [0, 0, 0]},
                {"id": "moon", "position_m": [1e8, 0, 0], "velocity_m_s": [-20000, 0, 0]},
            ],
        }
        with self.assertRaisesRegex(ValueError, "overlap"):
            run_experiment(spec)

    def test_placement_cannot_override_catalog_identity(self):
        world = World()
        with self.assertRaisesRegex(ValueError, "reserved"):
            world.add("elements", "h", id="he")
        with self.assertRaisesRegex(ValueError, "finite"):
            world.add("elements", "h", position_m=(float("nan"), 0, 0))
        self.assertEqual(world.entities, [])
        self.assertEqual(world.add("elements", "h")["name"], "Hydrogen")

    def test_electron_stops_at_plate_and_rejects_relativistic_inputs(self):
        result = run_electron_field_demo(seconds=1e-7, dt=3e-8)
        self.assertTrue(result["hit_plate"])
        self.assertEqual(result["final_position_m"], [0.0, -0.05])
        self.assertLess(result["elapsed_s"], 3e-8)
        with self.assertRaisesRegex(ValueError, "classical model limit"):
            run_electron_field_demo(electric_field_v_m=1e9)
        with self.assertRaisesRegex(ValueError, "positive"):
            run_elephant_ledge_demo(dt=0)

    def test_isotope_half_life_units_and_limits(self):
        catalog = load_catalog("isotopes")
        self.assertAlmostEqual(catalog.get("4h")["half_life_s"] / 1e-24, 139.0)
        nickel = catalog.get("12ni")
        self.assertIsNone(nickel["half_life_s"])
        self.assertEqual(nickel["half_life_bound"], "lower")
        self.assertAlmostEqual(nickel["half_life_limit_s"] / 1e-21, 5.0)


class TestWorldSimHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        path = Path(temp.name) / "catalog.sqlite3"
        build_index(path, catalogs=("elements",))
        index = CatalogIndex(path)

        class QuietHandler(WorldSimHandler):
            def log_message(self, *_):
                pass

        def handler(*args):
            return QuietHandler(*args, index=index)

        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        worker = Thread(target=server.serve_forever)
        worker.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(worker.join)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}"

    def read_json(self, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = Request(self.url + path, data=data, headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    def test_search_and_full_entry(self):
        result = self.read_json("/api/search?catalog=elements&q=neon&limit=1")
        self.assertEqual(result["entries"][0]["id"], "ne")
        full = self.read_json("/api/entry?catalog=elements&id=ne")
        self.assertEqual(full["entry"]["atomic_number"], 10)
        self.assertIn("source", full["meta"])
        with self.assertRaises(HTTPError) as error:
            self.read_json("/api/entry?catalog=particles&id=electron")
        with error.exception as response:
            self.assertEqual(response.code, 404)
            self.assertEqual(json.load(response)["code"], "catalog_not_indexed")

    def test_experiment_route(self):
        spec = self.read_json("/api/orbit-example")
        result = self.read_json("/api/simulate", spec)
        self.assertEqual([body["id"] for body in result["bodies"]], ["sun", "earth"])
        with self.assertRaises(HTTPError) as error:
            self.read_json("/api/simulate", {**spec, "steps": True})
        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_repository_internals_are_not_served(self):
        for path in ("/.git/config", "/data/%2e%2e/.git/config", "/worldsim/server.py"):
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as error:
                    urlopen(self.url + path, timeout=5)
                self.assertEqual(error.exception.code, 404)
                error.exception.close()


if __name__ == "__main__":
    unittest.main()
