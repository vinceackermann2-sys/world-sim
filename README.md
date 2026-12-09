# world-sim

A hierarchical catalog and simulation workbench for people and AI agents.
The project builds from fields and particles through atoms, molecules,
materials, cells, organisms, and astronomical systems.

"Every" means every known **type**, not every individual instance:
all 118 elements, all fundamental particles and antiparticles, the solar
system, base foods (sweet potato the ingredient, not a dish made from it),
and — via the ingestion pipelines in the roadmap — the >2.2M described
species (Catalogue of Life) and 125M+ known compounds (PubChem).

## The honest contract

A literal 1:1 simulation of reality is impossible (62 orders of magnitude from
Planck length to observable universe, ~1e80 atoms, chaotic horizons,
unresolved quantum gravity). World Sim uses the following design principles:

- every value carries **unit, source, and** (as datasets are audited)
  **uncertainty, kind and conditions**;
- every interaction uses a **registered law inside its stated validity
  domain**, or declares its approximation;
- unknowns stay unknowns — neutrino masses are limits, the graviton is
  labelled hypothetical, dark matter/energy are parameters, not inventions.

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) before believing anything,
and [docs/PHYSICS.md](docs/PHYSICS.md) before trusting a formula.
[docs/RESEARCH.md](docs/RESEARCH.md) records what was verified against
primary sources (PDG, IUPAC/CIAAW, CODATA, NASA/JPL, Planck) and what is
still an unaudited seed.

## Hierarchy

```
L0 fields/constants/forces
 └ L1 elementary particles and antiparticles
    └ L2 nuclei → atoms/isotopes/ions            (118 element types)
       └ L3 molecules/compounds                   (PubChem-scale, Phase 2)
          └ L4 materials (phase + sample)         (Phase 2)
             └ L5 cells (types, organelle sets)
                └ L6 organisms → populations      (GBIF-scale, Phase 3)
                   └ L7 planets & moons           (solar system seeded)
                      └ L8 stars, galaxies, universe (statistical, Phase 4)
```

## Open 3D world (browser)

**https://vinceackermann2-sys.github.io/world-sim/** — a visible 3D world
(Three.js, served from this repo): grass plateau with a ledge and pit using
CC0 Poly Haven grass-ground PBR textures, a **real CC0 African elephant
model** (Innerscene GLB, textured, real-world scale — segmented at runtime
into body + 4 articulated legs), CC0 boulder, procedural oak/sweet-potato,
an electron (glowing symbolic scale) and a proton with its uud quarks.
**Drag palette items onto the ground** (or click one, then click the ground)
to add anything; **click any asset** to inspect its real catalog properties.
The elephant walks with planted-foot gait physics (zero-slip stance feet,
lateral-sequence footfalls, body height/pitch derived from supporting legs),
goes over the ledge into ballistic fall with pitch dynamics, and lands with
live impact telemetry (6.28 m/s impact, 257 kN mean stopping force = 5.46× weight
for the 2 m drop). Agents can drive the browser world via `window.__worldsim`
(spawn/select/stepElephant). Asset credits in ASSETS.md; subatomic sizes and
the electron's slowed field motion are declared exaggerations in the inspector.

### Indexed catalog and Orbital Lab

Run the Python service to search the checked-in catalogs, including the
accepted GBIF backbone snapshot, PubChem compounds, and computed crystal
phases. The first run builds a derived SQLite FTS5 index on disk before
starting the server. Subsequent starts reuse it. Rebuild after changing the
source snapshots. The standard Python installation must include SQLite FTS5.

```bash
python -m worldsim.server --build-index  # First run or after refreshing the data
python -m worldsim.server               # Subsequent runs with the existing index
```

