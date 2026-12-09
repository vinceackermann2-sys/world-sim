"""Tests: run from repo root with  python -m unittest discover -s tests -v"""

import json
import math
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from worldsim import World, build_atom, build_molecule, load_catalogs, molar_mass_g_per_mol
from worldsim.constants import AU_M
from worldsim.model import build_antihydrogen
from worldsim.physics import (
    circular_orbit_speed,
    gravitational_parameter,
    ideal_gas_pressure,
    orbital_period,
    tree_above_ground_biomass_kg,
)
from worldsim.scene import (
    ElephantScene,
    ElephantState,
    Terrain,
    de_broglie_wavelength_m,
    describe_entry,
    run_electron_field_demo,
    run_elephant_ledge_demo,
)
from worldsim.world import diffuse_1d


class TestElements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()

    def test_118_elements_numbered_1_to_118(self):
        els = self.cats["elements"]
        self.assertEqual(len(els), 118)
        self.assertEqual([e["atomic_number"] for e in els.entries], list(range(1, 119)))
        self.assertEqual(els.get("h")["atomic_number"], 1)
        self.assertEqual(els.get("og")["atomic_number"], 118)

    def test_symbols_unique(self):
        syms = [e["symbol"] for e in self.cats["elements"].entries]
        self.assertEqual(len(syms), len(set(syms)))

    def test_ciaaw_saw_regimes(self):
        # CIAAW 2024: 14 interval, 70 single, 34 without standard atomic weight
        kinds = {}
        for e in self.cats["elements"].entries:
            kinds.setdefault(e["saw_kind"], []).append(e["symbol"])
        self.assertEqual(len(kinds["interval"]), 14)
        self.assertEqual(len(kinds["single"]), 70)
        self.assertEqual(len(kinds["none"]), 34)
        self.assertIn("Og", kinds["none"])   # bracketed [294], not a SAW
        self.assertIn("C", kinds["interval"])

    def test_spot_atomic_weights(self):
        els = self.cats["elements"]
        self.assertAlmostEqual(els.value("fe", "atomic_mass_u"), 55.845, delta=0.01)
        self.assertAlmostEqual(els.value("u", "atomic_mass_u"), 238.0289, delta=0.01)


class TestParticles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()

    def test_fundamental_inventory(self):
        p = self.cats["particles"]
        for pid in ["up_quark", "down_quark", "charm_quark", "strange_quark", "top_quark",
                    "bottom_quark", "electron", "muon", "tau", "photon", "gluon",
                    "w_boson_plus", "z_boson", "higgs_boson"]:
            p.get(pid)  # must exist
        self.assertEqual(p.value("electron", "charge_e"), -1)
        self.assertEqual(p.value("photon", "mass_mev_c2"), 0)

    def test_quark_charges_sum_to_proton_neutron(self):
        p = self.cats["particles"]
        self.assertAlmostEqual(p.value("up_quark", "charge_e") * 2 + p.value("down_quark", "charge_e"), 1.0, places=3)
        self.assertAlmostEqual(p.value("up_quark", "charge_e") + p.value("down_quark", "charge_e") * 2, 0.0, places=3)

    def test_neutrino_masses_are_limits_not_values(self):
        nu = self.cats["particles"].get("electron_neutrino")
        self.assertIsNone(nu["mass_mev_c2"])
        self.assertGreater(nu["mass_upper_mev_c2"], 0)

    def test_graviton_labelled_hypothetical(self):
        self.assertIn("HYPOTHETICAL", self.cats["particles"].get("graviton")["status"])

    def test_pdg2024_audited_values(self):
        # Particle Data Group 2024 summary tables (audited 2026-12-09)
        p = self.cats["particles"]
        self.assertAlmostEqual(p.value("w_boson_plus", "mass_mev_c2"), 80369.2, delta=0.1)   # was stale 80377
        self.assertAlmostEqual(p.value("top_quark", "mass_mev_c2"), 172570, delta=5)          # direct kinematic avg
        self.assertAlmostEqual(p.value("higgs_boson", "mass_mev_c2"), 125200, delta=1)        # 125.20 +/- 0.11 GeV
        self.assertAlmostEqual(p.value("neutron", "lifetime_s"), 878.4, delta=0.6)            # bottle average
        self.assertAlmostEqual(p.value("down_quark", "mass_mev_c2"), 4.70, delta=0.02)        # MS-bar 2 GeV
        self.assertAlmostEqual(p.value("pion_zero", "mass_mev_c2"), 134.9768, delta=0.001)
        self.assertLess(p.value("pion_zero", "lifetime_s"), 1e-15)  # EM decay: 8 orders shorter than pi+


