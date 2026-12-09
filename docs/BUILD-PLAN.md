# World Sim audit and build plan

World Sim places known **types** into reproducible scenes. An element denotes a
proton number. A nuclide also identifies a neutron count and nuclear state. A
placed object is an instance with its own position, state, and representation.
A catalog record, a rendered instance, and a running physical model provide
three different kinds of evidence. A valid scene can combine these when it
records which objects a solver advances and which it displays for reference.

## What the repository already contains

Baseline `cfe96a2` has an uneven but useful foundation. The counts below are
from the checked-in snapshots and their metadata. They describe coverage of
those releases, with separate questions about properties, assets, and dynamics.
The baseline README lists seven materials and five cell archetypes. The data
files contain 35 and 28 records respectively.

| Scale | Checked-in coverage | Audit result and next step |
| --- | --- | --- |
| Fields and particles | 10 field records and 25 particle records | Treat field definitions and antiparticle relationships as indexed data. The electron and Higgs views are illustrative. Record a field's frame, domain, and parameters before letting a solver consume it. |
| Elements and nuclides | 118 elements and 5,823 AME2020/NUBASE2020 records, including excited states | Use catalog nuclide identity for the nucleus. Rounding a standard atomic weight picks an arbitrary mass number, particularly for elements with several naturally occurring isotopes. Keep standard weight intervals and individual nuclide masses accessible. |
| Molecules and materials | 908,932 PubChem compounds, 154,387 computed Materials Project phases, and 35 curated material records | PubChem's CID-range ingestion has a documented gap and spans only part of PubChem. The crystal snapshot is tied to one Materials Project endpoint. Keep a material's sample, composition, phase, and test conditions available jointly. Alloys, glasses, polymers, composites, and mixtures need additional coverage. |
| Cells and organisms | 28 cell entries, 31 curated organisms, a GBIF backbone snapshot with 4,152,023 accepted taxa including 2,614,593 species, and several partial trait datasets | Bring the full backbone into indexed search and keep joins explicit. A name and place in the taxonomy do not establish cell composition, body mass, or behavior. Cell Ontology can supply cell type identifiers, with properties added through independent observations. |
| Base foods | 424 Foundation Foods and 7,793 SR Legacy records | The source datasets include multiple preparations and some prepared foods. Publish a base-ingredient view with source IDs and preparation retained. Compare nutritional values on the same per-mass and preparation basis. |
| Solar system and beyond | Sun, eight planets, Moon, Pluto, Ceres, and a 6,476-record exoplanet snapshot | Compare trajectories to a named JPL Horizons reference frame, center, epoch, and time scale. Exoplanet composite values can come from different papers. Stellar populations, galaxies, and cosmological data remain separate model and catalog work. |

`World.add` currently records a placement separately from `World.bodies`, the
list used by the gravity solver. The browser has its own terrain, collision,
and demo dynamics. At the baseline, generic browser placement derives mass
from the display mesh and applies Earth gravity even to symbolic isotopes and
planets. The browser's large-catalog search downloads and parses all shards,
while the Python loader eagerly materializes most catalogs and omits the full
species index. These are integration and modeling problems. A faster kernel
alone would leave them in place.

## Build from the bottom up

1. **Identity and provenance.** Key a record by provider, dataset release and
   source ID, with typed, sourced links such as `isotope_of`, `part_of`,
   `has_constituent`, `observed_in`, and `orbits`. Keep source IDs for PubChem,
   Materials Project, GBIF, Cell Ontology, USDA, and JPL. Keep crosswalks as
   relationships so a name match never replaces identity. Model navigational
   hierarchy as a view of those links. A substance may belong in multiple
   categories. Preserve original units, conditions, uncertainty, source,
   method, licensing, and distinctions between measured and computed values.
   Store reproducible import versions, content hashes, gaps, and actual counts.
2. **Look up and place.** Build a disk-backed index from streamed inputs and
   return bounded, paginated results without downloading an entire dataset to
   the browser. Pin the source snapshot per scene. Human drag and AI placement
   should create the same instance from a validated catalog reference. Start
   with declarative recipes that can be inspected and repeated. Validate
   fields, IDs, numeric bounds, and requested solver before changing a world.
   Keep unresolved references visible when loading older scenes.
