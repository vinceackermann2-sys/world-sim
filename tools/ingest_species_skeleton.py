"""Ingest a GBIF Backbone species skeleton sample into data/species-skeleton.json.

Source: GBIF Backbone Taxonomy (datasetKey d7dddbf4-2cf0-4f39-9b2a-bb099caae36c,
the legacy backbone frozen in 2023; GBIF is migrating to Catalogue of Life XR --
keys are pinned to THIS dataset version and will drift across backbones).
API: https://api.gbif.org/v1/species/search (status=ACCEPTED, rank=SPECIES).

Sampling (documented bias): seeded tree-walk from the 7 kingdom roots
using /species/{key}/children, sampling 6 branches per node (frontier cap
500/level, max 4 species per genus-node). GBIF search cannot stride-sample:
deep offsets >100k return 400 and kingdomKey/taxonKey filters are ignored
by the search index (verified 2026-12-09). This is a broad taxonomic
coverage sample, NOT random and NOT the full skeleton (full DwC-A
ingestion is a later phase; the archive is hundreds of MB).
Seed organism species from data/organisms.json are additionally resolved via
the GBIF match API and included (flagged seed_match).

Licenses: GBIF backbone constituent datasets carry mixed licenses
(CC0 / CC BY / CC BY-NC per constituent dataset). Each entry preserves its
constituentKey; this snapshot asserts NO single dataset license -- check the
constituent dataset's license before redistribution beyond fair use.

Run: python tools/ingest_species_skeleton.py  (takes several minutes: ~10^3 API calls)
"""

import json, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "species-skeleton.json"
API = "https://api.gbif.org/v1/species"
KINGDOMS = {1: "Animalia", 2: "Archaea", 3: "Bacteria", 4: "Chromista",
            5: "Fungi", 6: "Plantae", 7: "Protozoa"}
SAMPLES_PER_KINGDOM = 175


def get(path, params):
    url = f"{API}/{path}?" + urllib.parse.urlencode(params)
    last = None
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "world-sim/1.1 github"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except Exception as e:
            last = e
            time.sleep(2)
    raise last


def slim(r, seed_match=False, match_type=None):
    return {
        "id": f"gbif_{r['key']}",
        "gbif_key": r["key"],
        "scientific_name": r.get("scientificName"),
        "canonical_name": r.get("canonicalName"),
        "authorship": r.get("authorship"),
        "rank": r.get("rank"),
        "status": r.get("taxonomicStatus"),
        "kingdom": r.get("kingdom"), "phylum": r.get("phylum"),
        "genus": r.get("genus"), "species": r.get("species"),
        "parent_key": r.get("parentKey"),
        "dataset_key": r.get("datasetKey"),
        "constituent_key": r.get("constituentKey"),
        "higher_classification": r.get("higherClassificationMap") or {},
        "seed_match": seed_match,
        "match_type": match_type,
    }


def main():
    entries, seen = [], {}
    # Tree-walk sampling via /species/{key}/children (search deep offsets are
    # capped at 100k by GBIF and kingdomKey filtering is ignored by the search
    # index -- both verified 2026-12-09). Deterministic seeded branch sampling.
    import random as _random
    rng = _random.Random(20261209)

    def fetch_children(key, max_children=300):
        out, offset = [], 0
        while offset < max_children:
            page = get(f"{key}/children", {"limit": 100, "offset": offset})
            res = page.get("results", [])
            out.extend(res)
            if len(res) < 100:
                break
            offset += 100
        return out

    frontier_all = [1, 2, 3, 4, 5, 6, 7]  # GBIF kingdom root keys
    for root_key in frontier_all:
        frontier = [root_key]
        for depth in range(14):
            next_frontier = []
            for key in frontier:
                try:
                    children = fetch_children(key)
                except Exception as e:
                    print(" WARN children", key, e, flush=True)
                    continue
                accepted = [c for c in children if c.get("taxonomicStatus") == "ACCEPTED"]
                species_kids = [c for c in accepted if c.get("rank") == "SPECIES"]
                if species_kids:
                    rng.shuffle(species_kids)
                    for r in species_kids[:4]:  # cap per genus/node
                        if r["key"] not in seen:
                            seen[r["key"]] = slim(r)
                branch = [c for c in accepted if c.get("rank") != "SPECIES"]
                # descendant-weighted branch sampling: top-3 by numDescendants
                # (keeps megadiverse lineages in play) + random others to 8 total
                branch_sorted = sorted(branch, key=lambda c: c.get("numDescendants") or 0, reverse=True)
                picks = list(branch_sorted[:3])
                rest = branch_sorted[3:]
                rng.shuffle(rest)
                picks.extend(rest[:5])
                next_frontier.extend(c["key"] for c in picks)
            rng.shuffle(next_frontier)
            frontier = next_frontier[:110]
            print(f"kingdom {root_key} depth {depth}: frontier={len(frontier)} collected={len(seen)}", flush=True)
            if not frontier:
                break
    # seed organisms by scientific name (exact accepted matches preferred)
    organisms = json.loads((ROOT / "data" / "organisms.json").read_text())["entries"]
    for org in organisms:
        name = org.get("scientific_name")
        if not name:
            continue
        try:
            m = get("match", {"name": name})
        except Exception as e:
            print("match ERR", name, e); continue
        key = m.get("usageKey") or m.get("speciesKey")
        mtype = m.get("matchType")
        if not key or m.get("status") == "SYNONYM" and m.get("acceptedUsageKey"):
            key = m.get("acceptedUsageKey")
        if not key:
            print("no match", name, m.get("matchType")); continue
        try:
            r = get(str(key), {})
        except Exception as e:
            print("fetch ERR", name, e); continue
        if r.get("key") not in seen and r.get("rank") == "SPECIES":
            seen[r["key"]] = slim(r, seed_match=True, match_type=mtype)
            print("seed matched", name, "->", r.get("scientificName"), mtype)
    entries = sorted(seen.values(), key=lambda e: e["gbif_key"])
    from collections import Counter
    per_kingdom = Counter(e["kingdom"] for e in entries)
    doc = {
        "meta": {
            "name": "species-skeleton",
            "level": 6,
            "source": "GBIF Backbone Taxonomy via species/search API (datasetKey d7dddbf4-2cf0-4f39-9b2a-bb099caae36c, legacy backbone frozen 2023), retrieved 2026-12-09. See tools/ingest_species_skeleton.py.",
            "retrieved": "2026-12-09",
            "count": len(entries),
            "sampled_per_kingdom": dict(per_kingdom),
            "sampling": "seeded tree-walk from the 7 kingdom roots via /species/{key}/children (per-kingdom walks; branch sampling = top-3 by numDescendants + up to 5 random, frontier cap 110/kingdom/level, max 4 species per genus-node), plus exact seed-organism matches; NOT random, NOT complete (full backbone is 2.2M+ accepted extant species in Catalogue of Life terms; GBIF search deep offsets are capped at 100k and kingdomKey filtering is ignored -- verified 2026-12-09)",
            "notes": "Names/classification only -- traits (mass, lifespan, diet) are sparse observations, not skeleton fields (see docs/RESEARCH.md TraitObservation design). Constituent datasets have mixed CC0/CC-BY/CC-BY-NC licenses; constituentKey preserved per entry, no single license asserted for this snapshot.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} species skeleton entries -> {OUT}")


if __name__ == "__main__":
    main()
