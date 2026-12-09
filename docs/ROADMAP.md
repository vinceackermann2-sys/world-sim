# Roadmap

Phases are gated by tests and audits, not dates. Each phase ends with:
datasets pinned + sourced, invariants validated, physics tests green,
docs/RESEARCH.md updated with what was verified and what remains seed.

## Phase 0 — Foundation (this commit)
- [x] Repo, license, README, architecture/physics/research docs
- [x] Python reference engine: constants (CODATA 2022), law registry v1,
      catalog loader, atom/molecule builders, World placement API,
      Newtonian N-body, 1-D diffusion with stability guard
- [x] Seed catalogs: particles (24 types incl. composites + labelled hypotheticals),
      elements (all 118, CIAAW saw_kind regimes), solar-system bodies
      (Sun, 8 planets, Moon, 2 dwarfs), molecules/materials/cells/organisms/foods seeds
- [x] 32 tests (CIAAW regime counts, charge/mass bookkeeping, orbital mechanics,
      energy drift, diffusion conservation, elephant fall/impact, electron E-field,
      PDG-2024 particle values, fields catalog)
      + cross-scale demo + literal scenes (electron inspect/field, elephant walk/ledge/fall)
- [x] Open 3D world in the browser (index.html + web/main.js, Three.js via CDN):
      grass plateau/ledge/pit, procedural elephant with gait + fall physics mirroring
      scene.py, electron/proton (quarks visible), oak/granite/sweet-potato assets,
      drag-or-click placement, click-inspect with live catalog properties + telemetry,
      Higgs-vev points toggle; served via GitHub Pages
- [x] v0.4 photoreal step: real CC0 assets replace primitives where it matters —
      Innerscene African elephant GLB (8.1 MB, segmented into articulated legs,
      planted-foot zero-slip gait, support-loss ballistic fall with pitch, verified
      impact 6.28 m/s / 257 kN), Poly Haven boulder GLB + grass-ground PBR terrain,
      ASSETS.md credit/license ledger, window.__worldsim agent hook. Still procedural:
      oak, sweet potato, grass blades — optimized CC0 tree (<10 MB) is next sourcing task
      (Poly Haven tree bundles reference ~60 MB geometry bins)
- [x] v0.5 asset expansion: real CC0 oak tree (Innerscene 5.9 MB), horse, giraffe, lion
      GLBs with catalog entries (mass/lifespan/height ranges), lazy-load spawn system
      with queueing + procedural oak fallback, dropped-rock gravity/bounce physics
      (restitution 0.25 declared; verified 4.71 m/s first impact from 1.2 m drop).
      Still procedural: sweet potato, grass blades, electron/proton symbolism.
- [x] v0.6: ornamental grass-clump GLB (CC0) instanced ×1400 replaces cone blades
      (procedural fallback while loading); NASA Exoplanet Archive ingestion —
      6,476 confirmed planets (pscomppars) into data/exoplanets.json with nulls
      preserved and detection-bias caveats (tools/ingest_exoplanets.py)
- [x] Biology research audit: COL >2.2M species, USDA FDC semantics, Chave allometry law + test

## Phase 1 — Audit & quantity envelope
- [x] Particles audited vs PDG 2024 summary tables (masses, lifetimes, limits);
      fields catalog added (fields as primitives, Z/W³/B mixing, Higgs vev)
- Quantity envelope schema (value+unit+uncertainty+kind+method+conditions+source)
  adopted dataset-by-dataset; JSON Schema validation in CI
- Elements regenerated from CIAAW/IUPAC canonical tables (replacing seed compilation);
  isotope table v1 from AME2020/NUBASE2020 for stable+primordial nuclides (286)
- [x] v0.7 isotope ingestion complete: AME2020 masses (3,558) joined to NUBASE2020
      (5,823 entries incl. isomers/levels/resonances: half-lives incl. Ty–Yy scales,
      decay modes with branching %, isotopic abundances, spin/parity, discovery year);
      NUBASE 'stbl' count 253 documented vs literature 251 (124Xe/126Xe)

