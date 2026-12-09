"""Ingest TRY categorical traits (GBIF-corrected) into data/traits-try.json.

Source: TRY Categorical Traits, GBIF-corrected species file via BioDT OPeNDAP
mirror (TRY File Archive #3, CC BY 3.0; Kattge et al. 2012, DOI 10.17871/TRY.3):
  http://opendap.biodt.eu/grasslands-pdt/speciesMappingLookupTables/TRY_Categorical_traits__Species__GBIF_corrected.txt
The file is updated Dec 2025 with GBIF-corrected names, so joining to
data/species-full/plantae.tsv.xz by canonical name is expected to match most
rows (unmatched keep gbif_key=null). Full TRY numeric trait downloads remain
registration/IPG-gated (try-db.org data requests) and are not scraped here;
this categorical public release (growth form, woodiness) is the open subset.

Run: python tools/ingest_traits_try.py
"""

import csv, io, json, lzma, re, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "traits-try.json"
URL = ("http://opendap.biodt.eu/grasslands-pdt/speciesMappingLookupTables/"
       "TRY_Categorical_traits__Species__GBIF_corrected.txt")


def fetch(url):
    last = None
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "world-sim/2.6 github"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
    raise last


def slug(name, used):
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    base, i = s, 2
    while s in used:
        s = f"{base}_{i}"; i += 1
    used.add(s)
    return s


def main():
    rows = list(csv.DictReader(io.StringIO(fetch(URL)), delimiter="\t"))
    wanted = {r["Species GBIF"] for r in rows}
    keys = {}
    plantae = ROOT / "data" / "species-full" / "plantae.tsv.xz"
    if plantae.exists():
        with lzma.open(plantae, "rt", encoding="utf-8") as fh:
            header = fh.readline().rstrip("\n").split("\t")
            ci, ki = header.index("canonical_name"), header.index("id")
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) > ki and parts[ci] in wanted:
                    keys[parts[ci]] = parts[ki]
    entries, used = [], set()
    for r in rows:
        name = r["Species GBIF"]
        traits = []
        for col, tid in (("PlantGrowthForm", "plant_growth_form"), ("Woodiness", "woodiness")):
            v = (r.get(col) or "").strip()
            if v:
                traits.append({"trait_id": tid, "value": v, "unit": None,
                               "certainty": None, "source_ref": "TRY Categorical Traits (CC BY 3.0)"})
        entries.append({
            "id": slug(name, used),
            "scientific_name": name,
            "common_name": None,
            "family": r.get("Family"),
            "source_dataset": "try_categorical_gbif_corrected",
            "source_ids": {"original_name": r.get("Species Original")},
            "gbif_key": keys.get(name),
            "traits": traits,
        })
    matched = sum(1 for e in entries if e["gbif_key"])
    doc = {
        "meta": {
            "name": "traits-try",
            "level": 6,
            "source": "TRY Categorical Traits GBIF-corrected file (TRY File Archive #3, CC BY 3.0; Kattge et al. 2012 DOI 10.17871/TRY.3) via BioDT OPeNDAP mirror, retrieved 2026-12-09. See tools/ingest_traits_try.py.",
            "source_url": URL,
            "retrieved": "2026-12-09",
            "count": len(entries),
            "trait_observations": sum(len(e["traits"]) for e in entries),
            "gbif_matched": matched,
            "units": {},
            "notes": "Categorical traits only (plant growth form, woodiness) from the public TRY categorical release; full numeric TRY downloads are registration/IPG-gated and were not scraped. GBIF keys joined by exact canonical name vs species-full plantae file (names already GBIF-corrected in source); unmatched keep null.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} TRY species, GBIF-matched {matched} ({matched/len(entries):.1%})")
    oak = next((e for e in entries if e["scientific_name"] == "Quercus robur"), None)
    print("Quercus robur:", oak)


if __name__ == "__main__":
    main()
