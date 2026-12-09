# Physics law registry

Every law used by the engine, with the domain where it is true and where it
breaks. A law applied outside its domain without a declared approximation is
a bug. Implemented laws live in `worldsim/physics.py`; this file is the
specification they must match.

## Constants (CODATA 2022 / SI 2019)

Exact by SI definition: c = 299792458 m/s, h = 6.62607015e-34 J·s,
e = 1.602176634e-19 C, k_B = 1.380649e-23 J/K, N_A = 6.02214076e23 /mol.
Measured: G = 6.67430(15)e-11 m³·kg⁻¹·s⁻² (relative uncertainty ~2.2e-5),
α = 7.2973525643e-3, m_e, m_p, m_n. Space dynamics literature often uses
gravitational parameters GM, which can be estimated directly from trajectories.
[NIST CODATA 2022](https://physics.nist.gov/cuu/Constants/index.html)

## Gravity & orbits

| Law | Formula | Valid | Breaks |
|---|---|---|---|
| Newton gravitation | F = G·m₁m₂/r² | weak field, v≪c, r≫radii | compact objects, precision ephemeris (Mercury perihelion residual 43″/century is GR) |
| Kepler III | T = 2π√(a³/μ) | isolated two-body | perturbations, oblateness J₂, tides, Yarkovsky (small bodies) |
| Vis-viva | v² = μ(2/r − 1/a) | two-body Newtonian | same as above |
| Escape velocity | √(2GM/r) = √2·v_circ | point mass | atmosphere/drag, finite burns are engineering, not physics |
| Schwarzschild radius | r_s = 2GM/c² | GR, static spherical | rotation (Kerr), other masses |

The Newtonian N-body kernel (`World.step_gravity`) uses fixed-step
velocity Verlet. Each step applies a half velocity kick, a full position
drift, then a half kick using the new acceleration. Orbital Lab checks the
drift for overlap between modeled bodies and stops if the lab's speed bound
is exceeded. A useful timestep resolves the shortest orbital period and
closest encounters. The lab example uses an analytic circular initial
condition. The leading post-Newtonian perihelion advance
Δϖ = 6πGM/(a(1−e²)c²) per orbit is an external benchmark for future
relativistic work.

## Electromagnetism & particles

| Law | Formula | Valid | Breaks |
|---|---|---|---|
| Coulomb | F = q₁q₂/(4πε₀εᵣr²) | vacuum/medium with εᵣ; electrolytes need Debye screening (exponential), not 1/εᵣ | atomic scales (QM replaces orbits); lattice sums need Ewald, naive cutoffs drift energy |
| Photon energy | E = hc/λ | exact | — |
| Lorentz factor | γ = 1/√(1−v²/c²) | inertial frames, SR | gravity (GR) |
| Mass-energy | E = mc² | exact (rest energy) | binding energies are the corrections — atom masses must subtract them |

Interatomic potentials (Phase 2, each stored with parameters + domain):
Lennard-Jones (non-bonded neutrals; r⁻¹² repulsion is empirical),
Buckingham/Born–Mayer (ionic crystals + Coulomb; collapses at very small r),
Morse/harmonic (bonded; fixed topology = no reactions), EAM (metals,
many-body embedding). No single potential spans chemistry: reactive systems
need QM/reactive potentials. DFT (Materials Project/OQMD) band gaps are
~40–50% low for PBE — computed values carry `functional` tags, see
docs/RESEARCH.md.

## Thermodynamics, gases, kinetics, diffusion

| Law | Formula | Valid | Breaks |
|---|---|---|---|
| Ideal gas | P = nRT/V | dilute gas | near condensation/high P (van der Waals, real-gas tables) |
| Boltzmann entropy | S = k·ln W | microstate counting of isolated system | requires correct W; macroscopic equilibrium needs statistical mechanics |
| Arrhenius | k = k₀·exp(−Eₐ/RT) | empirical kinetics | k₀ often T-dependent; catalysis changes mechanism |
| Fick diffusion | J = −D·dc/dx | dilute, isotropic | concentrated/constraint-driven transport; explicit integrator stable only dt ≤ dx²/2D (enforced) |
| Equilibrium | ΔG = −RT·ln K | with standard states declared | activity ≠ concentration in non-ideal solutions |

## Chemistry (Phase 2 registry entries)

Stoichiometry (exact bookkeeping), bond energies (covalent 2–10 eV,
H-bond 0.1–0.4 eV, vdW 0.01–0.1 eV scale), Born–Landé lattice energy for
ionic solids (Madelung constant per structure). Electron configurations are
measured spectra, not Aufbau-generated (~20 exceptions: Cr, Cu, Pd...);
ions shed ns before (n−1)d. Reactivity is modelled as reaction edges
(species→species with ΔG, barrier, conditions), never as a scalar field.

## Biology energetics (Phase 3 registry entries)

Photosynthesis: 6CO₂ + 6H₂O + light → C₆H₁₂O₆ + 6O₂.
Aerobic respiration is its reverse; ATP hydrolysis ΔG°′ ≈ −30.5 kJ/mol
under standard biochemical conditions (in-cell values differ).
Kleiber's law (B ∝ M^3/4) is empirical with wide scatter — a prior, not law.

## Fields vs particles (PDG 2024 audit)

Fields are the primitives; particles are their quanta (`data/fields.json`).
Key corrections to naive models: the **Z field and photon field are
mass-eigenstate mixtures** of the fundamental W³/B fields (legitimate below
the electroweak scale, not independent fundamentals); the Higgs *field*
(vev 246.22 GeV, space-filling) is distinct from Higgs *particles* and
generates W/Z/fermion masses; quarks and gluons are **confined** (never free
states — the top quark is the one exception, decaying before hadronising);
the proton's 938 MeV is mostly QCD field/condensate energy, not the ~9 MeV
sum of current-quark masses; couplings run with scale (α_s(M_Z)=0.118,
α(0)=1/137.036) so bare "force strength" rankings are meaningless; neutrino
flavour states are mixtures of mass eigenstates (only Δm² known; Dirac vs
Majorana open); masses like photon/gluon/graviton zero are **limits**, not
measurements. Vacuum energy density ρ_Λ ≈ 5.83e-30 g/cm³ is a measured
input — never derived by summing zero-point energies (the 10¹²⁰ trap).

## Scene dynamics (v0.2, declared approximations)

Implemented in `worldsim/scene.py`. These are *scene* models: real laws
(gravity, qE/m) plus declared effective parameters for the parts no simple
law covers (gait, soil). Parameters live in the catalogs, not in code.

| Quantity | Formula / value | Status |
|---|---|---|
| Elephant weight | m·g, m = instance choice inside catalogued range (4800 kg of 2700–6000) | law + declared instance |
| Hoof pressure | W / (4·π·(d/2)²), d = 0.35 m catalogued foot diameter → ~122 kPa standing | derived |
| Turf sink (static) | pressure / compression stiffness (grassland_turf catalog parameter) → ~0.15 m | effective soil model |
| Walking (Python scene) | kinematic gait at catalogued 1.4 m/s, acceleration ≤ μ·g (μ = 0.5 turf) | declared approximation (no leg torque/inverse dynamics) |
| Walking (browser 3D) | planted-foot gait: stance feet stationary on terrain (θ = asin(sinA·(1−2s)) ⇒ zero foot-slip), lateral-sequence footfalls HL→FL→HR→FR, duty 0.72, swing-leg compression 18%, body height/pitch derived from supporting legs, support lost when terrain drops >0.35 m below nominal foot reach on ALL stance legs → ballistic flight with pitch velocity | rigid-leg gait model (no knee joints, no muscle torque, no soft tissue); swing shortening is a declared knee-lift approximation |
| Fall | ballistic under g = 9.80665 m/s² from the moment terrain drops >0.35 m below feet (leg extension) | law |
| Mean stopping force over distance | W + KE/d_stop, d_stop = leg flex 0.35 m + soil 0.10 m (declared) → 5.46× weight for a 2 m ledge fall | work–energy estimate with declared stopping distance. Peak force requires a force profile. |
| Electron in E-field | a = qE/m with catalogued q = −e, CODATA m_e → −1.76e14 m/s² at 1000 V/m | law (classical expectation-value trajectory; QM wavefunction underneath) |
| de Broglie | λ = h/(γ·m·v) | law |

Not modelled (declared): elephant rotation/torque, soft-tissue injury,
individual leg inverse dynamics, soil plasticity/hysteresis, relativistic
electron motion near c, quantum spreading of electron wavepackets.

## Cosmology (statistical level only)

ΛCDM parameters are *parameters* (Ωm ≈ 0.315, ΩΛ ≈ 0.685, H₀ tension
unresolved: Planck 67.4 vs local ladder ~73 km/s/Mpc). Dark matter is
gravitationally measured and particle-unknown; dark energy is an
accelerating-expansion effect parametrised by w ≈ −1. Galaxies/superclusters
are simulated as statistical populations (halo mass functions), never
particle-by-particle — 2 trillion galaxies do not fit in any computer.
