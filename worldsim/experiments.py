"""Reproducible experiments built on the simulation kernels."""

import math

from .catalog import load_catalog
from .constants import AU_M, C_LIGHT, G_NEWTON
from .world import World, v_norm, v_sub

ORBIT_MODEL = {
    "id": "newtonian-orbits-v1",
    "name": "Newtonian point-mass gravity",
    "equation": "d²rᵢ/dt² = Σⱼ≠ᵢ G mⱼ (rⱼ − rᵢ) / |rⱼ − rᵢ|³",
    "integrator": "velocity Verlet (fixed timestep)",
    "frame": "Inertial Cartesian coordinates in SI units",
    "validity": ["Weak gravitational fields", "Speeds below 1% of light speed in this lab",
                 "Disjoint, approximately spherical bodies", "Check convergence by reducing the timestep"],
    "omits": ["Relativity", "Tidal forces", "Oblateness", "Contact dynamics", "External perturbations"],
    "source": "https://ssd.jpl.nasa.gov/horizons/manual.html",
}

MAX_BODIES = 8
MAX_STEPS = 8192


def _number(value, name, minimum, maximum):
    if (type(value) not in (int, float)
            or not minimum <= value <= maximum
            or not math.isfinite(value)):
        raise ValueError(f"{name} must be a finite number in [{minimum}, {maximum}]")
    return float(value)


def _vector(value, name, limit):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{name} must contain three coordinates")
    return tuple(_number(component, name, -limit, limit) for component in value)


def circular_example():
    """Idealized barycentric Sun and Earth; initial states are synthetic."""
    catalog = load_catalog("bodies")
    sun = catalog.get("sun")["mass_kg"]
    earth = catalog.get("earth")["mass_kg"]
    speed = math.sqrt(G_NEWTON * (sun + earth) / AU_M)
    period = 2 * math.pi * AU_M / speed
    return {
        "model": ORBIT_MODEL["id"],
        "dt_s": period / 512,
        "steps": 512,
        "bodies": [
            {
                "id": body_id,
                "position_m": [fraction * AU_M, 0, 0],
                "velocity_m_s": [0, fraction * speed, 0],
            }
            for body_id, fraction in (("sun", -earth / (sun + earth)), ("earth", sun / (sun + earth)))
        ],
    }


def _check_domain(bodies, radii, previous_positions=None):
    for i, body in enumerate(bodies):
        if v_norm(body.velocity_m_s) >= 0.01 * C_LIGHT:
            raise ValueError(f"{body.name} reaches the lab speed limit (1% of light speed)")
        for j in range(i):
            other = bodies[j]
            offset = v_sub(body.position_m, other.position_m)
            if previous_positions is not None:
                # Verlet's drift between two kicks is a straight line. Check
                # its closest approach so a large step cannot skip contact.
                previous = v_sub(previous_positions[i], previous_positions[j])
                drift = v_sub(offset, previous)
                drift_squared = sum(component**2 for component in drift)
                if drift_squared:
                    fraction = -sum(a * b for a, b in zip(previous, drift)) / drift_squared
                    fraction = min(1.0, max(0.0, fraction))
                    offset = tuple(a + fraction * b for a, b in zip(previous, drift))
            distance = v_norm(offset)
            if distance <= radii[i] + radii[j]:
                raise ValueError(f"{body.name} and {other.name} overlap; reduce dt or use another model")


def run_experiment(spec):
    if not isinstance(spec, dict) or spec.get("model") != ORBIT_MODEL["id"]:
        raise ValueError(f"model must be {ORBIT_MODEL['id']}")
    steps = spec.get("steps")
    if type(steps) is not int or not 1 <= steps <= MAX_STEPS:
        raise ValueError(f"steps must be an integer in [1, {MAX_STEPS}]")
    dt = _number(spec.get("dt_s"), "dt_s", 1e-6, 1e9)
    bodies = spec.get("bodies")
    if not isinstance(bodies, list) or not 2 <= len(bodies) <= MAX_BODIES:
        raise ValueError(f"bodies must contain between 2 and {MAX_BODIES} initial states")

    catalog = load_catalog("bodies")
    world = World(catalogs={"bodies": catalog})
    radii = []
    labels = []
    for item in bodies:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError("each body requires a catalog id")
        entry_id = item["id"]
        try:
            entry = catalog.get(entry_id)
        except KeyError:
            raise ValueError(f"unknown body {entry_id!r}") from None
        position = _vector(item.get("position_m"), "position_m", 1e18)
        velocity = _vector(item.get("velocity_m_s"), "velocity_m_s", 0.01 * C_LIGHT)
        world.add_body(entry_id, position, velocity)
        radii.append(max(entry.get("ellipsoid_semi_axes_m") or [entry["radius_m"]]))
        labels.append({"id": entry_id, "name": entry["name"], "mass_kg": entry["mass_kg"]})

    def frame():
        return {"time_s": world.time_s,
                "positions_m": [body.position_m for body in world.bodies]}

    _check_domain(world.bodies, radii)
    initial_energy = world.total_mechanical_energy()
    maximum_energy_deviation = 0.0
    stride = math.ceil(steps / 256)
    frames = [frame()]
    for step in range(1, steps + 1):
        previous_positions = [body.position_m for body in world.bodies]
        world.step_gravity(dt)
        _check_domain(world.bodies, radii, previous_positions)
        energy = world.total_mechanical_energy()
        maximum_energy_deviation = max(maximum_energy_deviation, abs(energy - initial_energy))
        if step % stride == 0 or step == steps:
            frames.append(frame())

    return {
        "model": ORBIT_MODEL,
        "bodies": labels,
        "frames": frames,
        "final_velocities_m_s": [body.velocity_m_s for body in world.bodies],
        "diagnostics": {
            "initial_energy_j": initial_energy,
            "final_energy_j": energy,
            "max_energy_deviation_j": maximum_energy_deviation,
            "relative_max_energy_deviation": maximum_energy_deviation / abs(initial_energy)
            if initial_energy else None,
        },
    }