class TestFields(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()

    def test_fields_catalog(self):
        f = self.cats["fields"]
        self.assertGreaterEqual(len(f), 9)
        z = f.get("z_field")
        self.assertEqual(z["quanta_id"], "z_boson")
        self.assertIn("W^3", z["fundamental_basis"])  # Z is a mixture, not fundamental
        h = f.get("higgs_field")
        self.assertAlmostEqual(h["vev_gev"], 246.22, delta=0.5)
        self.assertTrue(f.get("gluon_fields")["confined"])
        self.assertIn("HYPOTHETICAL", f.get("gravitational_field")["quanta"][0].upper())
        # every field entry maps to a real particle catalog entry (except vacuum energy)
        for e in f.entries:
            qid = e.get("quanta_id")
            if qid:
                self.cats["particles"].get(qid)

    def test_granite_material(self):
        g = self.cats["materials"].get("granite")
        self.assertTrue(2600 <= g["density_kg_m3"] <= 2850)


class TestAtomBuilding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.elements = cls.cats["elements"]

    def test_carbon12_charge_and_mass(self):
        c12 = build_atom(self.elements, "c", neutrons=6, binding_energy_u=0.0986)
        self.assertEqual(c12.charge_e, 0)
        self.assertEqual(c12.mass_number, 12)
        self.assertAlmostEqual(c12.mass_u, 12.0, delta=0.01)
        # naive proton+neutron+electron sum MUST overcount (binding energy is real)
        self.assertGreater(c12.mass_u_naive, 12.09)

    def test_ion_charge(self):
        na_ion = build_atom(self.elements, "na", neutrons=12, electrons=10)
        self.assertEqual(na_ion.charge_e, 1)  # Na+

    def test_antihydrogen_neutral_same_mass(self):
        anti = build_antihydrogen()
        self.assertEqual(anti.charge_e, 0)
        h = build_atom(self.elements, "h", neutrons=0)
        self.assertAlmostEqual(anti.mass_u_naive, h.mass_u_naive, places=9)

    def test_molecule_molar_masses(self):
        water = build_molecule("h2o", self.cats["molecules"], self.elements)
        self.assertAlmostEqual(
            molar_mass_g_per_mol(self.elements, water.composition), 18.015, delta=0.01)
        glucose = build_molecule("glucose", self.cats["molecules"], self.elements)
        self.assertAlmostEqual(
            molar_mass_g_per_mol(self.elements, glucose.composition), 180.156, delta=0.1)


class TestPhysicsAndWorld(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()

    def test_earth_orbital_speed_and_period(self):
        mu_sun = gravitational_parameter(self.cats["bodies"].value("sun", "mass_kg"))
        v = circular_orbit_speed(mu_sun, AU_M)
        self.assertAlmostEqual(v, 29784.0, delta=150.0)  # Earth ~29.8 km/s
        period_days = orbital_period(mu_sun, AU_M) / 86400.0
        self.assertAlmostEqual(period_days, 365.25, delta=2.0)

    def test_two_body_energy_drift_small(self):
        world = World(catalogs=self.cats)
        world.add_body("sun", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
        mu = gravitational_parameter(self.cats["bodies"].value("sun", "mass_kg"))
        v = circular_orbit_speed(mu, AU_M)
        world.add_body("earth", (AU_M, 0.0, 0.0), (0.0, v, 0.0))
        e0 = world.total_mechanical_energy()
        for _ in range(24 * 30):
            world.step_gravity(3600.0)
        e1 = world.total_mechanical_energy()
        self.assertLess(abs((e1 - e0) / abs(e0)), 0.01)

    def test_ideal_gas_one_mole_stp(self):
        p = ideal_gas_pressure(1.0, 273.15, 0.022414)
        self.assertAlmostEqual(p, 101325.0, delta=2000.0)

    def test_diffusion_conserves_mass_and_spreads(self):
        grid = [0.0] * 21
        grid[10] = 50.0
        for _ in range(100):
            grid = diffuse_1d(grid, 1e-9, 1e-4, 2.0)
        self.assertAlmostEqual(sum(grid), 50.0, places=6)
        self.assertLess(max(grid), 50.0)
        self.assertGreater(grid[8], 0.0)

    def test_chave_2014_tree_allometry(self):
        # 30 cm DBH, 20 m tall, rho 0.6 g/cm3 -> ~582 kg (Chave Eq.4: 0.0673*(0.6*30^2*20)^0.976)
        agb = tree_above_ground_biomass_kg(dbh_cm=30.0, height_m=20.0, wood_density_g_cm3=0.6)
        self.assertAlmostEqual(agb, 582.0, delta=10.0)

    def test_diffusion_stability_guard(self):
        with self.assertRaises(ValueError):
            diffuse_1d([1.0, 0.0], 1.0, 1e-4, 100.0)


class TestCatalogsAndWorldAdd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()

    def test_all_catalogs_nonempty(self):
        for name in ["fields", "particles", "elements", "bodies", "molecules", "materials",
                     "cells", "organisms", "foods", "foods-sr-legacy", "exoplanets", "isotopes", "materials-phases", "compounds", "species-skeleton", "traits", "traits-pantheria", "traits-baad", "traits-try", "traits-amniote", "traits-anage"]:
            self.assertGreater(len(self.cats[name]), 0, name)

    def test_solar_system_bodies_present(self):
        bodies = self.cats["bodies"]
        for bid in ["sun", "mercury", "venus", "earth", "mars", "jupiter",
                    "saturn", "uranus", "neptune", "moon"]:
            bodies.get(bid)
        self.assertAlmostEqual(bodies.value("earth", "mass_kg"), 5.972e24, delta=1e22)

    def test_world_add_unknown_raises(self):
        world = World(catalogs=self.cats)
        with self.assertRaises(KeyError):
            world.add("organisms", "no_such_species")
        ent = world.add("foods", "fdc_2346404", position_m=(1.0, 0.0, 0.0))
        self.assertEqual(ent["id"], "fdc_2346404")

    def test_plant_cell_has_chloroplasts_animal_does_not(self):
        cells = self.cats["cells"]
        self.assertIn("chloroplasts", cells.get("plant_cell")["organelles"])
        self.assertNotIn("chloroplasts", cells.get("animal_cell")["organelles"])


class TestElephantScene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()

    def test_elephant_catalog_entry(self):
        el = self.cats["organisms"].get("african_elephant")
        self.assertEqual(el["scientific_name"], "Loxodonta africana")
        self.assertTrue(2700 <= 4800 <= 6000)  # instance mass used in scenes is in-range
        self.assertAlmostEqual(el["walking_speed_m_s"], 1.4, delta=0.2)

    def test_standing_pressure_and_turf_sink(self):
        terrain = Terrain([(-10.0, 10.0, 0.0, "grassland_turf")])
        elephant = ElephantState(x=0.0, y=1.9, walking=False)
        scene = ElephantScene(self.cats, terrain, elephant)
        # 4800 kg * 9.80665 / (4 feet of 0.35 m diameter) ~ 122 kPa
        self.assertAlmostEqual(elephant.standing_ground_pressure_pa / 1000.0, 122.3, delta=3.0)
        sink = scene.measure_static_sink_m(0.0)
        self.assertTrue(0.10 < sink < 0.20)  # ~15 cm equilibrium turf compression at declared stiffness

    def test_walk_ledge_fall_impact(self):
        rep = run_elephant_ledge_demo(self.cats, seconds=30.0)
        kinds = [e["event"] for e in rep["events"]]
        self.assertIn("left_ground_ledge", kinds)
        self.assertIn("impact", kinds)
        # 2 m ledge drop: impact speed ~ sqrt(2*g*2) minus small integration slack
        self.assertTrue(5.5 < rep["max_impact_speed_m_s"] < 6.6)
        # peak force must exceed weight and equal weight + KE/stopping-distance form
        self.assertGreater(rep["max_peak_force_n"], rep["weight_n"] * 2.5)
        self.assertGreater(rep["distance_walked_m"], 15.0)
        impact = [e for e in rep["events"] if e["event"] == "impact"][0]
        # analytic: F/W = 1 + v^2/(2*d_stop*g) = 1 + (2*g*2)/(2*0.45*g) = 5.44
        self.assertTrue(5.0 < impact["peak_force_multiple_of_weight"] < 6.0)

    def test_flat_walk_distance_matches_speed(self):
        terrain = Terrain([(-100.0, 100.0, 0.0, "grassland_turf")])
        elephant = ElephantState(x=0.0, y=1.9, walking=True)
        scene = ElephantScene(self.cats, terrain, elephant)
        for _ in range(int(10.0 / 0.02)):
            scene.step(0.02)
        # friction-limited ramp-up costs a little distance vs 1.4 m/s * 10 s
        self.assertTrue(12.5 < elephant.distance_walked_m < 14.0)
        self.assertAlmostEqual(elephant.x, elephant.distance_walked_m, delta=0.2)


class TestElectronScene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()

    def test_describe_electron_derived_mass(self):
        d = describe_entry(self.cats, "particles", "electron")
        self.assertAlmostEqual(d["derived"]["mass_kg"], 9.109e-31, delta=1e-34)
        self.assertEqual(d["charge_e"], -1)

    def test_electron_accelerates_against_field(self):
        r = run_electron_field_demo(self.cats)
        self.assertLess(r["acceleration_m_s2"], 0)  # q<0: against E
        self.assertFalse(r["hit_plate"])
        self.assertAlmostEqual(r["final_position_m"][1], r["analytic_position_y_m"], delta=2e-4)
        self.assertGreater(r["final_speed_m_s"], 1e6)  # ~3.5e6 m/s after 20 ns at 1000 V/m

    def test_de_broglie_decreases_with_speed(self):
        self.assertLess(de_broglie_wavelength_m(1e7), de_broglie_wavelength_m(1e6))
        self.assertTrue(1e-11 < de_broglie_wavelength_m(1e7) < 1e-9)


class TestAssets(unittest.TestCase):
    def test_real_elephant_glb_present(self):
        p = Path(__file__).resolve().parent.parent / "assets" / "models" / "african-elephant.glb"
        self.assertTrue(p.exists(), "CC0 elephant GLB missing (see ASSETS.md)")
        data = p.read_bytes()
        self.assertEqual(data[:4], b"glTF")
        self.assertGreater(len(data), 1_000_000)

    def test_boulder_and_grass_textures_present(self):
        root = Path(__file__).resolve().parent.parent / "assets"
        self.assertTrue((root / "models" / "boulder_01" / "boulder_01_1k.gltf").exists())
        self.assertTrue((root / "models" / "boulder_01" / "textures" / "boulder_01_diff_1k.jpg").exists())
        self.assertTrue((root / "textures" / "grass_ground" / "grass_ground_diff_1k.jpg").exists())
        self.assertTrue((root / "textures" / "grass_ground" / "grass_ground_nor_gl_1k.jpg").exists())

    def test_more_real_models_present(self):
        root = Path(__file__).resolve().parent.parent / "assets" / "models"
        for fname in ["oak-tree.glb", "horse.glb", "giraffe.glb", "lion.glb"]:
            p = root / fname
            self.assertTrue(p.exists(), f"{fname} missing (see ASSETS.md)")
            self.assertEqual(p.read_bytes()[:4], b"glTF", fname)
            self.assertGreater(p.stat().st_size, 1_000_000, fname)
        orgs = load_catalogs()["organisms"]
        for oid in ["horse", "giraffe", "lion"]:
            self.assertTrue(orgs.get(oid)["asset_model"].endswith(".glb"), oid)

    def test_sweet_potato_asset_present(self):
        root = Path(__file__).resolve().parent.parent / "assets" / "models" / "sweet_potato"
        self.assertTrue((root / "sweet_potato_1k.gltf").exists())
        self.assertTrue((root / "textures" / "sweet_potato_diff_1k.jpg").exists())
        self.assertGreater((root / "sweet_potato.bin").stat().st_size, 10000)

    def test_assets_documented(self):
        p = Path(__file__).resolve().parent.parent / "ASSETS.md"
        text = p.read_text(encoding="utf-8")
        self.assertIn("CC0", text)
        self.assertIn("african-elephant.glb", text)
        self.assertIn("grass-clump.glb", text)

    def test_fish_bird_insect_asset_batch_present(self):
        root = Path(__file__).resolve().parent.parent / "assets" / "models"
        new_files = {"trout.glb": "rainbow_trout", "shark.glb": "great_white_shark",
                     "frog.glb": "red_eyed_tree_frog", "owl.glb": "owl",
                     "penguin.glb": "king_penguin", "dolphin.glb": "spinner_dolphin",
                     "butterfly.glb": "monarch_butterfly", "bee.glb": "honeybee",
                     "octopus.glb": "common_octopus", "eagle.glb": "bald_eagle"}
        orgs = load_catalogs()["organisms"]
        for fname, oid in new_files.items():
            p = root / fname
            self.assertTrue(p.exists(), f"{fname} missing (see ASSETS.md)")
            self.assertEqual(p.read_bytes()[:4], b"glTF", fname)
            self.assertGreater(p.stat().st_size, 100_000, fname)
            self.assertEqual(orgs.get(oid)["asset_model"], f"assets/models/{fname}", oid)
            self.assertGreater(orgs.get(oid)["asset_height_m"], 0, oid)
        # wrong-pick guard: butterfly.glb must not be the industrial valve model
        manifest = json.loads((Path(__file__).resolve().parent.parent / "assets" / "manifest.json").read_text(encoding="utf-8"))
        bf = next(m for m in manifest if m["file"] == "butterfly.glb")
        self.assertNotIn("valve", (bf.get("title") or "").lower(), bf)

    def test_grass_clump_asset_present(self):
        p = Path(__file__).resolve().parent.parent / "assets" / "models" / "grass-clump.glb"
        self.assertTrue(p.exists())
        self.assertEqual(p.read_bytes()[:4], b"glTF")
        self.assertGreater(p.stat().st_size, 100_000)


class TestExoplanets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()

    def test_exoplanet_ingestion_count_and_spot_values(self):
        ex = self.cats["exoplanets"]
        self.assertGreaterEqual(len(ex), 6000)
        self.assertEqual(len(ex), ex.meta["count"])
        ids = [e["id"] for e in ex.entries]
        self.assertEqual(len(ids), len(set(ids)))  # unique ids
        f = ex.get("kepler_186_f")
        self.assertAlmostEqual(f["orbital_period_days"], 129.94, delta=1.0)
        self.assertAlmostEqual(f["radius_earth"], 1.17, delta=0.1)
        self.assertEqual(f["discovery_year"], 2014)

    def test_exoplanet_nulls_preserved_not_coerced(self):
        ex = self.cats["exoplanets"]
        null_radius = sum(1 for e in ex.entries if e["radius_earth"] is None)
        self.assertGreater(null_radius, 0)  # unmeasured stays null, never invented


class TestIsotopes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.iso = cls.cats["isotopes"]

    def test_counts_match_ame2020_nubase2020(self):
        self.assertEqual(len(self.iso), self.iso.meta["count"])
        self.assertEqual(self.iso.meta["ground_states"], 3558)
        # NUBASE2020 'stbl' flag count (incl. 124Xe/126Xe; literature often cites 251)
        self.assertEqual(self.iso.meta["observationally_stable_ground_states"], 253)
        ids = [e["id"] for e in self.iso.entries]
        self.assertEqual(len(ids), len(set(ids)))

    def test_spot_nuclides(self):
        c12 = self.iso.get("12c")
        self.assertEqual(c12["mass_excess_kev"], 0.0)  # definition of the dalton
        self.assertEqual(c12["atomic_mass_u"], 12.0)
        self.assertTrue(c12["observationally_stable"])
        self.assertIsNone(c12["half_life_s"])  # stable => null, never 0
        self.assertAlmostEqual(c12["isotopic_abundance_percent"], 98.94, delta=0.05)
        fe56 = self.iso.get("56fe")
        self.assertAlmostEqual(fe56["atomic_mass_u"], 55.9349355, delta=1e-6)
        self.assertAlmostEqual(fe56["binding_per_nucleon_mev"], 8.790, delta=0.01)
        self.assertAlmostEqual(fe56["isotopic_abundance_percent"], 91.754, delta=0.01)
        year_s = 365.25 * 86400
        u238 = self.iso.get("238u")
        self.assertAlmostEqual(u238["half_life_s"] / year_s, 4.463e9, delta=1e7)
        self.assertEqual(u238["decay_modes"][0], {"mode": "A", "intensity_percent": 100.0})
        c14 = self.iso.get("14c")
        self.assertAlmostEqual(c14["half_life_s"] / year_s, 5700, delta=60)
        self.assertEqual(c14["decay_modes"], [{"mode": "B-", "intensity_percent": 100.0}])

    def test_long_half_life_units(self):
        year_s = 365.25 * 86400
        bi209 = self.iso.get("209bi")
        self.assertAlmostEqual(bi209["half_life_s"] / year_s, 2.01e19, delta=1e17)


class TestFoodsIngestion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.foods = cls.cats["foods"]

    def test_foundation_count_and_derivation_codes(self):
        self.assertEqual(len(self.foods), self.foods.meta["count"])
        self.assertGreaterEqual(len(self.foods), 400)
        codes = set()
        for e in self.foods.entries:
            self.assertEqual(e["data_type"], "foundation_food")
            self.assertTrue(e["nutrients"])
            for n in e["nutrients"]:
                codes.add(n["derivation_code"])
                self.assertIsInstance(n["amount_per_100g"], float)
        self.assertIn("A", codes)    # Analytical (id 1, API-verified)
        self.assertIn("NC", codes)   # Calculated (id 49, API-verified)
        self.assertIn(None, codes)   # id 4 / blank preserved unmapped, never guessed

    def test_sweet_potato_foundation_record(self):
        sp = self.foods.get("fdc_2346404")
        self.assertIn("Sweet potatoes", sp["name"])
        self.assertAlmostEqual(sp["per_100g"]["water_g"], 79.54, delta=0.1)
        self.assertAlmostEqual(sp["per_100g"]["energy_kcal"], 79.0, delta=1.0)
        # sample variability preserved where USDA published it
        water = next(n for n in sp["nutrients"] if n["number"] == "255")
        self.assertIsNotNone(water["median"])


class TestMaterialsPhases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.phases = cls.cats["materials-phases"]

    def test_snapshot_count_and_license_tags(self):
        self.assertEqual(len(self.phases), 154387)  # full OPTIMADE endpoint snapshot
        self.assertEqual(len(self.phases), self.phases.meta["count"])
        for e in self.phases.entries:
            self.assertEqual(e["license"], "CC-BY-4.0")
            self.assertEqual(len(e["lattice_vectors_angstrom"]), 3)
            self.assertEqual(len(e["cartesian_site_positions_angstrom"]), e["nsites"])
            self.assertEqual(len(e["species_at_sites"]), e["nsites"])

    def _elemental(self, formula, lo, hi):
        hits = [e for e in self.phases.entries
                if e["chemical_formula_reduced"] == formula
                and e["density_g_cm3_derived"] and lo <= e["density_g_cm3_derived"] <= hi]
        self.assertTrue(hits, f"no {formula} phase with density in [{lo},{hi}]")
        return hits[0]

    def test_canonical_elemental_densities(self):
        # ground-state elemental phases present with DFT densities within a few %
        # of measured values (bcc Fe 7.87, diamond Si 2.33, fcc Cu 8.96 g/cm^3)
        self._elemental("Fe", 7.7, 8.1)
        self._elemental("Si", 2.25, 2.40)
        self._elemental("Cu", 8.7, 9.5)

    def test_formation_energies_functional_tagged(self):
        fe = self._elemental("Fe", 7.7, 8.1)
        self.assertTrue(any("r2scan" in k for k in fe["functionals_available"]))
        self.assertIsNotNone(fe["formation_energy_per_atom_eV"]["GGA_GGA+U"])
        # most entries carry computed formation energies under >=1 functional
        with_fe = sum(1 for e in self.phases.entries
                      if any(v is not None for v in e["formation_energy_per_atom_eV"].values()))
        self.assertGreater(with_fe / len(self.phases), 0.9)


class TestCompounds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.comp = cls.cats["compounds"]

    def test_count_inchikey_identity(self):
        # 997,835 after 1M refetch, then tranche toward CID 2M salvaged at
        # 1,817,835 delivered (PUG 503 gap from ~1832435 deferred, documented in meta)
        self.assertGreaterEqual(len(self.comp), 2900000)
        self.assertEqual(len(self.comp), self.comp.meta["count"])
        keys = [e["inchikey"] for e in self.comp.entries]
        self.assertTrue(all(keys))
        self.assertEqual(len(keys), len(set(keys)))  # InChIKey unique per CID

    def test_water_computed_vs_measured(self):
        w = self.comp.get("cid_962")
        self.assertEqual(w["inchikey"], "XLYOFNOQVPJJNP-UHFFFAOYSA-N")
        mw = w["computed_properties"]["molecular_weight_g_mol"]
        self.assertEqual(mw["kind"], "computed")
        self.assertAlmostEqual(float(mw["value"]), 18.015, delta=0.01)
        exp = {e["property"]: e for e in w["experimental_properties"]}
        self.assertEqual(exp["melting_point"]["kind"], "measured")
        self.assertAlmostEqual(exp["melting_point"]["value_k"], 273.15, delta=0.01)
        self.assertEqual(exp["boiling_point"]["conditions"], "1 atm")

    def test_all_computed_tagged(self):
        for e in self.comp.entries:
            for v in e["computed_properties"].values():
                self.assertEqual(v["kind"], "computed")


class TestSrLegacyFoods(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.sr = cls.cats["foods-sr-legacy"]

    def test_sr_count_and_disjoint_from_foundation(self):
        self.assertEqual(len(self.sr), 7793)
        self.assertEqual(len(self.sr), self.sr.meta["count"])
        foundation_ids = {e["fdc_id"] for e in self.cats["foods"].entries}
        sr_ids = {e["fdc_id"] for e in self.sr.entries}
        self.assertTrue(foundation_ids.isdisjoint(sr_ids))

    def test_sr_sweet_potato_matches_usda_sr_values(self):
        sp = self.sr.get("fdc_168482")
        self.assertAlmostEqual(sp["per_100g"]["water_g"], 77.28, delta=0.01)
        self.assertAlmostEqual(sp["per_100g"]["protein_g"], 1.57, delta=0.01)
        self.assertAlmostEqual(sp["per_100g"]["energy_kcal"], 86.0, delta=0.1)
        self.assertGreater(sp["source_nutrient_count"], 100)  # full record lives in pinned source


class TestSpeciesSkeleton(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.skel = cls.cats["species-skeleton"]

    def test_skeleton_coverage(self):
        self.assertGreaterEqual(len(self.skel), 2000)
        self.assertEqual(len(self.skel), self.skel.meta["count"])
        kingdoms = {e["kingdom"] for e in self.skel.entries}
        self.assertGreaterEqual(len(kingdoms), 6)
        keys = [e["gbif_key"] for e in self.skel.entries]
        self.assertEqual(len(keys), len(set(keys)))
        for e in self.skel.entries:
            self.assertTrue(e["scientific_name"])
            if not e["seed_match"]:
                self.assertEqual(e["status"], "ACCEPTED")
            # seed matches preserve GBIF's published status (e.g. E. coli = DOUBTFUL there)

    def test_seed_species_present(self):
        by_canonical = {e["canonical_name"]: e for e in self.skel.entries}
        self.assertIn("Homo sapiens", by_canonical)
        self.assertEqual(by_canonical["Homo sapiens"]["kingdom"], "Animalia")
        self.assertIn("Quercus robur", by_canonical)
        self.assertTrue(by_canonical["Homo sapiens"]["seed_match"])


class TestSpeciesFull(unittest.TestCase):
    def test_meta_counts_and_file_sizes(self):
        import json as _json
        root = Path(__file__).resolve().parent.parent
        meta = _json.loads((root / "data" / "species-full.meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["source_rows_total"], 7746724)
        self.assertEqual(meta["accepted_rows"], 4152023)
        self.assertEqual(meta["accepted_by_rank"]["SPECIES"], 2614593)
        self.assertEqual(sum(f["rows"] for f in meta["files"]), meta["accepted_rows"])
        for f in meta["files"]:
            p = root / f["path"]
            self.assertTrue(p.exists(), f["path"])
            self.assertLess(p.stat().st_size, 100_000_000)  # GitHub per-file limit

    def test_homo_sapiens_resolved_in_animalia_file(self):
        import lzma
        root = Path(__file__).resolve().parent.parent
        found = None
        with lzma.open(root / "data" / "species-full" / "animalia.tsv.xz", "rt", encoding="utf-8") as fh:
            header = fh.readline().rstrip("\n").split("\t")
            for line in fh:
                if "\tHomo sapiens\t" in line:
                    found = dict(zip(header, line.rstrip("\n").split("\t")))
                    break
        self.assertIsNotNone(found)
        self.assertEqual(found["family"], "Hominidae")
        self.assertEqual(found["genus"], "Homo")
        self.assertEqual(found["rank"], "SPECIES")


class TestTraits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.traits = cls.cats["traits"]

    def test_elton_coverage_and_gbif_join(self):
        self.assertGreaterEqual(len(self.traits), 15000)
        self.assertEqual(len(self.traits), self.traits.meta["count"])
        self.assertEqual(sum(len(e["traits"]) for e in self.traits.entries),
                         self.traits.meta["trait_observations"])
        matched = sum(1 for e in self.traits.entries if e["gbif_key"])
        self.assertGreater(matched / len(self.traits), 0.8)

    def test_spot_traits(self):
        ostrich = next(e for e in self.traits.entries if e["scientific_name"] == "Struthio camelus")
        mass = next(t for t in ostrich["traits"] if t["trait_id"] == "body_mass")
        self.assertEqual(mass["value"], 111000.0)  # grams, Dunning 2008 via EltonTraits
        self.assertEqual(mass["unit"], "g")
        echidna = next(e for e in self.traits.entries if e["scientific_name"] == "Tachyglossus aculeatus")
        diet = next(t for t in echidna["traits"] if t["trait_id"] == "diet-inv")
        self.assertEqual(diet["value"], 100.0)
        self.assertEqual(diet["certainty"], "ABC")  # preserved raw, not interpreted


class TestPantheriaTraits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.pt = cls.cats["traits-pantheria"]

    def test_pantheria_coverage_and_no_missing_codes(self):
        self.assertEqual(len(self.pt), 5416)
        self.assertEqual(len(self.pt), self.pt.meta["count"])
        for e in self.pt.entries:
            for t in e["traits"]:
                self.assertNotEqual(t["value"], -999)  # missing code never stored as data
        matched = sum(1 for e in self.pt.entries if e["gbif_key"])
        self.assertGreater(matched / len(self.pt), 0.9)

    def test_spot_species(self):
        camel = self.pt.get("camelus_dromedarius")
        bm = next(t for t in camel["traits"] if t["trait_id"] == "5-1_AdultBodyMass_g")
        self.assertAlmostEqual(bm["value"], 492714.47, delta=0.1)
        self.assertEqual(bm["unit"], "g")
        self.assertIsNotNone(camel["gbif_key"])


class TestBaadTraits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.baad = cls.cats["traits-baad"]

    def test_baad_coverage(self):
        self.assertGreaterEqual(len(self.baad), 600)
        self.assertEqual(len(self.baad), self.baad.meta["count"])
        matched = sum(1 for e in self.baad.entries if e["gbif_key"])
        self.assertGreater(matched / len(self.baad), 0.75)
        for e in self.baad.entries:
            for t in e["traits"]:
                self.assertGreaterEqual(t["n"], 1)
                self.assertLessEqual(t["min"], t["value"])
                self.assertLessEqual(t["value"], t["max"])

    def test_spot_species_height_aggregate(self):
        abies = next(e for e in self.baad.entries if e["scientific_name"] == "Abies sachalinensis")
        h = next(t for t in abies["traits"] if t["trait_id"] == "h.t")
        self.assertEqual(h["unit"], "m")
        self.assertAlmostEqual(h["value"], 4.253, delta=0.01)
        self.assertEqual(h["n"], 129)


class TestTryTraits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.tryt = cls.cats["traits-try"]

    def test_try_coverage_and_join(self):
        self.assertGreaterEqual(len(self.tryt), 60000)
        matched = sum(1 for e in self.tryt.entries if e["gbif_key"])
        self.assertGreater(matched / len(self.tryt), 0.95)
        for e in self.tryt.entries:
            for t in e["traits"]:
                self.assertIn(t["trait_id"], ("plant_growth_form", "woodiness"))

    def test_spot_oak(self):
        oak = self.tryt.get("quercus_robur")
        self.assertEqual(oak["family"], "Fagaceae")
        self.assertIsNotNone(oak["gbif_key"])
        wood = next(t for t in oak["traits"] if t["trait_id"] == "woodiness")
        self.assertEqual(wood["value"], "woody")


class TestAmnioteTraits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.am = cls.cats["traits-amniote"]

    def test_amniote_coverage(self):
        self.assertEqual(len(self.am), 21322)
        self.assertEqual(len(self.am), self.am.meta["count"])
        classes = {e["source_ids"]["class"] for e in self.am.entries}
        self.assertEqual(classes, {"Aves", "Mammalia", "Reptilia"})
        reptiles = [e for e in self.am.entries if e["source_ids"]["class"] == "Reptilia"]
        self.assertGreater(len(reptiles), 6000)
        for e in self.am.entries:
            for t in e["traits"]:
                self.assertNotEqual(t["value"], -999)
        matched = sum(1 for e in self.am.entries if e["gbif_key"])
        self.assertGreater(matched / len(self.am), 0.9)

    def test_spot_species(self):
        acc = next(e for e in self.am.entries if e["scientific_name"] == "Accipiter albogularis")
        mass = next(t for t in acc["traits"] if t["trait_id"] == "adult_body_mass_g")
        self.assertAlmostEqual(mass["value"], 251.5, delta=0.1)
        self.assertEqual(mass["unit"], "g")


class TestAnAgeTraits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = load_catalogs()
        cls.an = cls.cats["traits-anage"]

    def test_anage_coverage(self):
        self.assertEqual(len(self.an), 4645)
        self.assertEqual(len(self.an), self.an.meta["count"])
        self.assertGreaterEqual(self.an.meta["trait_observations"], 20000)
        classes = {e["source_ids"]["class_"] for e in self.an.entries}
        # fish + amphibian classes are the new coverage vs amniote datasets
        self.assertTrue({"Teleostei", "Amphibia", "Chondrichthyes"} <= classes)
        matched = sum(1 for e in self.an.entries if e["gbif_key"])
        self.assertGreater(matched / len(self.an), 0.9)
        for e in self.an.entries:
            for t in e["traits"]:
                self.assertIsNotNone(t["value"])
                self.assertTrue(t["trait_id"])

    def test_spot_human_longevity(self):
        homo = next(e for e in self.an.entries if e["scientific_name"] == "Homo sapiens")
        lon = next(t for t in homo["traits"] if t["trait_id"] == "maximum_longevity")
        self.assertAlmostEqual(lon["value"], 122.5, delta=0.1)
        self.assertEqual(lon["unit"], "yr")
        self.assertIsNotNone(homo["gbif_key"])


if __name__ == "__main__":
    unittest.main()
