import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from worldsim import build_isotope_atom, load_catalog, load_catalogs
from worldsim import catalog


class TestCatalogLoading(unittest.TestCase):
    def test_selective_loading_and_cache(self):
        with patch.object(catalog, "_CACHE", {}), patch.object(catalog, "_read_document", wraps=catalog._read_document) as read:
            particles = load_catalog("particles")
            self.assertEqual(particles.get("electron")["charge_e"], -1)
            self.assertEqual(load_catalogs(("particles",)), {"particles": particles})
            self.assertEqual(read.call_count, 1)
            self.assertEqual(read.call_args.args[0].name, "particles.json")

    def test_count_uses_declared_multipart_total(self):
        with TemporaryDirectory() as root:
            directory = Path(root) / "compounds"
            directory.mkdir()
            documents = [
                {"meta": {"count": 2}, "entries": [{"id": "first"}]},
                {"entries": [{"id": "second"}]},
            ]
            for index, document in enumerate(documents, start=1):
                with gzip.open(directory / f"part-{index:05d}.json.gz", "wt", encoding="utf-8") as file:
                    json.dump(document, file)
            with patch.object(catalog, "DATA_DIR", Path(root)), patch.object(catalog, "_read_document", wraps=catalog._read_document) as read:
                self.assertEqual(catalog.catalog_summary("compounds"), ({"count": 2}, 2))
                self.assertEqual(read.call_count, 1)


class TestEvaluatedIsotopeAtoms(unittest.TestCase):
    def test_carbon_12_uses_evaluated_atomic_mass(self):
        carbon = build_isotope_atom(load_catalog("isotopes"), "12c")
        self.assertEqual((carbon.protons, carbon.neutrons, carbon.electrons), (6, 6, 6))
        self.assertEqual(carbon.isotope_id, "12c")
        self.assertEqual(carbon.mass_u, 12.0)
        self.assertFalse(carbon.mass_is_naive_sum)

    def test_hydrogen_and_antihydrogen_include_electronic_binding(self):
        isotopes = load_catalog("isotopes")
        hydrogen = build_isotope_atom(isotopes, "1h")
        antihydrogen = build_isotope_atom(isotopes, "1h", antimatter=True)
        self.assertEqual(hydrogen.mass_u, 1.007825031898)
        self.assertGreater(hydrogen.mass_u_naive, hydrogen.mass_u)
        self.assertEqual(antihydrogen.mass_u, hydrogen.mass_u)
        self.assertEqual(antihydrogen.charge_e, 0)

    def test_estimates_and_free_neutron(self):
        isotopes = load_catalog("isotopes")
        self.assertTrue(build_isotope_atom(isotopes, "3li").mass_estimated)
        with self.assertRaises(ValueError):
            build_isotope_atom(isotopes, "1n")


class TestParticleConjugation(unittest.TestCase):
    def test_links_are_reciprocal_and_charge_reverses(self):
        particles = load_catalog("particles")
        for particle in particles.entries:
            if particle["id"] == "graviton":
                continue
            conjugate = particles.get(particle["antiparticle_id"])
            with self.subTest(particle=particle["id"]):
                self.assertEqual(conjugate["antiparticle_id"], particle["id"])
                self.assertEqual(conjugate["charge_e"], -particle["charge_e"])
                self.assertEqual(conjugate["mass_mev_c2"], particle["mass_mev_c2"])
                self.assertEqual(conjugate["spin"], particle["spin"])

    def test_distinct_antiparticles_and_self_conjugate_bosons(self):
        particles = load_catalog("particles")
        self.assertEqual(particles.get("anti_up_quark")["charge_e_fraction"], [-2, 3])
        antiproton = particles.get("antiproton")
        self.assertEqual(antiproton["quark_content"], "ubar ubar dbar")
        self.assertEqual(antiproton["property_provenance"]["kind"], "cpt_derived")
        self.assertEqual(particles.get("pion_minus")["quark_content"], "d ubar")
        self.assertEqual(particles.get("anti_alpha_particle")["charge_e"], -2)
        for identifier in ("photon", "z_boson", "higgs_boson", "pion_zero"):
            particle = particles.get(identifier)
            self.assertEqual(particle["conjugation"], "self_conjugate")
            self.assertEqual(particle["antiparticle_id"], identifier)

    def test_antineutrino_flavors_preserve_mass_bounds(self):
        particles = load_catalog("particles")
        for family in ("electron", "muon", "tau"):
            particle = particles.get(f"{family}_neutrino")
            antiparticle = particles.get(f"{family}_antineutrino")
            self.assertEqual(particle["weak_interaction_state"], "neutrino")
            self.assertEqual(antiparticle["weak_interaction_state"], "antineutrino")
            self.assertEqual(antiparticle["neutrino_nature"], "unresolved")
            self.assertIsNone(antiparticle["mass_mev_c2"])
            self.assertEqual(antiparticle["mass_limit_kind"], "upper_limit")
            self.assertEqual(antiparticle["mass_upper_mev_c2"], particle["mass_upper_mev_c2"])
