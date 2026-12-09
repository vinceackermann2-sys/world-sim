"""2-D scene dynamics: place a catalogued thing in a world and watch it move.

This is the "drag it in and simulate it" layer on top of the catalogs.
Two scenes ship in v0.2:

* **Elephant on grass** — a catalogued African elephant (real mass range,
  hip height, foot size, walking speed) walks on a grass heightfield,
  goes over a ledge, falls ballistically under Earth gravity, and lands
  with impact forces computed from kinetic energy absorbed over a declared
  leg-flex + soil-compression stopping distance.
* **Electron in an electric field** — a single catalogued electron between
  capacitor plates: qE acceleration with the real electron mass/charge,
  plus its de Broglie wavelength and rest energy from the particle catalog.

Declared approximations (registered in docs/PHYSICS.md, never hidden):
elephant locomotion while supported is kinematic gait at the catalogued
walking speed (friction-limited acceleration); the body is a point at hip
height (no rotational/torque dynamics, no soft-tissue injury model);
soil is a linear compression spring. The electron demo uses a classical
constant-acceleration trajectory with a speed limit. It does not model
the quantum wavefunction. Air drag on the elephant is negligible at these speeds
and omitted; on the electron it is physically absent in vacuum.
"""

import math
from dataclasses import dataclass, field

from .catalog import Catalog, load_catalogs
from .constants import C_LIGHT, ELEMENTARY_CHARGE, ELECTRON_MASS_KG, PLANCK_H

EARTH_G = 9.80665  # m/s^2, standard gravity (conventional exact value)
LEG_FLEX_STOP_M = 0.35  # declared: vertical travel legs+body absorb an impact over
SOIL_STOP_M = 0.10      # declared: additional turf/topsoil compression during impact


def describe_entry(catalogs: dict[str, Catalog], catalog_name: str, entry_id: str) -> dict:
    """Human/agent inspection of any catalogued thing ("see how it is")."""
    entry = dict(catalogs[catalog_name].get(entry_id))
    entry["catalog"] = catalog_name
    if catalog_name == "particles" and entry.get("mass_mev_c2") is not None:
        mev_joules = float(entry["mass_mev_c2"]) * 1e6 * ELEMENTARY_CHARGE
        entry["derived"] = {
            "mass_kg": mev_joules / (C_LIGHT * C_LIGHT),
            "rest_energy_mev": entry["mass_mev_c2"],
        }
    return entry


@dataclass
class Terrain:
    """Step heightfield: segments of (x_start, x_end, height_m, material_id)."""

    segments: list[tuple[float, float, float, str]]

    def height_at(self, x: float) -> float:
        for x0, x1, y, _ in self.segments:
            if x0 <= x < x1:
                return y
        return self.segments[-1][2] if x >= self.segments[-1][1] else self.segments[0][2]

    def material_at(self, x: float) -> str:
        for x0, x1, _y, mat in self.segments:
            if x0 <= x < x1:
                return mat
        return self.segments[-1][3] if x >= self.segments[-1][1] else self.segments[0][3]


@dataclass
class ElephantState:
    x: float
    y: float  # hip/body centre height (feet are at y - hip_height_m)
    vx: float = 0.0
    vy: float = 0.0
    mass_kg: float = 4800.0  # instance choice inside catalogued range [2700, 6000]
    hip_height_m: float = 1.9
    target_speed_m_s: float = 1.4
    foot_diameter_m: float = 0.35
    stride_length_m: float = 1.9
    walking: bool = True
    supported: bool = True
    phase_rad: float = 0.0
    crouch_m: float = 0.0
    distance_walked_m: float = 0.0
    max_impact_speed_m_s: float = 0.0
    max_peak_force_n: float = 0.0
    events: list[dict] = field(default_factory=list)

    @property
    def foot_area_total_m2(self) -> float:
        return 4.0 * math.pi * (self.foot_diameter_m / 2.0) ** 2

    @property
    def weight_n(self) -> float:
        return self.mass_kg * EARTH_G

    @property
    def standing_ground_pressure_pa(self) -> float:
        return self.weight_n / self.foot_area_total_m2


