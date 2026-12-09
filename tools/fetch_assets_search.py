"""Automated CC0 asset discovery via the Innerscene library search API.

For each term: GET https://www.innerscene.com/api/library/search?q=<term>,
pick the first GLB result that is CC0 and not a statue/toy/cake/head-only
model, download via /api/library/{id}/download (25 MB guard), and record
it in assets/manifest.json (source id/title/license/bytes/page URL).
This is the scalable replacement for hand-picking single assets: new
terms are added to TERMS and re-running fetches only missing files.

Run: python tools/fetch_assets_search.py
"""

import json, re, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "assets" / "models"
MANIFEST = ROOT / "assets" / "manifest.json"
UA = {'User-Agent': 'Mozilla/5.0 (world-sim asset pipeline)'}
MAX_BYTES = 25 * 1024 * 1024
BAD_TITLE_WORDS = ('statue', 'cake', 'toy', 'head relief', 'figurine', 'plush',
                   'blind', 'roller', 'chair', 'coat', 'hanger', 'heater', 'soup',
                   'asteroid', 'wind', 'lamp', 'costume', 'onesie', 'towel',
                   'hutch', 'cage', 'coop', 'risotto', 'plate', 'dish', 'recipe', 'cooked',
                   'valve', 'gearbox')

# term -> destination filename. Terms are search queries, chosen to find
# whole-organism / whole-object models on Innerscene.
TERMS = {
    'pig standing': 'pig.glb',
    'cat standing': 'cat.glb',
    'hen bird': 'chicken.glb',
    'duck bird': 'duck.glb',
    'deer standing': 'deer.glb',
    'bear standing': 'bear.glb',
    'wolf standing': 'wolf.glb',
    'fox animal': 'fox.glb',
    'bunny rabbit': 'rabbit.glb',
    'turtle': 'turtle.glb',
    'monkey': 'monkey.glb',
    'kangaroo': 'kangaroo.glb',
    'camel animal': 'camel.glb',
    'donkey': 'donkey.glb',
    'pine tree': 'pine-tree.glb',
    'maple tree': 'maple-tree.glb',
    'palm tree': 'palm-tree.glb',
    'apple tree': 'apple-tree.glb',
    'orange fruit': 'orange.glb',
    'carrot': 'carrot.glb',
    'tomato vegetable': 'tomato.glb',
    'pumpkin vegetable': 'pumpkin.glb',
    'bread loaf': 'bread.glb',
    'cheese wheel': 'cheese.glb',
    'trout fish': 'trout.glb',
    'shark': 'shark.glb',
    'frog': 'frog.glb',
    'owl bird': 'owl.glb',
    'penguin': 'penguin.glb',
    'dolphin': 'dolphin.glb',
    'monarch butterfly insect': 'butterfly.glb',
    'honey bee': 'bee.glb',
    'octopus': 'octopus.glb',
    'eagle bird': 'eagle.glb',
}


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def get_bytes(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def acceptable(part):
    if part.get('ext') != 'glb':
        return False
    if not str(part.get('license', '')).startswith('CC0'):
        return False
    title = (part.get('title') or '').lower()
    return not any(w in title for w in BAD_TITLE_WORDS)


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    manifest = []
    if MANIFEST.exists():
        manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    have = {m['file'] for m in manifest}
    for term, filename in TERMS.items():
        dest = DEST / filename
        if dest.exists() and dest.stat().st_size > 0:
            print('have', filename); continue
        try:
            results = get_json('https://www.innerscene.com/api/library/search?q=' +
                               urllib.request.quote(term)).get('parts', [])
        except Exception as e:
            print(f'WARN search {term!r}: {e}'); continue
        pick = next((p for p in results if acceptable(p)), None)
        if not pick:
            print(f'NO acceptable asset for {term!r} ({len(results)} results)'); continue
        try:
            data = get_bytes(f"https://www.innerscene.com/api/library/{pick['id']}/download")
        except Exception as e:
            print(f'WARN download {term!r}: {e}'); continue
        if len(data) > MAX_BYTES:
            print(f'SKIP {term!r}: {len(data)/1e6:.0f} MB over guard'); continue
        if data[:4] != b'glTF':
            print(f'SKIP {term!r}: not a GLB'); continue
        dest.write_bytes(data)
        entry = {
            'term': term, 'file': filename, 'source_id': pick['id'],
            'title': pick.get('title'), 'license': pick.get('license'),
            'bytes': len(data),
            'source_url': f"https://www.innerscene.com/tools/library/3d-parts/{pick['id']}",
            'description': (pick.get('description') or '')[:300],
        }
        manifest = [m for m in manifest if m['file'] != filename] + [entry]
        print('got', filename, len(data), '<-', pick['id'], '|', pick.get('title'))
    MANIFEST.write_text(json.dumps(manifest, indent=1), encoding='utf-8')
    print(f'manifest: {len(manifest)} assets')


if __name__ == '__main__':
    main()