3. **Render and edit.** Resolve a licensed mesh where it matches the record.
   Otherwise use a clearly labeled procedural diagram or generic marker.
   Record the asset source, scale, and what the representation depicts.
   Render size and color are instance presentation settings. Physical state
   changes use model parameters with units and admissible ranges. Zooming
   across scales uses separate local origins and time steps. A host planet and
   a lab on its surface may share references without sharing a numerical grid.
4. **Advance a scene.** Choose models by applicability and input quality.
   Use analytical cases and observations to validate each kernel. Parameterize
   an orbital solver with positions, velocities, and gravitational parameters.
   Add thermodynamics and transport for bulk materials, validated chemical
   models for specific regimes, and empirical models for cell and ecological
   behavior. For cross-model coupling, specify the variables exchanged, frame,
   time step, approximation, conservation budget, and failure behavior. Missing
   calibration or an incompatible regime should produce an explicit result.
5. **Support agent experiments.** Version scene recipes and associate results
   with model versions, source snapshots, units, initial conditions, and seeds.
   Let agents inspect the inputs and compare predictions to analytical or
   observational references. These experiment records can support future
   evaluation. External model training requires a separate training pipeline.

The first implementation under this plan covers indexed catalog access,
recipe-based placement, and an orbital solver. It adds 17 antiparticle
records, 3,895 pinned cell ontology classes, and nine solar-system bodies.
The branch also includes the subsequent PubChem refetch from main, raising
the compound snapshot to 997,835 records in the attempted CID range.
The cell taxonomy and the smaller parameterized cell catalog serve different
purposes. Coupling across all levels, complete inventories, and
species-specific assets are ongoing work.

## What would falsify the implementation

- **Catalog correctness** fails when a checked-in snapshot reports a different
  count from the streamed import, source identity changes silently, or a
  missing datum becomes a measured zero. Test malformed shards, ambiguous
  names, source ID lookups and bounded search on the largest tables.
- **Physical fidelity** fails when a numerical integration diverges from a
  known solution outside its error tolerance. For orbit propagation, measure
  convergence against a two-body solution, track energy and angular momentum,
  and compare short-interval state vectors with Horizons in the same frame and
  time scale. Report spacecraft, close encounter or relativistic regimes with
  their own applicability requirements.
- **Interaction integrity** fails when a display-only scale change alters
  mass, a recipe and drag place materially different instances, or moving one
  instance changes another's shared material. Include seeded repeated runs and
  save/load round trips in checks as those surfaces land.

Keep the Python reference layer for validated solvers, ingestion, and agent
recipes. Keep Three.js in the browser for rendering and interaction. Measure
search latency and peak memory on production-sized snapshots before changing
storage or concurrency. A Rust or WebAssembly kernel has a place when profiles
identify a solver bottleneck and a native implementation passes the same
numerical tests. Preserve interoperable data and scene formats so the engine
can change independently of the catalog.

## Primary references checked for this plan

- The SI brochure defines units. CODATA publishes recommended constants and
  their uncertainties. [BIPM SI Brochure](https://www.bipm.org/en/publications/si-brochure) · [NIST CODATA 2022](https://physics.nist.gov/cuu/pdf/wallet_2022.pdf)
- The particle review, atomic weights, and nuclide evaluations answer different
  questions about particle state and mass. [PDG 2024](https://pdg.lbl.gov/2024/) · [CIAAW standard atomic weights](https://www.ciaaw.org/atomic-weights.htm) · [IAEA Atomic Mass Data Center](https://www-nds.iaea.org/amdc/)
- PubChem compound retrieval and OPTIMADE structure exchange expose distinct
  identifiers and data models. [PubChem PUG REST](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest) · [OPTIMADE specification](https://www.optimade.org/specification/latest/)
- Cell Ontology describes cell types. GBIF distributes a dated backbone.
  USDA distinguishes Foundation Foods, SR Legacy, survey foods, and branded
  products by how they are accumulated. [Cell Ontology](https://obofoundry.org/ontology/cl.html) · [GBIF Backbone archive](https://hosted-datasets.gbif.org/datasets/backbone/current/) · [USDA FoodData Central documentation](https://fdc.nal.usda.gov/data-documentation)
- Horizons defines output frames and time scales. The exoplanet archive
  documents parameter selection for composite rows. The Planck archive
  publishes observational cosmology products. [JPL Horizons Manual](https://ssd.jpl.nasa.gov/horizons/manual.html) · [NASA Exoplanet Archive composite table](https://exoplanetarchive.ipac.caltech.edu/docs/pscp_about.html) · [ESA Planck Legacy Archive](https://pla.esac.esa.int/)
