# Research notes & sources

Method: assume every secondary claim is false until checked against a
primary/authoritative source. Values below were verified against the named
source at the stated version; everything else in `data/` is marked as a
seed/rounded pending its audit row here. All five research streams completed
and incorporated (2026-12-09): atoms/molecules/materials, planets/stars/cosmos,
physics laws/architecture, cells/organisms/foods, particles & fields.

## Primary sources (canonical, pinned versions)

| Domain | Source | Version used | URL |
|---|---|---|---|
| Constants | CODATA Recommended Values | 2022 | https://physics.nist.gov/cuu/pdf/wallet_2022.pdf |
| SI definitions | BIPM SI Brochure 9th ed. | 2019 | https://www.bipm.org/en/publications/si-brochure |
| Particles | Particle Data Group, Review of Particle Physics | 2024 listings | https://pdg.lbl.gov/2024/ |
| Elements | IUPAC Periodic Table (118 elements); CIAAW Standard Atomic Weights | table 2022; SAW 2024 | https://iupac.org/what-we-do/periodic-table-of-elements · https://www.ciaaw.org/atomic-weights.htm |
| Nuclide masses | AME2020 / NUBASE2020 (IUPAP AMDC) | 2020 eval. | https://www.anl.gov/phy/atomic-mass-data-resources |
| Chemistry data | NIST Chemistry WebBook (SRD 69); PubChem | live snapshots pinned per ingest | https://webbook.nist.gov/chemistry/ · https://pubchem.ncbi.nlm.nih.gov/ |
| Materials (computed) | Materials Project; OQMD | MP v2026.x; record per-ingest version | https://materialsproject.org/ · https://oqmd.org/download |
| Planets | NASA NSSDC Planetary Fact Sheets; JPL SSD phys_par | sheets retrieved 2026-12 | https://nssdc.gsfc.nasa.gov/planetary/factsheet/ · https://ssd.jpl.nasa.gov/planets/phys_par.html |
| Exoplanets | NASA Exoplanet Archive (`ps`, `default_flag=1`) | 6,476 confirmed as of 2026-12-03 | https://exoplanetarchive.ipac.caltech.edu/ |
| Cosmology | ESA Planck Legacy Archive, Planck 2018 results | ΛCDM params | https://pla.esac.esa.int/ |
| Species (Phase 3) | GBIF Backbone; Catalogue of Life; USDA FoodData Central | per-ingest pinned | https://www.gbif.org/ · https://www.catalogueoflife.org/ · https://fdc.nal.usda.gov/ |

## Verified facts that changed the design (not trivia)

### Elements and atomic weights (CIAAW 2024)
- 118 confirmed elements. Standard atomic weight regimes: **70 single-value,
  14 interval-only** (H Li B C N O Mg Si S Cl Ar Br Tl Pb — natural variation
  exceeds measurement uncertainty; e.g. C [12.0096, 12.0116], Pb [206.14, 207.94]),
  **34 with no standard atomic weight** (Tc…Og list in `tools/ingest_periodic_table.py`)
  where tables print [A], a longest-lived-isotope mass *number*, not a mass.
  The seed `elements.json` encodes `saw_kind` per element; counts are test-asserted.
- Th, Pa, U, Bi are radioactive yet **have** standard atomic weights.
- Electron configurations are measured (NIST ASD), with ~20 exceptions to
  Aufbau (Cr, Cu, Pd...); Z>108 configurations are predictions. Never generate by rule.
- Superheavy bulk properties (Og density/mp/state) are relativistic-QM
  predictions, not measurements — flagged `predicted`, never ingested as data.

### Nuclides
- AME2020/NUBASE2020 cover 3,558 ground-state nuclides (+1,983 isomers).
  Only 251 nuclides are observationally stable (an observational category).
  Isotope schema (Phase 2): mass, mass excess, binding/A, abundance per
  reservoir, half-life (null if stable, never 0), decay modes with branching/Q.

### Molecules & materials scale
- PubChem: ~125M compounds (CIDs) vs ~353M substances (SIDs) — ingest CIDs,
  identity by InChIKey, and store per-field kind (measured vs computed: XLogP3
  covers >90% of CIDs, measured logP ~26k). Materials Project ~271k computed
  crystal phases; PBE band gaps run ~40–50% low vs experiment.
  Material "properties" are sample properties: conditions (T, purity/RRR,
  grain size, direction) are part of the datum. Design split planned:
  `CrystalPhase` (computed, ideal) vs `MaterialSample` (measured + conditions).

### Interatomic potentials
No universal potential. LJ (12-6) repulsion is empirical; Buckingham
collapses at short r; harmonic/Morse bonds cannot react; metals need
many-body embedding (EAM); Coulomb needs εᵣ screening (water ~78) and
Debye/Ewald handling in electrolytes/periodicity. Every interaction in
Phase 2+ stores `potential_id + parameters + validity_domain`.

### Solar system & cosmos
- JPL/NSSDC values in `data/bodies.json` audited: e.g. Venus sidereal
  rotation is **−5,832.6 h (−243 d, retrograde)** — the 2,802 h figure is
  its solar day. GM is the precisely measured quantity; mass is derived via G.
- "Mean temperature" is definition-dependent (black-body vs surface vs
  1-bar); gas giants have no surface pressure. Moon counts are survey
  snapshots (Saturn 274 as of 2026-11) — always date-stamped.
