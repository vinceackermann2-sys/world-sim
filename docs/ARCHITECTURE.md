# Architecture

## What "1:1 real world simulation" can and cannot mean

A literal 1:1 simulation is impossible, and pretending otherwise would make
world-sim wrong in exactly the way a bad simulator is wrong. Three hard facts:

1. **Scale span.** From the Planck length (1.6e-35 m) to the observable
   universe (8.8e26 m) is 62 orders of magnitude. No single integrator,
   classical or quantum, spans that. Quantum-gravity at the bottom is not
   even a tested theory yet.
2. **Count.** The observable universe holds ~1e80 atoms. Even at one atom per
   type-level record, simulation must be of *types and representative
   instances* (every element type, every particle type), never every instance.
3. **Emergence/chaos.** Biology, weather and ecosystems are not computable
   bottom-up from QM in any practical sense (chaotic sensitivity, and
   macroscopic laws are statistical). Inner-solar-system ephemerides lose
   determinism beyond ~10^7 years regardless of computer size.

So world-sim's operational definition of "real" is:

> **Every quantity is true to its best current measurement/theory, with
> provenance (value, unit, uncertainty, source, validity domain), and every
> computed interaction uses a law inside its stated domain of validity —
> or says so when it steps outside.**

Approximations are declared in the law registry (`docs/PHYSICS.md`), never
hidden in code. Unknowns (dark matter's identity, neutrino masses, the
graviton) are represented as unknowns — bounded, parameterised, or labelled
hypothetical — never filled with invented numbers.

## First-principles hierarchy (bottom-up)

| Level | Contents | Composition rule | Governing physics |
|---|---|---|---|
| 0 | Fields, constants, forces | — (primitives) | QFT, GR, thermodynamics |
| 1 | Elementary particles + antiparticles (by rule) | quantum fields' excitations | Standard Model |
| 2 | Composite particles, nuclei, atoms/ions/isotopes | quarks→hadrons; nucleons→nuclei; nucleus+electrons→atom | QCD (qualitative), nuclear, QM |
| 3 | Molecules & compounds (by species, keyed on InChIKey) | atoms bonded | QM chemistry, thermodynamics |
| 4 | Materials & substances (phase + sample) | molecules/atoms in a phase, with microstructure | condensed matter, statistical mechanics |
| 5 | Cells (by type & organelle set) | organelles + molecules | biochemistry, membrane physics |
| 6 | Organisms, populations, ecosystems | cells→tissues→organs; many organisms | physiology (empirical), ecology (statistical) |
| 7 | Planets & moons | materials in bulk, self-gravitating | gravity, fluid/thermo, geology |
| 8 | Stars & systems, galaxies, universe | N-body + statistical populations | GR cosmology (ΛCDM), stellar physics |

Rules that hold at every level:

- **Derived, not stored, where derivation is exact.** Density is computed
  from mass+radius; molar mass from composition; atomic mass from
  constituents minus binding energy. Stored inputs are measured quantities.
- **Ranges are values.** Dogma is one pretended-exact number. Lifespans,
  material conductivities, exoplanet masses are distributions or
  value±uncertainty with conditions (T, purity, grain size...).
- **Kind is metadata.** `measured | evaluated | computed | predicted |
  conventional | definitional` is stored per quantity. DFT band gaps are
  not measurements; predicted superheavy properties are not data.
- **Type vs instance.** Catalogs hold types with true properties. A World
  (simulation instance) composes instances from types — e.g. `build_atom`
  sums nucleons/electrons, `World.add` places any catalog type.
- **Coarse-graining is explicit.** When level N+1 replaces level N physics
  (statistical mechanics over QM for bulk gas; N-body over Kepler elements),
  the effective law and its domain are recorded, and the handoff can be
  audited.

## The canonical quantity envelope (target schema)

Data files in `data/` currently use plain numeric fields plus per-dataset
`meta.units` and `meta.source`. The audited target schema wraps **every**
numeric property as:

```json
{
  "value": 0.0, "unit": "kg",
  "uncertainty": {"type": "std|expanded|interval", "value": 0.0},
  "kind": "measured|evaluated|computed|predicted|conventional|definitional",
  "method": "NIST ASD spectroscopy | DFT-PBE-PAW | CIAAW evaluation | ...",
  "conditions": {"T_K": 298.15, "P_Pa": 101325, "phase": "...", "medium": null},
  "validity_domain": "...",
  "source": {"org": "...", "dataset": "...", "version": "...", "url": "...", "accessed": "2026-12-09", "license": "..."}
}
```

Datasets migrate to this envelope one at a time, during audit, never by
bulk-converting unchecked numbers.

## Language decision (first principles, tiered)

No single language is best at all of world-sim's jobs, so the design is
tiered with language-neutral data in the middle:

1. **Data: JSON + CSV, SI units, schema-versioned.** The catalogs are the
   asset; they must outlive any engine implementation. Agents and humans
   both edit them safely.
2. **Reference engine v0: Python 3 (standard library only).** Reasons:
   fastest path to *correct, tested* physics and data plumbing; the natural
   language for AI agents to generate and run experiments with; zero build
   friction. Its speed limits (no per-atom QM, no billion-body N-body) are
   acceptable at type level and are exactly the documented coarse-grainings.
3. **Native kernel (later, gated by benchmarks): Rust.** If/when profiles show
   the hot loop (N-body, diffusion grids, reaction networks) dominating,
   port `physics`/`world` kernels to Rust behind the same JSON schemas —
   memory-safe, no GC pauses, good SIMD story, and a stable FFI/CLI boundary
   so Python remains the agent-facing layer. C/C++ were considered and
   rejected for v1+: hand-managed memory buys nothing until a benchmark
   proves the need, and the maintenance cost with an AI+human team is real.
   Assembly/C are definitively out for the reference implementation.
4. **Web UI (later): TypeScript** for the drag-and-drop canvas — but it
   *calls* the same data/HTTP API; no physics lives only in the browser.

Global rule: **data formats and physics formulas are the contract; engines
are replaceable.** A Rust kernel that disagrees with the Python reference on
the test corpus is wrong by definition.

## Determinism, units, provenance

- SI units internally; original units preserved in provenance (exoplanet
  masses are often published in Earth masses with asymmetric errors).
- Seeded RNG for any statistical sampling; a world step is reproducible
  from (seed, catalog versions, dt).
- Every dataset is a pinned snapshot: source, version, retrieval date.
  Rolling catalogs (exoplanets, species, satellites) store `as_of` counts.
- GM is stored preferentially to mass for celestial bodies (spacecraft
  measure GM far more precisely than G allows mass).

## "Drag anything in" (agent/human API)

```python
from worldsim import World
world = World()
world.add("foods", "sweet_potato_raw", position_m=(1, 0, 0))   # any catalog type
world.add_body("earth", (AU, 0, 0), (0, 29785, 0))
world.step_gravity(3600.0)
```

Unknown ids raise immediately — the API never invents entities. Adding a
new type means adding a catalog entry with sources; agents do this by
writing data files, which are reviewable diffs.

## Repository layout

```
data/        catalogs (JSON): particles, elements, bodies, molecules,
             materials, cells, organisms, foods
worldsim/    reference engine (Python stdlib only)
examples/    runnable demos
tests/       unittest suite (physics correctness is tested, not eyeballed)
tools/       ingestion scripts (pinned, reproducible data pipelines)
docs/        ARCHITECTURE (this file), PHYSICS (law registry),
             RESEARCH (sources & verified facts), ROADMAP
```