## Phase 2 — Chemistry & materials at scale
- Molecules: PubChem CID ingestion (RefChem subset first), InChIKey identity,
  [x] v1.0 snapshot: 2,018 compounds via PUG-REST (CID 1..2000 + curated validated),
      scaled v1.3 to CID 1..20000 (19,987 unique-InChIKey compounds),
      v1.9 to CID 1..100000 (99,915 compounds, split xz parts + loader merge),
      v2.3 to CID 1..250000 (249,758 compounds, parallel PUG fetch),
      v2.5 to CID 1..500000 (499,413 compounds, 50 parts),
      v2.9 tranche toward CID 2000000 stopped at PUG 503s (~1832435):
      1,817,835 compounds delivered (parts salvaged), remainder deferred,
      v3.1 deferred range refetched complete: 1,995,130 compounds (parts 183-200),
      v3.2 tranche toward CID 3000000 stopped at PUG 503s (~2788530):
      2,775,130 compounds delivered (parts 201-278 salvaged), remainder deferred,
      v3.5 deferred range refetched complete: 2,992,444 compounds (parts 279-300),
      v2.7 to CID 1..1000000 attempted: 908,932 delivered (PUG 503 throttling
      lost most chunks from ~904200 onward; refetch deferred, gap documented),
      v2.8 refetch complete: +88,903 -> 997,835 compounds (parts 92-100)
      computed descriptors kind-tagged, measured mp/bp joined for seeds; RefChem
      collection has no FTP/PUG bulk source endpoint (tested 2026-12-09)
  computed vs measured per-field kind; NIST WebBook thermochemistry for small species
- Materials: Materials Project/OQMD crystal phases (pinned versions, functional tags,
  license firewall: MP core CC-BY / GNoME CC-BY-NC segregated; AFLOW excluded unless cleared)
  + measured MaterialSample records with conditions
- [x] v0.9 crystal-phase snapshot: MP OPTIMADE 1,406 phases (nsites<=32, per-element
      sampling + elemental allotropes), lattice/sites, derived densities, formation
      energies under GGA+U/r2SCAN, per-entry CC-BY-4.0 tags (tools/ingest_materials_phases.py)
- [x] v1.8 MP scaled via page_offset pagination to 1,500/element: 31,164 phases (64 MB)
- [x] v2.0 MP scaled to 3,000/element, nsites<=64: 58,919 phases in split xz parts
- [x] v2.1 MP scaled to 5,000/element, nsites<=128: 90,007 phases in 10 split xz parts
      (per-page failure tolerance added; full 154k needs elements beyond the 33 sampled
      and per-element caps above 5,000)
- [x] v2.2 MP extended to all 118 elements, nsites<=512: 132,612 phases (86% of the
      154,387-structure endpoint; remainder is nsites>512 cells + beyond-cap orderings)