class ElephantScene:
    def __init__(self, catalogs: dict[str, Catalog], terrain: Terrain, elephant: ElephantState):
        self.catalogs = catalogs
        self.terrain = terrain
        self.el = elephant
        self.time_s = 0.0
        entry = catalogs["organisms"].get("african_elephant")
        # Instance values must come from the catalog, not be invented here.
        self.el.mass_kg = float(self.el.mass_kg)
        assert entry["typical_mass_kg_range"][0] <= self.el.mass_kg <= entry["typical_mass_kg_range"][1]
        self.el.hip_height_m = float(entry["hip_height_standing_m"])
        self.el.target_speed_m_s = float(entry["walking_speed_m_s"])
        self.el.foot_diameter_m = float(entry["foot_diameter_m"])

    def _soil(self, x: float) -> dict:
        return self.catalogs["materials"].get(self.terrain.material_at(x))

    def step(self, dt: float) -> None:
        el = self.el
        self.time_s += dt
        ground_y = self.terrain.height_at(el.x)
        soil = self._soil(el.x)
        mu = float(soil["friction_mu"])
        stiffness = float(soil["compression_stiffness_pa_per_m"])

        if el.supported:
            # Terrain fell away beyond leg extension? -> ballistic fall begins.
            if ground_y < (el.y - el.hip_height_m) - 0.35:
                el.supported = False
                el.vy = 0.0
                el.events.append({"t": round(self.time_s, 3), "event": "left_ground_ledge",
                                    "x": round(el.x, 3), "ground_drop_m": round((el.y - el.hip_height_m) - ground_y, 3)})
            else:
                # Kinematic gait at catalogued speed, friction-limited acceleration.
                target_vx = el.target_speed_m_s if el.walking else 0.0
                max_dv = mu * EARTH_G * dt
                el.vx += max(-max_dv, min(max_dv, target_vx - el.vx))
                dx = el.vx * dt
                el.x += dx
                el.distance_walked_m += dx
                el.phase_rad += 2.0 * math.pi * dx / el.stride_length_m
                el.crouch_m *= math.exp(-dt / 0.5)  # legs recover from crouch
                new_ground = self.terrain.height_at(el.x)
                # Terrain may have fallen away at the NEW x this step (ledge crossed
                # mid-step): then the elephant is airborne -- do NOT snap y down.
                if new_ground < (el.y - el.hip_height_m) - 0.35:
                    el.supported = False
                    el.vy = 0.0
                    el.events.append({"t": round(self.time_s, 3), "event": "left_ground_ledge",
                                        "x": round(el.x, 3), "ground_drop_m": round((el.y - el.hip_height_m) - new_ground, 3)})
                    return
                el.y = new_ground + el.hip_height_m - el.crouch_m
                el.vy = 0.0
                return

        if not el.supported:
            el.vy -= EARTH_G * dt
            el.x += el.vx * dt
            el.y += el.vy * dt
            ground_y = self.terrain.height_at(el.x)
            feet_y = el.y - el.hip_height_m
            if feet_y <= ground_y:
                soil = self._soil(el.x)
                stiffness = float(soil["compression_stiffness_pa_per_m"])
                impact_speed = abs(el.vy)
                stopping_m = LEG_FLEX_STOP_M + SOIL_STOP_M
                peak_force = el.weight_n + el.mass_kg * impact_speed**2 / (2.0 * stopping_m)
                peak_pressure = peak_force / el.foot_area_total_m2
                sink_m = min(0.40, peak_pressure / stiffness)
                el.max_impact_speed_m_s = max(el.max_impact_speed_m_s, impact_speed)
                el.max_peak_force_n = max(el.max_peak_force_n, peak_force)
                el.events.append({
                    "t": round(self.time_s, 3), "event": "impact",
                    "x": round(el.x, 3), "impact_speed_m_s": round(impact_speed, 3),
                    "peak_force_n": round(peak_force, 1),
                    "peak_force_multiple_of_weight": round(peak_force / el.weight_n, 2),
                    "peak_ground_pressure_kpa": round(peak_pressure / 1000.0, 1),
                    "soil_sink_m": round(sink_m, 3),
                    "mean_stopping_force_n": round(peak_force, 1),
                    "note": "mean normal force over the assumed stopping distance = weight + KE/d; legacy peak fields report the same estimate",
                })
                el.crouch_m = sink_m
                el.y = ground_y + el.hip_height_m - el.crouch_m
                el.vy = 0.0
                el.vx *= 0.4  # forward momentum partly absorbed in landing stumble (declared)
                el.supported = True
                el.events.append({"t": round(self.time_s, 3), "event": "standing_again", "x": round(el.x, 3)})

    def measure_static_sink_m(self, x: float) -> float:
        """Equilibrium turf compression under standing weight at position x."""
        soil = self._soil(x)
        return self.el.standing_ground_pressure_pa / float(soil["compression_stiffness_pa_per_m"])

    def report(self) -> dict:
        el = self.el
        return {
            "entity": "african_elephant",
            "instance_mass_kg": el.mass_kg,
            "weight_n": round(el.weight_n, 1),
            "standing_ground_pressure_kpa": round(el.standing_ground_pressure_pa / 1000.0, 1),
            "static_turf_sink_m": round(self.measure_static_sink_m(el.x), 3),
            "hip_height_m": el.hip_height_m,
            "walking_speed_m_s": el.target_speed_m_s,
            "final_position_m": [round(el.x, 3), round(el.y, 3)],
            "distance_walked_m": round(el.distance_walked_m, 3),
            "max_impact_speed_m_s": round(el.max_impact_speed_m_s, 3),
            "max_peak_force_n": round(el.max_peak_force_n, 1),
            "max_mean_stopping_force_n": round(el.max_peak_force_n, 1),
            "events": el.events,
            "time_s": round(self.time_s, 3),
        }


