# Asset credits & licenses

All 3D assets in `assets/` are openly licensed. Catalog *data* provenance is
in docs/RESEARCH.md; this file covers models/textures only.

| Asset | File | Source | License | Notes |
|---|---|---|---|---|
| African elephant (real model, textured, real-world scale 6.98×3.74×3.56 m) | `assets/models/african-elephant.glb` (8.1 MB) | Innerscene 3D Parts Library, original model: https://www.innerscene.com/tools/library/3d-parts/african-elephant-30c02485 | **CC0 1.0** (public domain) | Continuous skin mesh segmented at runtime into body + 4 articulated legs (see web/main.js). Toenail/eye/tusk/tail sub-meshes preserved. |
| Boulder (1k GLTF + PBR textures) | `assets/models/boulder_01/` (~5.7 MB) | Poly Haven: https://polyhaven.com/a/boulder_01 | **CC0** | Geometry bin is Poly Haven's shared high-res bin; textures are the 1k set. |
| Oak street tree, detailed leaves (5.9 MB, nominal 8 m) | `assets/models/oak-tree.glb` | Innerscene: https://www.innerscene.com/tools/library/3d-parts/oak-street-tree-detailed-leaves-a273fef9 | **CC0 1.0** | Procedural landscape oak (9,450 leaf meshes, no alpha cards); normalized to catalogued asset height 8.6 m at load. |
| Standing horse (4.8 MB, withers 1.58 m) | `assets/models/horse.glb` | Innerscene: https://www.innerscene.com/tools/library/3d-parts/standing-horse-01d8563f | **CC0 1.0** | Continuous sculpted equine, static pose (no rig). |
| Giraffe (7.8 MB, 5.1 m) | `assets/models/giraffe.glb` | Innerscene: https://www.innerscene.com/tools/library/3d-parts/giraffe-513f3e8b | **CC0 1.0** | Real-world scale overall 4.92×1.25×5.12 m; normalized to 5.1 m at load. |
| Male lion (7.8 MB, 1.43 m overall) | `assets/models/lion.glb` | Innerscene: https://www.innerscene.com/tools/library/3d-parts/male-lion-ac8abb18 | **CC0 1.0** | Male with mane; real-world scale at load. |
| Grass ground PBR textures (diffuse + normal, 1k) | `assets/textures/grass_ground/` (~2.2 MB) | Poly Haven: https://polyhaven.com/a/grass_ground | **CC0** | Tiled over the heightfield terrain. |

| Ornamental grass clump (722 KB, 1.2 m nominal) | `assets/models/grass-clump.glb` | Innerscene: https://www.innerscene.com/tools/library/3d-parts/ornamental-grass-clump-feb33ef2 | **CC0 1.0** | Instanced ×1400 at lawn-tuft scale (~0.42 m) over the terrain; cone-blade fallback only while loading/if load fails. |

| Sweet potato tuber (1k GLTF + PBR textures, ~1.8 MB) | `assets/models/sweet_potato/` | Poly Haven: https://polyhaven.com/a/sweet_potato | **CC0** | Spawned as a 3-tuber cluster; procedural leaf-mound fallback only if load fails. |
| Dairy cow / medium dog / wool sheep (GLB ~0.9 MB each) | `assets/models/cow.glb`, `dog.glb`, `sheep.glb` | Innerscene: dairy-cow-cfd4017e, medium-dog-standing-5d64e1cd, wool-sheep-bbf79604 | **CC0 1.0** | Real-scale (1.5 m / 0.68 m / 0.86 m overall height), catalogued in organisms.json. |
| Apple / bananas / stone (1k GLTF bundles) | `assets/models/food_apple_01/`, `bananas/`, `stone_01/` | Poly Haven: food_apple_01, bananas, stone_01 | **CC0** | Foods mapped to Foundation FDC records; stone mapped to materials.json generic stone. |

Batch 2026-12-09 via `tools/fetch_assets_search.py` (Innerscene search API,
CC0): pig, cat, chicken (farm hen), duck (mallard), deer, polar bear, wolf, fox,
rabbit, sea turtle, squirrel monkey, red kangaroo, dromedary camel, donkey,
Scots pine, Japanese maple, oil palm, crabapple — see `assets/manifest.json`
for per-file source IDs, titles, licenses, and sizes. Wrong-pick lessons are
encoded in the tool's BAD_TITLE_WORDS filter (statues/blinds/coats/raisins…).

Second batch 2026-12-09 via `tools/fetch_assets_search.py` (CC0): rainbow
trout, great white shark, red-eyed tree frog (on a leaf — leaf is part of the
model), owl, penguin (sized to king penguin), spinner dolphin, monarch
butterfly (female; first search picked an industrial butterfly *valve* —
rejected and refetched with `valve`/`gearbox` added to BAD_TITLE_WORDS),
honey bee worker, common octopus, bald eagle (perched). Aquatic species
(trout/shark/dolphin/octopus) rest on the terrain until water bodies exist;
bee/butterfly are spawned at true scale (zoom to see them); owl/penguin
source models carry no species name, so their organisms.json ranges are
labelled as scale references, not identifications. See
`assets/manifest.json` for per-file source IDs/titles/sizes.

Procedural (code-generated in `web/main.js`, no external asset): electron/proton
visualisations (symbolic scale — real particles are pointlike/confined), and
the oak/elephant/sweet-potato fallbacks used only if a GLB fails to load. (Poly Haven's own tree GLBs were rejected: the 1k bundle references
a ~60 MB geometry bin; the Innerscene oak above is 5.9 MB.)

Asset pipeline rule: every future model needs (1) a license permitting
redistribution on GitHub Pages (CC0/CC-BY with credit recorded here),
(2) real-world scale in metres (normalized & verified against catalog
dimensions at load), (3) a size budget (single GLBs < ~10 MB preferred;
GitHub repo guidance <100 MB/file hard limit), (4) an entry in this table
with source URL.