Open [World Sim on localhost](http://127.0.0.1:3000). Select a catalog,
search by name, formula, or source ID, then drag a result into the world
or select the result and click the terrain. Use the inspector to adjust its
visual scale and tint. The inspector reports which representations are
schematic. These placements keep their catalog properties and are display-only.
The terrain demo has separate dynamics. GitHub Pages supports the static
demo and small catalog files. The large indexed catalogs and Orbital Lab
require the service.

For a smaller index, repeat the `--catalog` option for the catalogs you want
to index, such as `--build-index --catalog compounds`. Smaller catalog files
can still be browsed directly.

Use **Orbital Lab** to load the Sun–Earth example, edit initial positions,
velocities and timestep, then run or scrub the resulting trajectory. It calls
the same Newtonian solver as the Python API. The example uses circular initial
conditions and the lab reports maximum energy variation during the run.
Reducing the timestep is a separate convergence check.

### Agent interface

`GET /api/catalogs` returns the indexed snapshots and record counts.
`GET /api/search?catalog=elements&q=neon&limit=20` returns compact references.
`GET /api/entry?catalog=elements&id=ne` returns a record and catalog metadata.
Name searches return a bounded shortlist. Use a catalog and ID for an exact lookup.
For simulation, GET `/api/orbit-example` and POST the returned JSON, optionally
edited, to `/api/simulate`. The output contains sampled states, diagnostics,
and the model's scope. `GET /api/models` describes the available model.

For scene placement, pass a versioned recipe to the browser's **Scene recipe**
control or call `await window.__worldsim.applyRecipe(recipe)`. Catalog IDs are
resolved before scene insertion. Positions are local Cartesian meters. The
recipe export captures catalog placements and their visual settings.

```json
{
  "version": 1,
  "entities": [
    {
      "catalog": "elements",
      "id": "ne",
      "position_m": [4, 3, 0],
      "appearance": {"scale": 1.5, "color": "#76c6ff"}
    }
  ]
}
```

See the [repository audit and build plan](docs/BUILD-PLAN.md) for what the
snapshots cover, what remains, and how to check future solvers against
measurements.

## Quickstart (Python 3.10+, standard library only)

```bash
git clone https://github.com/vinceackermann2-sys/world-sim.git
cd world-sim
python -m unittest discover -s tests -v
python -m worldsim counts                  # catalog sizes + sources
python -m worldsim describe particles electron   # drag one in, see exactly what it is
python -m worldsim scene elephant          # elephant on grass: walks, ledge, falls, lands
python -m worldsim scene electron          # one electron in a 1000 V/m field
python examples/demo.py                    # particles → C-12 → H2O → plant cell → sweet potato → Sun-Earth orbit
python examples/elephant_electron.py       # the literal scenes, narrated
```

As a library — the "drag anything into the world" API:

```python
from worldsim import World, build_isotope_atom, load_catalog

carbon12 = build_isotope_atom(load_catalog("isotopes"), "12c")
print(carbon12.charge_e, carbon12.mass_u)          # 0  12.0
world = World()
world.add("foods", "fdc_2346404", position_m=(1, 0, 0))
world.add_body("sun", (0, 0, 0), (0, 0, 0))
world.add_body("earth", (1.496e11, 0, 0), (0, 29785, 0))   # circular speed at 1 AU
world.step_gravity(3600.0)
```

Unknown catalog ids raise immediately — nothing is silently invented.

## Status today (v0.1 foundation)

| Catalog | Coverage | Source status |
|---|---|---|
| fields | 10 field entries: EM, Z, W, gluon (×8 components), Higgs (vev 246.22 GeV), fermion fields, metric gravity, vacuum energy | PDG 2024 audited |
| particles | 42 records including Standard Model elementary particles, antiparticle counterparts, and selected composites | PDG source and linked CPT-derived fields, hypothetical graviton labeled |
| elements | **118/118**, with CIAAW 2024 `saw_kind` (70 single / 14 interval / 34 none) | seed compilation; canonical CIAAW ingestion Phase 1 |
| isotopes | **5,823 nuclides** (3,558 ground states + isomers/levels/resonances): atomic masses, mass excess, binding/A, half-lives, decay modes, abundances | AME2020+NUBASE2020 (IAEA AMDC) pinned ingestion |
| bodies | Sun, 8 planets, 5 dwarf planets, and 7 major moons | JPL/NSSDC data and cited physical measurements |
| exoplanets | **6,476 confirmed planets** (period, semi-major axis, radius, mass, equilibrium temp, eccentricity, distance, discovery) | NASA Exoplanet Archive pscomppars ingestion 2026-12-09 (`tools/ingest_exoplanets.py`); nulls preserved, detection bias documented |
| molecules | 10 seed species | computed molar masses; PubChem Phase 2 |
| compounds | **997,835 compounds** (unique InChIKeys, split gz parts) w/ SMILES, computed descriptors (XLogP/TPSA/HBD/HBA…), measured mp/bp for seeds | PubChem PUG-REST snapshot 2026-12-09 (`tools/ingest_compounds.py`); CID 1..1,000,000 (PUG 503 gap refetched complete) |
| materials | 35 seed materials (typical values + ranges) | handbook seed; measured samples Phase 2+ |
| materials-phases | **154,387 DFT crystal phases** (formula, lattice, sites, derived density, formation energies per functional; split xz parts) | Materials Project OPTIMADE snapshot 2026-12-09 (`tools/ingest_materials_phases.py`, all 118 elements), CC BY 4.0 tagged — full endpoint coverage (ID-list audit verified) |
| traits | **15,393 named bird/mammal records, 122,643 trait observations** (diet %, foraging strata, activity, body mass w/ certainty codes), 88.8% GBIF-key joined | EltonTraits 1.0 (Wilman et al. 2014) (`tools/ingest_traits_elton.py`) |
| traits-pantheria | **5,416 mammal species, 104,306 observations** (life history, masses, gestation, longevity, ranges, climate; −999 missing excluded), 93.8% GBIF-key joined | PanTHERIA 1.0 WR05 (Jones et al. 2009) (`tools/ingest_traits_pantheria.py`) |
| traits-baad | **656 woody species, 10,386 aggregated observations** (height/diameter/mass components; median/min/max/n over measured trees), 82.3% GBIF-key joined | BAAD (Falster et al. 2015, CC0) (`tools/ingest_traits_baad.py`); TRY is registration-gated, BAAD is its open woody-plant counterpart subset |
| traits-try | **66,027 plant species** (growth form, woodiness), 97.7% GBIF-key joined | TRY Categorical Traits GBIF-corrected release (CC BY 3.0) (`tools/ingest_traits_try.py`) |
| cells | 28 curated type and archetype records | organelle inventories checked against cell-biology references |
| cell-types | 3,895 active ontology classes with definitions, synonyms, and asserted parent links where available | Cell Ontology base 2026-11-13 and Planteome Plant Ontology 2026-01-09 |
| organisms | 31 curated examples, including trees, mammals, birds, and microbes | seed properties; traits in separate catalogs |
| species-skeleton | **2,691 accepted species** across 7 kingdoms (names/classification/GBIF keys) | GBIF Backbone tree-walk sample 2026-12-09 (`tools/ingest_species_skeleton.py`) |
| species-full | **4,152,023 accepted taxa** (2,614,593 at SPECIES rank) per-kingdom TSV.xz, full classification resolved | GBIF Backbone simple.txt.gz streamed full pass 2026-12-09 (`tools/ingest_species_full.py`); meta in `data/species-full.meta.json` |
| foods | **424 Foundation Foods** (22,292 nutrient records per 100 g w/ derivation codes, data_points, min/max/median) | USDA FDC bulk CSV 2026-10-29 pinned ingestion (`tools/ingest_foods.py`) |
| foods-sr-legacy | **7,793 SR Legacy foods** (slim core-nutrient snapshot w/ derivation codes; full 644k records in pinned source) | USDA FDC SR Legacy 2018-04 frozen bulk (`tools/ingest_foods_sr_legacy.py`) |

Engine: CODATA-2022 constants, law registry with validity domains,
Newtonian N-body gravity, Fick diffusion with stability guard, and 2-D
scenes (`worldsim/scene.py`): elephant walking/falling on grass terrain
with hoof pressure + impact forces, electron in an electric field.
Language plan (see ARCHITECTURE): language-neutral JSON data → Python
reference engine (now) → benchmark-gated Rust kernels → TypeScript UI.

## Contributing data

1. Every number needs a unit and a source; uncertainty/kind/conditions where known.
2. Derived quantities (density from mass+radius, molar mass from composition)
   are computed, not stored — don't add them to JSON by hand.
3. If a value is a limit, prediction, or hypothetical, label it. Unknown is a valid value.
4. Run the tests; physics changes need a failing-then-passing test.

## License

MIT (code and seed data; ingested datasets retain their source licenses —
see docs/RESEARCH.md, roadmap Phase 2 for license segregation).
