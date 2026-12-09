# Asset credits & licenses

All 3D assets in `assets/` are openly licensed. Catalog *data* provenance is
in docs/RESEARCH.md; this file covers models/textures only.

| Asset | File | Source | License | Notes |
|---|---|---|---|---|
| African elephant (real model, textured, real-world scale 6.98×3.74×3.56 m) | `assets/models/african-elephant.glb` (8.1 MB) | Innerscene 3D Parts Library, original model: https://www.innerscene.com/tools/library/3d-parts/african-elephant-30c02485 | **CC0 1.0** (public domain) | Continuous skin mesh segmented at runtime into body + 4 articulated legs (see web/main.js). Toenail/eye/tusk/tail sub-meshes preserved. |
| Boulder (1k GLTF + PBR textures) | `assets/models/boulder_01/` (~5.7 MB) | Poly Haven: https://polyhaven.com/a/boulder_01 | **CC0** | Geometry bin is Poly Haven's shared high-res bin; textures are the 1k set. |
| Grass ground PBR textures (diffuse + normal, 1k) | `assets/textures/grass_ground/` (~2.2 MB) | Poly Haven: https://polyhaven.com/a/grass_ground | **CC0** | Tiled over the heightfield terrain. |

Procedural (code-generated in `web/main.js`, no external asset): oak trees,
sweet-potato plant, electron/proton visualisations (symbolic scale), grass
blades (instanced cones). Poly Haven's CC0 tree GLBs were evaluated and
rejected for now: the 1k bundle references a ~60 MB geometry bin — an
optimized tree (<10 MB) is on the roadmap.

Asset pipeline rule: every future model needs (1) a license permitting
redistribution on GitHub Pages (CC0/CC-BY with credit recorded here),
(2) real-world scale in metres (normalized & verified against catalog
dimensions at load), (3) a size budget (single GLBs < ~10 MB preferred;
GitHub repo guidance <100 MB/file hard limit), (4) an entry in this table
with source URL.
