"""Download licensed real 3D assets into assets/models/.

Manifest-driven fetcher for the two CC0 sources used by world-sim:
  * Poly Haven (CC0): GLTF 1k bundle (gltf + bin + textures) by asset id
  * Innerscene (CC0): single-file GLB by part id (/api/library/{id}/download)

Every downloaded asset is recorded in ASSETS.md with source URL + license.
Sizes are checked against Poly Haven's files API before downloading
(bundles whose shared geometry bin is huge, e.g. fir_tree_01 at 478 MB,
are rejected by the MAX_MB guard).

Run: python tools/fetch_assets.py
"""

import json, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "assets" / "models"
UA = {'User-Agent': 'world-sim/2.7 github'}
MAX_MB = 25

POLYHAVEN = {
    'food_apple_01': 'food_apple_01',
    'bananas': 'bananas',
    'stone_01': 'stone_01',
}
INNERSCENE = {
    'dairy-cow-cfd4017e': 'cow.glb',
    'medium-dog-standing-5d64e1cd': 'dog.glb',
    'wool-sheep-bbf79604': 'sheep.glb',
    'goat-white-with-horns-38f30dd7': 'goat.glb',
}


def get_bytes(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def fetch_polyhaven(asset_id):
    files = json.loads(get_bytes(f'https://api.polyhaven.com/files/{asset_id}'))
    gltf = files['gltf']['1k']['gltf']
    total = gltf.get('size', 0) + sum(v.get('size', 0) for v in gltf.get('include', {}).values())
    if total > MAX_MB * 1e6:
        print(f'SKIP {asset_id}: bundle {total/1e6:.0f} MB exceeds {MAX_MB} MB guard')
        return
    outdir = DEST / asset_id
    outdir.mkdir(parents=True, exist_ok=True)
    targets = [(gltf['url'], Path(gltf['url']).name)]
    targets += [(v['url'], rel) for rel, v in gltf.get('include', {}).items()]
    for url, rel in targets:
        dest = outdir / rel
        if dest.exists() and dest.stat().st_size > 0:
            print(' have', dest.relative_to(ROOT)); continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(get_bytes(url))
        print(' got', dest.relative_to(ROOT), dest.stat().st_size)


def fetch_innerscene(part_id, filename):
    dest = DEST / filename
    if dest.exists() and dest.stat().st_size > 0:
        print(' have', dest.relative_to(ROOT)); return
    data = get_bytes(f'https://www.innerscene.com/api/library/{part_id}/download')
    assert data[:4] == b'glTF', f'{filename}: not a GLB'
    dest.write_bytes(data)
    print(' got', dest.relative_to(ROOT), len(data))


def main():
    for asset_id in POLYHAVEN:
        fetch_polyhaven(asset_id)
    for part_id, filename in INNERSCENE.items():
        try:
            fetch_innerscene(part_id, filename)
        except Exception as e:
            print(f'WARN {part_id} ({filename}): {e} -- skipped, fix manifest if needed')


if __name__ == '__main__':
    main()
