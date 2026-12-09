"""The World: a container agents/humans populate and integrate.

``World.add`` is the programmatic form of "drag anything into the world":
any catalog entry (particle, element, body, molecule, organism, food...)
can be placed with a position. Dynamics currently cover point-mass
Newtonian gravity and 1-D diffusion.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from .catalog import CATALOG_NAMES, Catalog, load_catalog
from .constants import G_NEWTON

Vec3 = tuple[float, float, float]


def v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def v_norm(a: Vec3) -> float:
    return math.hypot(*a)


@dataclass
class BodyState:
    name: str
    mass_kg: float
    position_m: Vec3
    velocity_m_s: Vec3


def _gravity_accelerations(bodies: list[BodyState], positions: list[Vec3]) -> list[Vec3]:
    accelerations = [(0.0, 0.0, 0.0)] * len(bodies)
    for i, body in enumerate(bodies):
        for j in range(i + 1, len(bodies)):
            other = bodies[j]
            offset = v_sub(positions[j], positions[i])
            distance = v_norm(offset)
            if distance == 0.0:
                raise ValueError(f"bodies {body.name} and {other.name} occupy the same point")
            if not math.isfinite(distance):
                raise ValueError("body separation exceeds the numeric range")
            direction = (offset[0] / distance, offset[1] / distance, offset[2] / distance)
            magnitude_i = G_NEWTON * other.mass_kg / distance / distance
            magnitude_j = G_NEWTON * body.mass_kg / distance / distance
            accelerations[i] = v_add(accelerations[i], v_scale(direction, magnitude_i))
            accelerations[j] = v_sub(accelerations[j], v_scale(direction, magnitude_j))
    return accelerations


class _CatalogMap(Mapping[str, Catalog]):
    def __getitem__(self, name):
        return load_catalog(name)

    def __iter__(self):
        return iter(CATALOG_NAMES)

    def __len__(self):
        return len(CATALOG_NAMES)


@dataclass
class World:
    catalogs: Mapping[str, Catalog] = field(default_factory=_CatalogMap)
    bodies: list[BodyState] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    time_s: float = 0.0

    # --- placement (the "drag anything in" API) ---------------------------------
    def add(self, catalog_name: str, entry_id: str, position_m: Vec3 = (0.0, 0.0, 0.0), **extra) -> dict:
        if {"catalog", "id", "name"}.intersection(extra):
            raise ValueError("catalog, id and name are reserved placement fields")
        if len(position_m) != 3 or not all(math.isfinite(value) for value in position_m):
            raise ValueError("position must be a finite three-vector")
        catalog = self.catalogs[catalog_name]
        entry = catalog.get(entry_id)  # raises KeyError if unknown -- nothing is silently invented
        entity = {"catalog": catalog_name, "id": entry_id, "name": entry.get("name"), "position_m": tuple(position_m), **extra}
        self.entities.append(entity)
        return entity

    def add_body(self, catalog_id: str, position_m: Vec3, velocity_m_s: Vec3) -> BodyState:
        entry = self.catalogs["bodies"].get(catalog_id)
        if entry.get("mass_kg") is None:
            raise ValueError(f"{entry['name']} has no catalogued mass for gravity")
        body = BodyState(entry["name"], float(entry["mass_kg"]), tuple(position_m), tuple(velocity_m_s))
        self.bodies.append(body)
        return body

    # --- Newtonian N-body gravity ------------------------------------------------
    def step_gravity(self, dt_s: float) -> None:
        """Advance point masses with the second-order velocity-Verlet method.

        Use a fixed step small relative to the shortest orbital period or
        encounter timescale. Relativistic corrections, contact and collisions
        are outside this model. Zero-mass test bodies feel gravity and do
        not contribute to it. A failed step leaves bodies and time intact.
        """
        if not math.isfinite(dt_s) or dt_s < 0:
            raise ValueError("time step must be finite and nonnegative")
        if dt_s == 0:
            return
        next_time = self.time_s + dt_s
        if not math.isfinite(next_time):
            raise ValueError("simulation time exceeds the numeric range")
        for body in self.bodies:
            if not math.isfinite(body.mass_kg) or body.mass_kg < 0:
                raise ValueError(f"mass for {body.name} must be finite and nonnegative")
            for vector in (body.position_m, body.velocity_m_s):
                if len(vector) != 3 or not all(math.isfinite(value) for value in vector):
                    raise ValueError(f"position and velocity for {body.name} must be finite three-vectors")

        half_step = dt_s / 2.0
        accelerations = _gravity_accelerations(self.bodies, [body.position_m for body in self.bodies])
        half_velocities = [
            v_add(body.velocity_m_s, v_scale(acceleration, half_step))
            for body, acceleration in zip(self.bodies, accelerations)
        ]
        next_positions = [
            v_add(body.position_m, v_scale(velocity, dt_s))
            for body, velocity in zip(self.bodies, half_velocities)
        ]
        if not all(math.isfinite(value) for position in next_positions for value in position):
            raise ValueError("body position exceeds the numeric range")

        next_accelerations = _gravity_accelerations(self.bodies, next_positions)
        next_velocities = [
            v_add(velocity, v_scale(acceleration, half_step))
            for velocity, acceleration in zip(half_velocities, next_accelerations)
        ]
        if not all(math.isfinite(value) for velocity in next_velocities for value in velocity):
            raise ValueError("body velocity exceeds the numeric range")

        for body, position, velocity in zip(self.bodies, next_positions, next_velocities):
            body.position_m = position
            body.velocity_m_s = velocity
        self.time_s = next_time

    def total_mechanical_energy(self) -> float:
        """Kinetic + Newtonian potential energy of the body system (J)."""
        ke = 0.0
        for b in self.bodies:
            v2 = sum(v * v for v in b.velocity_m_s)
            ke += 0.5 * b.mass_kg * v2
        pe = 0.0
        for i in range(len(self.bodies)):
            for j in range(i + 1, len(self.bodies)):
                bi, bj = self.bodies[i], self.bodies[j]
                dist = v_norm(v_sub(bj.position_m, bi.position_m))
                pe -= G_NEWTON * bi.mass_kg * bj.mass_kg / dist
        return ke + pe


def diffuse_1d(concentration: list[float], diffusivity_m2_s: float, dx_m: float, dt_s: float) -> list[float]:
    """Explicit Fick diffusion on a uniform grid, no-flux boundaries.

    Stability requires D * dt / dx^2 <= 1/2. Total mass is conserved
    up to floating-point rounding. Zero diffusivity or time returns a copy.
    """
    if not math.isfinite(dx_m) or dx_m <= 0:
        raise ValueError("cell spacing must be finite and positive")
    if not math.isfinite(dt_s) or dt_s < 0:
        raise ValueError("time step must be finite and nonnegative")
    if not math.isfinite(diffusivity_m2_s) or diffusivity_m2_s < 0:
        raise ValueError("diffusivity must be finite and nonnegative")
    if any(not math.isfinite(value) or value < 0 for value in concentration):
        raise ValueError("concentrations must be finite and nonnegative")
    if diffusivity_m2_s == 0 or dt_s == 0:
        return list(concentration)

    r = (diffusivity_m2_s * (dt_s / dx_m)) / dx_m
    if not math.isfinite(r) or r > 0.5:
        raise ValueError("explicit diffusion unstable: reduce dt or increase dx")
    if len(concentration) < 2:
        return list(concentration)

    # A boundary only exchanges mass with its single neighbor.
    out = [(1 - r) * concentration[0] + r * concentration[1]]
    for i in range(1, len(concentration) - 1):
        out.append((1 - 2 * r) * concentration[i] + r * concentration[i - 1] + r * concentration[i + 1])
    out.append(r * concentration[-2] + (1 - r) * concentration[-1])
    return out
