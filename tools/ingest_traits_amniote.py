"""Ingest Amniote Life History Database into data/traits-amniote.json.

Source: Myhrvold et al. 2015, Ecology 96:3109 (Ecological Archives E096-269),
Amniote_Database_Aug_2015.csv -- median values per species (21,322 species:
birds, mammals, reptiles), CC0. Missing values are coded -999 in the source
and are excluded, never stored. GBIF keys joined by exact canonical name
against data/species-full/animalia.tsv.xz (reusing the EltonTraits join).

Run: python tools/ingest_traits_amniote.py
"""

import csv, io, json, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_traits_elton import gbif_keys_for, slug

OUT = ROOT / "data" / "traits-amniote.json"
URL = "https://esapubs.org/archive/ecol/E096/269/Data_Files/Amniote_Database_Aug_2015.csv"
UNITS = {"_g": "g", "_d": "d", "_y": "y", "_cm": "cm", "_mm": "mm", "_n": "count"}


def fetch(url):
    last = None
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "world-sim/2.10 github"})
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
    raise last


def unit_of(col):
    for suffix, unit in UNITS.items():
        if col.endswith(suffix):
            return unit
    return None


def main():
    rows = list(csv.DictReader(io.StringIO(fetch(URL))))
    binomials = [f"{r['genus']} {r['species']}" for r in rows]
    keys = gbif_keys_for(binomials)
    entries, used = [], set()
    total_traits = 0
    for r in rows:
        traits = []
        for col, val in r.items():
            if col in ("class", "order", "family", "genus", "species", "subspecies", "common_name"):
                continue
            try:
                v = float(val)
            except (TypeError, ValueError):
                continue
            if v == -999:
                continue
            traits.append({"trait_id": col, "value": v, "unit": unit_of(col),
                           "certainty": "median as published (Amniote DB)", "source_ref": None})
        total_traits += len(traits)
        binomial = f"{r['genus']} {r['species']}"
        trinomial = binomial if (r.get("subspecies") or "-999") == "-999" \
            else f"{binomial} {r['subspecies']}"
        entries.append({
            "id": slug(trinomial, used),
            "scientific_name": trinomial,
            "common_name": r.get("common_name") or None,
            "family": r.get("family"),
            "source_dataset": "amniote_db",
            "source_ids": {"class": r.get("class"), "order": r.get("order")},
            "gbif_key": keys.get(binomial),
            "traits": traits,
        })
    matched = sum(1 for e in entries if e["gbif_key"])
    from collections import Counter
    per_class = Counter(e["source_ids"]["class"] for e in entries)
    doc = {
        "meta": {
            "name": "traits-amniote",
            "level": 6,
            "source": "Amniote Life History Database (Myhrvold et al. 2015, Ecology 96:3109; Ecological Archives E096-269), CC0, retrieved 2026-12-09. See tools/ingest_traits_amniote.py.",
            "source_url": URL,
            "retrieved": "2026-12-09",
            "count": len(entries),
            "trait_observations": total_traits,
            "gbif_matched": matched,
            "per_class": dict(per_class),
            "units": "per-trait unit parsed from column suffix (_g grams, _d days, _y years, _cm, _mm, _n count)",
            "notes": "Values are published per-species MEDIANS (Amniote DB Aug 2015 final database output). -999 missing excluded. GBIF keys joined by exact binomial vs species-full animalia file; unmatched keep null. Reptile coverage is the new contribution vs EltonTraits/PanTHERIA (birds/mammals).",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} Amniote species ({dict(per_class)}), {total_traits} observations, GBIF-matched {matched} ({matched/len(entries):.1%})")
    acc = next(e for e in entries if e["scientific_name"] == "Accipiter albogularis")
    print("Accipiter albogularis adult_body_mass_g:", [t for t in acc["traits"] if t["trait_id"] == "adult_body_mass_g"])


if __name__ == "__main__":
    main()
