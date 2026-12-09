"""Cross-scale demo: particles -> atom -> molecule -> material -> cell -> food -> orbit.

Run from the repo root:  python examples/demo.py   (or: python -m worldsim demo)
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from worldsim import World, build_isotope_atom, build_molecule, load_catalogs, molar_mass_g_per_mol
from worldsim.catalog import CATALOG_NAMES, catalog_summary
from worldsim.constants import AU_M
from worldsim.physics import circular_orbit_speed, gravitational_parameter, orbital_period
from worldsim.world import diffuse_1d


def main() -> int:
    cats = load_catalogs(("elements", "particles", "isotopes", "molecules", "materials", "cells", "foods", "bodies"))
    elements, particles = cats["elements"], cats["particles"]

    print("=== LEVEL 0: particles ===")
    proton = particles.get("proton")
    print(f"proton: quark content {proton['quark_content']}, charge {proton['charge_e']}e, "
          f"mass {proton['mass_mev_c2']} MeV/c^2")
    grav = particles.get("graviton")
    print(f"graviton: status = {grav['status']} (included in the catalog, labelled hypothetical)")

    print("\n=== LEVEL 2: atoms, built from constituents ===")
    # Carbon-12: 6p + 6n + 6e. The evaluated mass includes the binding correction.
    c12 = build_isotope_atom(cats["isotopes"], "12c")
    print(f"C-12: charge={c12.charge_e}e, mass(naive sum)={c12.mass_u_naive:.4f} u, "
          f"mass(with binding)={c12.mass_u:.4f} u")
    h1 = build_isotope_atom(cats["isotopes"], "1h")
    print(f"H-1 atom: {h1.mass_u:.9f} u (evaluated AME2020 neutral mass)")
    anti = build_isotope_atom(cats["isotopes"], "1h", antimatter=True)
    print(f"antihydrogen: charge={anti.charge_e}e, mass={anti.mass_u:.9f} u (same as H-1 by CPT)")

    print("\n=== LEVEL 3: molecules ===")
    water = build_molecule("h2o", cats["molecules"], elements)
    print(f"H2O molar mass = {molar_mass_g_per_mol(elements, water.composition):.3f} g/mol")
    glucose = build_molecule("glucose", cats["molecules"], elements)
    print(f"glucose C6H12O6 molar mass = {molar_mass_g_per_mol(elements, glucose.composition):.3f} g/mol")

    print("\n=== LEVEL 4-6: material, cell, organism, food ===")
    print(f"liquid water density = {cats['materials'].value('water_liquid','density_kg_m3')} kg/m^3 (25 C)")
    print(f"plant cell organelles = {cats['cells'].get('plant_cell')['organelles']}")
    sp = cats["foods"].get("fdc_2346404")["per_100g"]
    grams = 250
    print(f"sweet potato (human example food), {grams} g: {sp['energy_kcal']*grams/100:.0f} kcal, "
          f"{sp['protein_g']*grams/100:.2f} g protein, {sp['potassium_mg']*grams/100:.0f} mg potassium")

    print("\n=== LEVEL 7: two-body orbit (Sun-Earth), then Moon around Earth ===")
    world = World(catalogs=cats)
    sun_mass = cats["bodies"].value("sun", "mass_kg")
    world.add_body("sun", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    v_earth = circular_orbit_speed(gravitational_parameter(sun_mass), AU_M)
    world.add_body("earth", (AU_M, 0.0, 0.0), (0.0, v_earth, 0.0))
    print(f"Earth circular speed at 1 AU: {v_earth:.1f} m/s; Kepler period: "
          f"{orbital_period(gravitational_parameter(sun_mass), AU_M)/86400:.2f} days")
    e0 = world.total_mechanical_energy()
    dt = 3600.0
    for _ in range(24 * 30):  # 30 days of hourly steps
        world.step_gravity(dt)
    e1 = world.total_mechanical_energy()
    earth = world.bodies[1]
    r_au = math.dist((0.0, 0.0, 0.0), earth.position_m) / AU_M
    print(f"after 30 simulated days: Earth at {r_au:.4f} AU, energy drift {(e1-e0)/abs(e0)*100:+.4f}%")

    print("\n=== diffusion sanity (Fick, no-flux box) ===")
    grid = [0.0] * 20
    grid[10] = 100.0
    total0 = sum(grid)
    for _ in range(200):
        grid = diffuse_1d(grid, diffusivity_m2_s=1e-9, dx_m=1e-4, dt_s=2.0)
    print(f"mass conserved: {sum(grid):.6f} vs {total0:.6f}; peak now {max(grid):.3f} (was 100)")

    print("\n=== catalog counts ===")
    for name in CATALOG_NAMES:
        _, count = catalog_summary(name)
        print(f"{name:<12} {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
