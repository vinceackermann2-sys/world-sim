"""Fundamental constants (SI).

Exact values are those fixed by the 2019 SI redefinition (exact by
definition, zero uncertainty). Measured values are CODATA 2022 with
standard uncertainty in parentheses in the comments.
Source: NIST CODATA 2022 wallet card / SI Brochure 9th ed.
https://physics.nist.gov/cuu/pdf/wallet_2022.pdf and https://www.bipm.org/en/publications/si-brochure
Data versions are pinned: a run must record CODATA-2022 (see docs/ARCHITECTURE.md).
"""

# Exact defining constants of the SI (2019)
C_LIGHT = 299_792_458.0            # m/s, exact
PLANCK_H = 6.626_070_15e-34        # J*s, exact
ELEMENTARY_CHARGE = 1.602_176_634e-19  # C, exact
BOLTZMANN_K = 1.380_649e-23        # J/K, exact
AVOGADRO = 6.022_140_76e23         # 1/mol, exact

# Exact by definition
AU_M = 149_597_870_700.0           # astronomical unit, m (exact since 2012)

# Measured constants (CODATA 2022)
G_NEWTON = 6.674_30e-11            # m^3 kg^-1 s^-2, 6.67430(15)e-11, rel. unc. ~2.2e-5
FINE_STRUCTURE_ALPHA = 7.297_352_564_3e-3  # 7.2973525643(11)e-3, dimensionless
ELECTRON_MASS_KG = 9.109_383_713_9e-31     # 9.1093837139(28)e-31
PROTON_MASS_KG = 1.672_621_925_95e-27      # 1.67262192595(52)e-27
NEUTRON_MASS_KG = 1.674_927_500_56e-27     # 1.67492750056(85)e-27
ATOMIC_MASS_UNIT_KG = 1.660_539_068_92e-27  # 1.66053906892(52)e-27
EPSILON_0 = 8.854_187_818_8e-12           # F/m, 8.8541878188(14)e-12

# Particle masses in unified atomic mass units (for atom building)
PROTON_MASS_U = 1.007_276_466_578_9     # 1.0072764665789(83)
NEUTRON_MASS_U = 1.008_664_916_06       # 1.00866491606(40)
ELECTRON_MASS_U = 5.485_799_090_441e-4  # 5.485799090441(97)e-4

EV_IN_JOULES = ELEMENTARY_CHARGE  # 1 eV = e * 1 V, in joules
