import math
import unittest

from worldsim.catalog import DATA_DIR, Catalog
from worldsim.constants import G_NEWTON
from worldsim.world import BodyState, World, diffuse_1d


class TestGravityIntegrator(unittest.TestCase):
    def _circular_orbit(self, steps):
        separation = 1e8
        mass = 1e24
        angular_speed = math.sqrt(2 * G_NEWTON * mass / separation**3)
        speed = angular_speed * separation / 2
        period = math.tau / angular_speed
        first = BodyState("first", mass, (-separation / 2, 0, 0), (0, -speed, 0))
        second = BodyState("second", mass, (separation / 2, 0, 0), (0, speed, 0))
        world = World(catalogs={}, bodies=[first, second])
        initial_energy = world.total_mechanical_energy()
        largest_energy_error = 0.0
        for _ in range(steps):
            world.step_gravity(period / steps)
            error = abs(world.total_mechanical_energy() / initial_energy - 1)
            largest_energy_error = max(largest_energy_error, error)

        self.assertAlmostEqual(world.time_s / period, 1, places=12)
        self.assertAlmostEqual(first.position_m[0] + second.position_m[0], 0, places=9)
        self.assertAlmostEqual(first.position_m[1] + second.position_m[1], 0, places=9)
        for first_velocity, second_velocity in zip(first.velocity_m_s, second.velocity_m_s):
            self.assertAlmostEqual(first_velocity + second_velocity, 0, places=12)
        # Compare z angular momentum per unit mass in the orbital plane.
        x, y, _ = second.position_m
        vx, vy, _ = second.velocity_m_s
        self.assertAlmostEqual((x * vy - y * vx) / (separation * speed / 2), 1, places=12)
        self.assertLess(largest_energy_error, 2e-6)
        position_error = math.dist(second.position_m, (separation / 2, 0, 0))
        return position_error

    def test_halving_step_improves_orbital_error_at_second_order(self):
        coarse_error = self._circular_orbit(128)
        fine_error = self._circular_orbit(256)
        self.assertGreater(coarse_error / fine_error, 3.9)
        self.assertLess(coarse_error / fine_error, 4.1)

    def test_overlap_at_end_of_step_preserves_state(self):
        first = BodyState("first", 0, (-1, 0, 0), (1, 0, 0))
        second = BodyState("second", 0, (1, 0, 0), (-1, 0, 0))
        world = World(catalogs={}, bodies=[first, second])
        with self.assertRaisesRegex(ValueError, "occupy the same point"):
            world.step_gravity(1)
        self.assertEqual(world.time_s, 0)
        self.assertEqual(first.position_m, (-1, 0, 0))
        self.assertEqual(first.velocity_m_s, (1, 0, 0))
        self.assertEqual(second.position_m, (1, 0, 0))
        self.assertEqual(second.velocity_m_s, (-1, 0, 0))

    def test_invalid_steps_leave_time_and_position_untouched(self):
        body = BodyState("test body", 0, (0, 0, 0), (1, 0, 0))
        world = World(catalogs={}, bodies=[body])
        for dt in (-1, math.nan, math.inf):
            with self.subTest(dt=dt), self.assertRaises(ValueError):
                world.step_gravity(dt)
        world.step_gravity(0)
        self.assertEqual(world.time_s, 0)
        self.assertEqual(body.position_m, (0, 0, 0))
        world.step_gravity(1)
        self.assertEqual(world.time_s, 1)
        self.assertEqual(body.position_m, (1, 0, 0))

    def test_invalid_body_state_preserves_valid_body(self):
        valid = BodyState("valid", 0, (0, 0, 0), (1, 0, 0))
        invalid = (
            BodyState("negative mass", -1, (1, 0, 0), (0, 0, 0)),
            BodyState("infinite mass", math.inf, (1, 0, 0), (0, 0, 0)),
            BodyState("infinite position", 1, (math.inf, 0, 0), (0, 0, 0)),
            BodyState("undefined velocity", 1, (1, 0, 0), (math.nan, 0, 0)),
        )
        for body in invalid:
            world = World(catalogs={}, bodies=[valid, body])
            with self.subTest(body=body.name), self.assertRaises(ValueError):
                world.step_gravity(1)
            self.assertEqual(world.time_s, 0)
            self.assertEqual(valid.position_m, (0, 0, 0))


class TestDiffusionIntegrator(unittest.TestCase):
    def test_zero_diffusivity_returns_independent_copy(self):
        concentration = [0.0, 2.0, 0.0]
        result = diffuse_1d(concentration, 0, 1, 1)
        self.assertEqual(result, concentration)
        self.assertIsNot(result, concentration)

    def test_no_flux_boundary_and_positivity_at_stability_limit(self):
        concentration = [2.0, 0.0, 0.0]
        self.assertEqual(diffuse_1d(concentration, 1, 1, 0.5), [1.0, 1.0, 0.0])
        for _ in range(50):
            concentration = diffuse_1d(concentration, 1, 1, 0.5)
        self.assertAlmostEqual(math.fsum(concentration), 2)
        self.assertTrue(all(value >= 0 for value in concentration))
        with self.assertRaisesRegex(ValueError, "unstable"):
            diffuse_1d(concentration, 1, 1, 0.51)

    def test_invalid_diffusion_inputs(self):
        for grid, diffusivity, spacing, dt in (
            ([1], -1, 1, 1),
            ([1], math.inf, 1, 1),
            ([1], 1, 0, 1),
            ([1], 1, math.nan, 1),
            ([1], 1, 1, -1),
            ([1], 1, 1, math.nan),
            ([math.nan], 1, 1, 1),
            ([-1], 1, 1, 1),
        ):
            with self.subTest(grid=grid, diffusivity=diffusivity, spacing=spacing, dt=dt):
                with self.assertRaises(ValueError):
                    diffuse_1d(grid, diffusivity, spacing, dt)


class TestSolarSystemInputs(unittest.TestCase):
    def setUp(self):
        self.bodies = Catalog("bodies", DATA_DIR / "bodies.json")

    def test_recognized_dwarf_planets_include_unsupported_mass(self):
        dwarf_planets = {entry["id"] for entry in self.bodies.entries if entry["kind"] == "dwarf_planet"}
        self.assertTrue({"ceres", "pluto", "haumea", "makemake", "eris"} <= dwarf_planets)
        self.assertIsNone(self.bodies.get("makemake")["mass_kg"])

    def test_major_moons_are_linked_to_hosts_and_mass_matches_gm(self):
        moons = {
            "io": "jupiter",
            "europa": "jupiter",
            "ganymede": "jupiter",
            "callisto": "jupiter",
            "titan": "saturn",
            "triton": "neptune",
        }
        for ident, parent in moons.items():
            with self.subTest(moon=ident):
                moon = self.bodies.get(ident)
                self.assertEqual(moon["orbit_parent_id"], parent)
                self.assertEqual(self.bodies.get(parent)["kind"], "planet")
                self.assertAlmostEqual(
                    moon["mass_kg"],
                    moon["gm_m3_s2"] / G_NEWTON,
                    delta=moon["mass_uncertainty_kg"],
                )