- [x] v2.4 MP near-complete: 20,000/element, nsites<=1024 -> 154,384 phases
      (only 3 structures short of the endpoint's reported 154,387)
- [x] v2.5 MP completed to all 154,387 endpoint structures (full ID-list audit found
      the 3 beyond-cap Li-O structures; targeted supplement in pinned tool) and
      PubChem scaled to CID 1..500000 (499,413 compounds, 50 parts)
- Interaction potentials registry (LJ, Buckingham, Morse, EAM) with validity domains
- Reaction edges with ΔG/barrier/conditions (reactivity as graph, not scalar)

## Phase 3 — Life at scale ("every animal, tree, food" — honestly)
- [x] v1.2 GBIF skeleton sample: 2,691 accepted species via seeded per-kingdom
      tree-walk over /species/{key}/children (GBIF search deep offsets capped and
      kingdomKey filtering ignored -- both verified; descendant-weighted branches)
- [x] v1.4 GBIF full backbone: streamed simple.txt.gz (488 MB, 7,746,724 rows) ->
      4,152,023 ACCEPTED taxa (2,614,593 SPECIES) as per-kingdom TSV.xz
      (tools/ingest_species_full.py; single-file xz was 103 MB > GitHub limit)
- Species: Catalogue of Life (>2.2M accepted extant species, CC BY 4.0; COL XR monthly)
  / GBIF Backbone (legacy frozen 2023 — pin versions, never hardcode taxon keys)
  ingestion into a long-form TraitObservation store; ~8.7M estimated eukaryotes
  (Mora et al.) — most undescribed, so coverage is versioned, never "complete".
  Names ≠ species (COL 5.47M name usages incl. synonyms); OTUs ≠ Linnaean species.
- IUCN status (~180k assessed): licence-gated — commercial Red List use needs
  prior IUCN consent; store category+assessment ID only under legal review.
- Traits: TRY plant traits, animal trait databases, IUCN status — sparse fields stay sparse
- [x] v1.5 EltonTraits ingested: 15,398 bird/mammal species, 122,643 TraitObservations
      (diet/foraging/activity/body-mass, certainty codes raw), 88.8% GBIF-joined via
      species-full; MP crystal snapshot scaled 60->250/element (5,343 phases)
- [x] v2.6 TRY categorical traits: 66,027 plant species (growth form, woodiness),
      97.7% GBIF-joined via GBIF-corrected public release (CC BY 3.0)
- [x] v2.10 AmnioteDB traits: 21,322 species (incl. 6,567 reptiles -- first reptile
      trait coverage), 113,105 median observations, 93.0% GBIF-joined
- [x] v3.3 AnAge traits: 4,645 species (806 fish, 181 amphibians, invertebrates --
      first trait coverage for those groups), 22,966 observations, 96.0% GBIF-joined
- [x] v3.4 real-GLB batch 2: trout, shark, frog, owl, penguin, dolphin, butterfly,
      bee, octopus, eagle (CC0 via automated search; valve wrong-pick rejected
      by BAD_TITLE_WORDS guard + test)
- [x] v1.6 PanTHERIA ingested: 5,416 mammal species, 104,306 observations (life-history
      traits w/ published column names; -999 excluded), 93.8% GBIF-joined
- [x] v1.7 BAAD woody-plant traits: 656 species aggregated (median/min/max/n per variable,
      units from BAAD dictionary), 82.3% GBIF-joined; MP phases scaled 250->500/element
      (10,498 phases). TRY bulk remains registration-gated (documented, not scraped)
- Foods: USDA FDC Foundation (424 analytical records, Apr/Oct snapshots) + SR Legacy
  (7,793, frozen 2018) raw base ingredients only. Branded label data + FNDDS survey
  dishes are NOT base foods. Store derivation codes (assumed-zero Z ≠ measured zero).
  Dish (derived) = weighted ingredients x cooking yield x retention factors.
- [x] v0.8 Foundation Foods ingested (2026-10-29 bulk CSV): 424 foods, 22,292 nutrient
      records with derivation_id/code (A + NC API-verified; id 4 preserved unmapped),
      data_points + min/max/median; energy from Atwater 957/958 where 208 absent
- [x] v1.1 SR Legacy foods ingested (2018-04 frozen bulk): 7,793 foods slim core-nutrient
      snapshot (full 644,125 records in pinned source; derivation table from source file
      also mapped Foundation id 4 = AS Summed, verified in both regimes)
- Cells: human cell-type counts are resolution-dependent (~200 textbook; 411
  Vickaryous & Hall; >2,500 Cell Ontology classes) — model (archetype x species-context
  x organelles x metabolic modes), never a closed enumerated list. Anucleate types
  (red blood cells, sieve tubes) are first-class exceptions.
- Traits/formulas: TRY (305k plant taxa, sparse per trait), EltonTraits/PanTHERIA
  (vertebrates), AnAge (4,671 spp.) via TraitObservation (value+certainty/imputation flags);
  Chave et al. 2014 tree allometry implemented (units: DBH cm, H m, rho g/cm^3);
  respiration ATP yield 30-32/glucose (36-38 is superseded textbook); Kleiber as prior.
- Composition breaks down at physiology/behaviour/ecology: those layers are
  phenomenological/agent-based with validation at their own scale (see RESEARCH.md).

## Phase 4 — Earth & beyond
- Full solar system: all IAU dwarf planets, major moons (date-stamped counts), asteroids v1
  via JPL SBDB; atmospheres with definitions (surface vs 1-bar reference)
- Exoplanets from NASA Exoplanet Archive (`ps` default_flag) with err± and qualifiers
  (mass vs M·sin i vs model mass); occurrence-rate priors for generation
- Stars: spectral/luminosity classification + lifecycle state machine keyed on initial mass
- Galaxies: statistical populations (halo mass function), Milky Way + Local Group seeds;
  ΛCDM parameters exposed (H₀, w0/wa), dark-sector unknowns parametrised

## Phase 5 — Performance (benchmark-gated)
- Profile Python engine; port measured hot paths (N-body, diffusion/reaction grids)
  to Rust behind the same data contract; differential tests vs Python reference
- No speculative native code: a kernel lands only with a benchmark + test corpus

## Phase 6 — "Drag anything" web experience
- TypeScript thin client: catalog browser, drag-onto-canvas placement, scenario editor
- Renders units + uncertainty + regime flags (VALID/WARNING/INVALID) from the engine;
  no physics duplicated in the browser
- Agent API is the same surface: anything the UI can place, an agent can place via CLI/API

## Standing rules (all phases)
1. No datum without unit + source (+ uncertainty/kind/conditions as audited).
2. No law outside its registered domain without a declared fallback.
3. Unknowns stay unknown (bounded/parameterised/labelled), never invented.
4. Datasets are pinned snapshots; rolling catalogs carry `as_of`.
5. Tests before claims: physics correctness is demonstrated, not asserted.