- IAU dwarf planets: exactly 5 (Ceres, Pluto, Haumea, Makemake, Eris).
- Exoplanets: 6,476 confirmed (2026-12-03); transit ~74% / RV ~19% /
  microlensing ~4–5% / imaging ~1.5%. M·sin i ≠ mass; radius-only planets have
  no density. Catalog is detection-biased — occurrence rates are the prior.
- Milky Way: SBbc barred spiral, ~1.5e12 M☉ within ~129,000 ly of centre
  (aperture mandatory with any mass), 100–400 billion stars (inferred).
  Observable universe ~93 Gly comoving diameter; ≥~2 trillion galaxies
  (model-dependent). ΛCDM: baryons 4.9%, dark matter 26.8%, dark energy 68.3%
  (Planck 2018); dark matter/dark energy identities unknown — parametrised.
- Deterministic ephemeris horizon is finite: inner-solar-system Lyapunov
  time ~5 Myr. Beyond that, distributions, not trajectories.

### Constants & validity methodology (CODATA 2022 + law-registry research)
- 2019 SI: c, h, e, k_B, N_A exact by definition; G, α, particle masses measured.
  Constants are correlated (CODATA adjusts jointly) and revised (~4-year cycle):
  store version + covariance group, never bare floats.
- "True to physics" operationally = law used inside its tested domain, or a
  declared fallback, or an explicit INVALID/regime report — never silent
  extrapolation. Dimensionless diagnostics (v/c, Φ/c², Knudsen, kT/ħω, Z=PV/nRT)
  gate validity. Kleiber's law and Arrhenius fits are priors with residual
  variance, not deterministic laws.

### Cells, organisms, foods (biology stream)
- Scale: Catalogue of Life **>2.2M accepted extant species** (2025 annual);
  COL26 has 5.47M name usages (synonyms included — names ≠ species).
  GBIF legacy backbone frozen 2023, migrating to COL XR (monthly). Total
  eukaryotes estimated ~8.7M (Mora et al.); microbial OTU estimates run to
  trillions depending on species definition — store estimate + definition, never one number.
- Human cell-type counts are resolution-dependent: ~200 textbook, 411
  (Vickaryous & Hall), >2,500 Cell Ontology classes. CellType = archetype in
  species context; anucleate cells (red blood cells, plant sieve tubes) first-class.
- Trait data is sparse and biased: TRY covers 305k plant taxa × 2,661 traits
  but most combinations empty; EltonTraits/PanTHERIA are vertebrate-only;
  AnAge 4,671 species; IUCN >180k assessed (~8% of described species) and
  **licence-gated for commercial use**. Hence the long-form TraitObservation store.
- Foods: USDA Foundation (424 analytical) is the gold-standard base set;
  SR Legacy (7,793, frozen 2018) for breadth; Branded (label data) and FNDDS
  (dishes as eaten) are excluded from base ingredients. Sweet potato seed values
  verified exactly vs SR Legacy FDC 168482 (77.28 g water, 86 kcal, 1.57 g protein,
  0.05 g fat, 20.12 g carbs, 3.0 g fibre per 100 g). Derivation code Z (assumed zero)
  must never ingest as measured zero.
- Formulas audited: photosynthesis Calvin cycle 18 ATP + 12 NADPH per glucose
  (C3 photorespiration, C4/CAM costs vary); aerobic respiration **30–32 ATP/glucose**
  modern accounting (36–38 is superseded); Chave et al. 2014 tree AGB Eq. 4
  implemented in `physics.py` with strict units (DBH cm, H m, ρ g/cm³ → kg),
  −20% bias >30 Mg, breaks for palms/bamboo/buttresses.
- Bottom-up composition breaks at physiology (homeostasis/hormones), development
  (same genome → 400+ cell types), holobiont boundary, behaviour/ecology and
  population genetics: those layers are phenomenological/agent-based, validated
  at their own scale — never derived by summing cells.

## Seeds not yet audited (explicit)

- `particles.json` **audited vs PDG 2024** summary tables: W 80.3692 GeV (τ≈3.2e-25 s;
  CDF-II tension noted), top 172.57 GeV direct avg, Higgs 125.20±0.11 GeV,
  Z 91.1880 GeV (Breit-Wigner parameter), neutron τ=878.4 s bottle avg (beam anomaly
  unresolved), quark masses MS-bar at stated scales (u 2.16, d 4.70, s 93.5 MeV @2 GeV;
  c 1.273 GeV, b 4.183 GeV pole-ish), π⁰ added (134.9768 MeV, τ=8.43e-17 s). Neutrino
  masses remain bounds only (Δm² known; Σm<0.12 eV cosmology-dependent; KATRIN mβ<0.45 eV;
  Dirac vs Majorana open). New `data/fields.json`: fields as primitives (Z/photon as
  W³/B mixtures, Higgs vev 246.22 GeV, confined gluon/quark fields, metric gravity,
  ρ_Λ as measured input). Remaining scheme-level precision (per-value uncertainties,
  covariance groups) lands with the quantity-envelope migration (Phase 1).
- `materials.json`: handbook-typical values; full conditions/range audit in Phase 2.
- `elements.json` source dataset is a community compilation (Wikipedia/RSC);
  canonical replacement is CIAAW/IUPAC ingestion (Phase 2) — spot values
  (Fe 55.845, U 238.0289) verified, full-table audit pending.
