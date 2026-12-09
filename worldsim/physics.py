"""Physics law registry: formulas with explicit validity domains.

Every function states where it breaks. A simulator that applies a law
outside its domain silently produces wrong physics; world-sim's rule is
that approximations must be declared, never hidden.
"""

import math

from .constants import (
    AVOGADRO,
    BOLTZMANN_K,
    C_LIGHT,
    ELEMENTARY_CHARGE,
    G_NEWTON,
    PLANCK_H,
)

EPSILON_0 = 8.854_187_8128e-12  # F/m, derived from measured constants (CODATA 2018 approx)


def gravity_force(m1_kg: float, m2_kg: float, r_m: float) -> float:
    """Newtonian gravity |F| = G m1 m2 / r^2.

    Valid: weak fields, slow motion vs c, separations >> body radii.
    Breaks: strong fields / Mercury-like perihelion precession (needs GR),
    inside bodies (r -> 0 singularity is unphysical).
    """
    if r_m <= 0:
        raise ValueError("separation must be positive")
    return G_NEWTON * m1_kg * m2_kg / (r_m * r_m)


def gravitational_parameter(m_kg: float) -> float:
    """mu = G*M (m^3/s^2), the only combination that matters for orbits."""
    return G_NEWTON * m_kg


def circular_orbit_speed(mu: float, r_m: float) -> float:
    """v = sqrt(mu/r) for a circular orbit. Breaks for eccentric orbits (use vis-viva)."""
    return math.sqrt(mu / r_m)


def escape_velocity(m_kg: float, r_m: float) -> float:
    """v_esc = sqrt(2GM/r). Newtonian; GR corrects near compact objects."""
    return math.sqrt(2.0 * G_NEWTON * m_kg / r_m)


def vis_viva_speed(mu: float, r_m: float, semi_major_axis_m: float) -> float:
    """v = sqrt(mu * (2/r - 1/a)). Exact for two-body Newtonian orbits."""
    return math.sqrt(mu * (2.0 / r_m - 1.0 / semi_major_axis_m))


def orbital_period(mu: float, semi_major_axis_m: float) -> float:
    """Kepler's 3rd law: T = 2*pi*sqrt(a^3/mu). Two-body only."""
    return 2.0 * math.pi * math.sqrt(semi_major_axis_m**3 / mu)


def kinetic_energy(m_kg: float, v_m_s: float) -> float:
    """Classical KE. Relativistic form required as v -> c."""
    return 0.5 * m_kg * v_m_s * v_m_s


def mass_energy_joules(m_kg: float) -> float:
    """E = m c^2. Rest energy. Binding energies are deviations from this."""
    return m_kg * C_LIGHT * C_LIGHT


def coulomb_force(q1_c: float, q2_c: float, r_m: float) -> float:
    """Coulomb's law in vacuum. Breaks inside media (use permittivity) and at
    atomic scales (quantum mechanics replaces point-charge orbits)."""
    if r_m <= 0:
        raise ValueError("separation must be positive")
    return q1_c * q2_c / (4.0 * math.pi * EPSILON_0 * r_m * r_m)


def photon_energy_joules(wavelength_m: float) -> float:
    """E = h c / lambda. Exact for a photon."""
    return PLANCK_H * C_LIGHT / wavelength_m


def ideal_gas_pressure(n_mol: float, temp_k: float, volume_m3: float) -> float:
    """P = nRT/V. Valid for dilute gases; fails near condensation / high P
    (use van der Waals or real-gas tables)."""
    return n_mol * AVOGADRO * BOLTZMANN_K * temp_k / volume_m3


def arrhenius_rate(k0: float, activation_energy_j_mol: float, temp_k: float) -> float:
    """k = k0 * exp(-Ea / RT). Empirical kinetics; k0 itself is often T-dependent."""
    return k0 * math.exp(-activation_energy_j_mol / (AVOGADRO * BOLTZMANN_K * temp_k))


def fick_diffusion_flux(diffusivity_m2_s: float, concentration_gradient_per_m: float) -> float:
    """Fick's 1st law: J = -D * dc/dx (sign handled by caller via gradient)."""
    return -diffusivity_m2_s * concentration_gradient_per_m


def boltzmann_entropy(microstates: int) -> float:
    """S = k_B ln W. W must be a count of microstates of an isolated system."""
    if microstates < 1:
        raise ValueError("microstates must be >= 1")
    return BOLTZMANN_K * math.log(microstates)


def schwarzschild_radius(m_kg: float) -> float:
    """r_s = 2GM/c^2. GR result; Newtonian gravity is meaningless at/inside it."""
    return 2.0 * G_NEWTON * m_kg / (C_LIGHT * C_LIGHT)


def tree_above_ground_biomass_kg(dbh_cm: float, height_m: float, wood_density_g_cm3: float) -> float:
    """Chave et al. 2014 Eq. 4 (pantropical, height measured):
    AGB = 0.0673 * (rho * D^2 * H)^0.976, output kg.

    UNITS ARE THE TRAP: D in cm (at 1.3 m), H in m, rho in g/cm^3.
    Derived from 4,004 harvested tropical/subtropical trees (DBH 5-212 cm);
    residual sigma 0.357 (log scale); underestimates trees >30 Mg by ~20%.
    Breaks for palms (DBH uncoupled from biomass), bamboo, buttressed trees
    (measure above buttress), multi-stemmed coppice. Carbon stock is NOT
    computed here: AGB * ~0.47-0.50 requires stating the fraction used.
    """
    return 0.0673 * (wood_density_g_cm3 * dbh_cm**2 * height_m) ** 0.976


def lorentz_factor(v_m_s: float) -> float:
    """gamma = 1/sqrt(1 - v^2/c^2). Special relativity, inertial frames."""
    beta2 = (v_m_s / C_LIGHT) ** 2
    if beta2 >= 1.0:
        raise ValueError("speed must be < c")
    return 1.0 / math.sqrt(1.0 - beta2)