def run_elephant_ledge_demo(catalogs: dict[str, Catalog] | None = None, seconds: float = 30.0, dt: float = 0.02) -> dict:
    """Grass plateau (2 m) ending in a ledge over a grass pit; elephant walks right."""
    if not math.isfinite(dt) or dt <= 0 or not math.isfinite(seconds) or seconds < 0:
        raise ValueError("use a positive finite timestep and a nonnegative finite duration")
    catalogs = catalogs or load_catalogs(("organisms", "materials"))
    terrain = Terrain([
        (-20.0, 10.0, 2.0, "grassland_turf"),
        (10.0, 40.0, 0.0, "grassland_turf"),
    ])
    elephant = ElephantState(x=-5.0, y=2.0 + 1.9)
    scene = ElephantScene(catalogs, terrain, elephant)
    start_sink = scene.measure_static_sink_m(elephant.x)
    while scene.time_s < seconds:
        scene.step(dt)
    report = scene.report()
    report["standing_sink_at_start_m"] = round(start_sink, 3)
    report["terrain"] = "grass plateau y=2.0 m for x<10, ledge drop to pit floor y=0.0 for x>=10"
    return report


@dataclass
class ElectronState:
    x: float = 0.0
    y: float = 0.0  # plates at y = +/- plate_half_gap_m; field points +y (E from - plate to + plate convention declared)
    vx: float = 0.0
    vy: float = 0.0
    plate_half_gap_m: float = 0.05
    hit_plate: bool = False


def de_broglie_wavelength_m(speed_m_s: float) -> float:
    """lambda = h/(gamma*m*v). Relativistic momentum; classical limit gamma->1."""
    if speed_m_s <= 0:
        return math.inf
    gamma = 1.0 / math.sqrt(1.0 - (speed_m_s / C_LIGHT) ** 2)
    return PLANCK_H / (gamma * ELECTRON_MASS_KG * speed_m_s)


def run_electron_field_demo(catalogs: dict[str, Catalog] | None = None,
                            electric_field_v_m: float = 1000.0,
                            seconds: float = 2e-8, dt: float = 1e-10) -> dict:
    """One catalogued electron released at rest between plates, E = 1000 V/m, 20 ns.

    q = -e, so acceleration is opposite the field: a = -e*E/m (real constants).
    (At 1000 V/m an electron crosses a 10 cm gap in ~24 ns, hence the short
    window.) The constant-acceleration solution stops at first plate contact.
    The dt parameter is retained for compatibility with callers of the old
    integrator. The analytic solution does not depend on the timestep.
    """
    if not math.isfinite(dt) or dt <= 0 or not math.isfinite(seconds) or seconds < 0:
        raise ValueError("use a positive finite timestep and a nonnegative finite duration")
    if not math.isfinite(electric_field_v_m):
        raise ValueError("electric field must be finite")
    catalogs = catalogs or load_catalogs(("particles",))
    entry = catalogs["particles"].get("electron")
    charge = float(entry["charge_e"]) * ELEMENTARY_CHARGE
    mass = ELECTRON_MASS_KG
    accel_y = charge * electric_field_v_m / mass  # negative: electron accelerates against E
    if not math.isfinite(accel_y):
        raise ValueError("field exceeds the model's numeric range")
    st = ElectronState()
    contact_s = math.sqrt(2 * st.plate_half_gap_m / abs(accel_y)) if accel_y else math.inf
    elapsed_s = min(seconds, contact_s)
    speed = abs(accel_y) * elapsed_s
    if speed >= 0.05 * C_LIGHT:
        raise ValueError("electron exceeds the classical model limit of 5% of light speed")
    hit_plate = seconds >= contact_s
    y = math.copysign(st.plate_half_gap_m, accel_y) if hit_plate else 0.5 * accel_y * elapsed_s * elapsed_s
    return {
        "entity": "electron",
        "catalog": describe_entry(catalogs, "particles", "electron"),
        "electric_field_v_m": electric_field_v_m,
        "acceleration_m_s2": accel_y,
        "final_speed_m_s": speed,
        "final_position_m": [0.0, y],
        "analytic_position_y_m": y if not hit_plate else None,
        "elapsed_s": elapsed_s,
        "hit_plate": hit_plate,
        "de_broglie_wavelength_m": de_broglie_wavelength_m(speed) if speed > 0 else None,
        "note": "classical trajectory = expectation value; a real electron is a wavefunction (quantum regime).",
    }
