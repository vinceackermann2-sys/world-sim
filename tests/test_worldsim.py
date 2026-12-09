"""Tests: run from repo root with  python -m unittest discover -s tests -v"""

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
        for name in ["particles", "elements", "bodies", "molecules", "materials",
                     "cells", "organisms", "foods"]:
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
        ent = world.add("foods", "sweet_potato_raw", position_m=(1.0, 0.0, 0.0))
        self.assertEqual(ent["id"], "sweet_potato_raw")

    def test_plant_cell_has_chloroplasts_animal_does_not(self):
        cells = self.cats["cells"]
        self.assertIn("chloroplasts", cells.get("plant_cell")["organelles"])
        self.assertNotIn("chloroplasts", cells.get("animal_cell")["organelles"])


if __name__ == "__main__":
    unittest.main()
