"""The World: a container agents/humans populate and integrate.

``World.add`` is the programmatic form of "drag anything into the world":
any catalog entry (particle, element, body, molecule, organism, food...)
can be placed with a position, then stepped. Dynamics currently cover
Newtonian N-body gravity (semi-implicit Euler; declared approximation,
valid for solar-system work) and 1-D diffusion. Both declare their limits.
"""

import math
from dataclasses import dataclass, field

from .catalog import Catalog, load_catalogs
from .constants import G_NEWTON

Vec3 = tuple[float, float, float]


def v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def v_norm(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


@dataclass
class BodyState:
    name: str
    mass_kg: float
    position_m: Vec3
    velocity_m_s: Vec3


@dataclass
class World:
    catalogs: dict[str, Catalog] = field(default_factory=load_catalogs)
    bodies: list[BodyState] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    time_s: float = 0.0

    # --- placement (the "drag anything in" API) ---------------------------------
    def add(self, catalog_name: str, entry_id: str, position_m: Vec3 = (0.0, 0.0, 0.0), **extra) -> dict:
        catalog = self.catalogs[catalog_name]
        entry = catalog.get(entry_id)  # raises KeyError if unknown -- nothing is silently invented
        entity = {"catalog": catalog_name, "id": entry_id, "name": entry.get("name"), "position_m": position_m, **extra}
        self.entities.append(entity)
        return entity

    def add_body(self, catalog_id: str, position_m: Vec3, velocity_m_s: Vec3) -> BodyState:
        entry = self.catalogs["bodies"].get(catalog_id)
        body = BodyState(entry["name"], float(entry["mass_kg"]), tuple(position_m), tuple(velocity_m_s))
        self.bodies.append(body)
        return body

    # --- Newtonian N-body gravity ------------------------------------------------
    def step_gravity(self, dt_s: float) -> None:
        """Semi-implicit Euler pairwise gravity. Energy drift grows with dt;
        use small steps relative to the shortest orbital period. GR, relativity
        and collisions are NOT modelled."""
        n = len(self.bodies)
        accelerations: list[Vec3] = [(0.0, 0.0, 0.0)] * n
        for i in range(n):
            for j in range(n):
                if i == j:
                    continue
                bi, bj = self.bodies[i], self.bodies[j]
                r = v_sub(bj.position_m, bi.position_m)
                dist = v_norm(r)
                if dist == 0.0:
                    raise ValueError(f"bodies {bi.name} and {bj.name} occupy the same point")
                a_mag = G_NEWTON * bj.mass_kg / (dist * dist)
                accelerations[i] = v_add(accelerations[i], v_scale(r, a_mag / dist))
        for body, acc in zip(self.bodies, accelerations):
            body.velocity_m_s = v_add(body.velocity_m_s, v_scale(acc, dt_s))
            body.position_m = v_add(body.position_m, v_scale(body.velocity_m_s, dt_s))
        self.time_s += dt_s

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

    Stability requires dt <= dx^2 / (2D); enforced. Total mass is conserved
    exactly (no-flux ends merely mirror the boundary cell)."""
    if dt_s > dx_m * dx_m / (2.0 * diffusivity_m2_s):
        raise ValueError("explicit diffusion unstable: reduce dt or increase dx")
    n = len(concentration)
    out = list(concentration)
    r = diffusivity_m2_s * dt_s / (dx_m * dx_m)
    for i in range(n):
        left = concentration[i - 1] if i > 0 else concentration[i]
        right = concentration[i + 1] if i < n - 1 else concentration[i]
        out[i] = concentration[i] + r * (left - 2.0 * concentration[i] + right)
    return out
