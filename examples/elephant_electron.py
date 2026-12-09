"""Literal-scene demo: drop an electron, inspect it; put an elephant on grass.

Run from repo root:  python examples/elephant_electron.py
(or: python -m worldsim scene electron | elephant ; python -m worldsim describe particles electron)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from worldsim import load_catalogs
from worldsim.scene import describe_entry, run_electron_field_demo, run_elephant_ledge_demo


def main() -> int:
    cats = load_catalogs()

    print("=== You drag in an electron. This is what it is (particle catalog) ===")
    e = describe_entry(cats, "particles", "electron")
    print(f"electron: charge {e['charge_e']}e, spin {e['spin']}, rest mass {e['mass_mev_c2']} MeV/c^2 "
          f"= {e['derived']['mass_kg']:.4e} kg, stable={e['stable']}, antiparticle={e['antiparticle']}")

    print("\n=== Electron released between plates (E = 1000 V/m) ===")
    r = run_electron_field_demo(cats)
    print(f"acceleration {r['acceleration_m_s2']:.4e} m/s^2 (against the field, q<0)")
    print(f"after 20 ns: speed {r['final_speed_m_s']:.4e} m/s, "
          f"y={r['final_position_m'][1]:.4e} m (analytic {r['analytic_position_y_m']:.4e} m), "
          f"hit plate: {r['hit_plate']}")
    print(f"de Broglie wavelength at that speed: {r['de_broglie_wavelength_m']:.4e} m")
    print("(classical trajectory = expectation value; the electron itself is a wavefunction)")

    print("\n=== Elephant on grass: walks, ledge, fall, impact ===")
    rep = run_elephant_ledge_demo(cats, seconds=30.0)
    print(f"instance mass {rep['instance_mass_kg']} kg (catalogued range 2700-6000), "
          f"weight {rep['weight_n']:.0f} N, standing hoof pressure {rep['standing_ground_pressure_kpa']} kPa, "
          f"static turf sink {rep['standing_sink_at_start_m']} m")
    for ev in rep["events"]:
        print(" ", ev)
    print(f"walked {rep['distance_walked_m']} m in {rep['time_s']} s; "
          f"max impact {rep['max_impact_speed_m_s']} m/s, peak landing force {rep['max_peak_force_n']:.0f} N")
    return 0


if __name__ == "__main__":
    sys.exit(main())
