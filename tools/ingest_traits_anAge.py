"""Ingest AnAge (Animal Ageing and Longevity Database) into data/traits-anage.json.

Source: Human Ageing Genomic Resources (HAGR), AnAge build 15,
https://genomics.senescence.info/species/dataset.zip (anage_data.txt),
freely available under HAGR license terms (see site legal page); retrieved
2026-12-09. 4,645 rows in the downloaded file (site text says 4,671 entries
for build 15 -- the zip row count is what is ingested and reported).
Maximum longevity is the headline trait; maturity ages, gestation,
litter/clutch, weights, metabolic rate, body temperature, IMR and MRDT are
stored as published with Data-quality / Specimen-origin preserved raw.
Empty cells are missing -- never stored. GBIF keys joined by exact canonical
name against species-full animalia+plantae+fungi+bacteria files.

Run: python tools/ingest_traits_anAge.py
"""

import csv, io, json, lzma, sys, urllib.request, zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_traits_elton import slug

OUT = ROOT / "data" / "traits-anage.json"
URL = "https://genomics.senescence.info/species/dataset.zip"
JOIN_FILES = ["animalia.tsv.xz", "plantae.tsv.xz", "fungi.tsv.xz", "bacteria.tsv.xz", "archaea.tsv.xz"]

TRAIT_MAP = {
    "Female maturity (days)": ("female_maturity", "d"),
    "Male maturity (days)": ("male_maturity", "d"),
    "Gestation/Incubation (days)": ("gestation_incubation", "d"),
    "Weaning (days)": ("weaning_age", "d"),
    "Litter/Clutch size": ("litter_clutch_size", "count"),
    "Litters/Clutches per year": ("litters_clutches_per_year", "1/yr"),
    "Inter-litter/Interbirth interval": ("inter_litter_interval", None),
    "Birth weight (g)": ("birth_weight", "g"),
    "Weaning weight (g)": ("weaning_weight", "g"),
    "Adult weight (g)": ("adult_weight", "g"),
    "Growth rate (1/days)": ("growth_rate", "1/d"),
    "Maximum longevity (yrs)": ("maximum_longevity", "yr"),
    "IMR (per yr)": ("imr", "1/yr"),
    "MRDT (yrs)": ("mrdt", "yr"),
    "Metabolic rate (W)": ("metabolic_rate", "W"),
    "Body mass (g)": ("body_mass", "g"),
    "Temperature (K)": ("temperature", "K"),
}


def fetch_rows():
    last = None
    for _ in range(4):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "world-sim/3.3 github"})
            with urllib.request.urlopen(req, timeout=300) as r:
                body = r.read()
            z = zipfile.ZipFile(io.BytesIO(body))
            text = z.read("anage_data.txt").decode("utf-8", "ignore")
            return list(csv.DictReader(io.StringIO(text), delimiter="\t"))
        except Exception as e:
            last = e
    raise last


def gbif_keys_multi(names):
    wanted = set(names)
    found = {}
    for fname in JOIN_FILES:
        path = ROOT / "data" / "species-full" / fname
        if not path.exists():
            continue
        with lzma.open(path, "rt", encoding="utf-8") as fh:
            header = fh.readline().rstrip("\n").split("\t")
            ci, ki = header.index("canonical_name"), header.index("id")
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) > ki and parts[ci] in wanted and parts[ci] not in found:
                    found[parts[ci]] = parts[ki]
        if len(found) == len(wanted):
            break
    return found


def main():
    rows = fetch_rows()
    binomials = [f"{r['Genus']} {r['Species']}".strip() for r in rows]
    keys = gbif_keys_multi(binomials)
    entries, used = [], set()
    total_traits = 0
    for r in rows:
        traits = []
        for col, (tid, unit) in TRAIT_MAP.items():
            raw = (r.get(col) or "").strip()
            if not raw:
                continue
            try:
                v = float(raw)
            except ValueError:
                continue
            traits.append({"trait_id": tid, "value": v, "unit": unit,
                           "certainty": r.get("Data quality") or None,
                           "source_ref": r.get("Source") or None})
        total_traits += len(traits)
        binomial = f"{r['Genus']} {r['Species']}".strip()
        entries.append({
            "id": slug(binomial, used),
            "scientific_name": binomial,
            "common_name": (r.get("Common name") or "").strip() or None,
            "family": r.get("Family") or None,
            "source_dataset": "anage",
            "source_ids": {"HAGRID": r.get("HAGRID"), "kingdom": r.get("Kingdom"),
                           "phylum": r.get("Phylum"), "class_": r.get("Class"),
                           "order": r.get("Order"),
                           "specimen_origin": r.get("Specimen origin"),
                           "sample_size": r.get("Sample size")},
            "gbif_key": keys.get(binomial),
            "traits": traits,
        })
    matched = sum(1 for e in entries if e["gbif_key"])
    per_class = Counter(e["source_ids"]["class_"] for e in entries)
    per_kingdom = Counter(e["source_ids"]["kingdom"] for e in entries)
    doc = {
        "meta": {
            "name": "traits-anage",
            "level": 6,
            "source": "AnAge Database of Animal Ageing and Longevity (Human Ageing Genomic Resources, build 15), https://genomics.senescence.info/species/dataset.zip, retrieved 2026-12-09. See tools/ingest_traits_anAge.py.",
            "source_url": URL,
            "retrieved": "2026-12-09",
            "count": len(entries),
            "trait_observations": total_traits,
            "gbif_matched": matched,
            "per_class_top": dict(per_class.most_common(12)),
            "per_kingdom": dict(per_kingdom),
            "units": "per-trait units as published (days/g/yr/W/K/count); inter-litter interval unit not stated in source -- stored null, do not assume.",
            "notes": "Values stored as published per species; empties excluded. certainty = AnAge Data quality raw code (high/medium/low/acceptable/unacceptable); specimen_origin/sample_size preserved in source_ids. GBIF keys joined by exact binomial across animalia/plantae/fungi/bacteria/archaea species-full files; unmatched keep null. Fish/amphibian/invertebrate longevity is the new contribution vs AmnioteDB/EltonTraits/PanTHERIA.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} AnAge species ({dict(per_kingdom)}), {total_traits} observations, GBIF-matched {matched} ({matched/len(entries):.1%})")
    print("top classes:", per_class.most_common(8))
    homo = next(e for e in entries if e["scientific_name"] == "Homo sapiens")
    print("Homo sapiens max longevity:", [t for t in homo["traits"] if t["trait_id"] == "maximum_longevity"], "gbif:", homo["gbif_key"])


if __name__ == "__main__":
    main()
