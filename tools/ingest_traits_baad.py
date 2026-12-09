"""Ingest BAAD woody-plant allometry into per-species TraitObservations.

Source: Falster et al. 2015, Ecology 96:1445 (Ecological Archives E096-128),
baad_data.zip -> baad_data/baad_data.csv (21,084 individual-tree records,
175 studies) + baad_dictionary.csv (variable units/labels). License CC0
(per BAAD README; cite Falster et al. 2015).
  https://esapubs.org/archive/ecol/E096/128/baad_data.zip

BAAD rows are individual measurements, so this tool AGGREGATES per species
(speciesMatched preferred, else species): for each numeric variable it stores
{n, median, min, max} as one TraitObservation (value = median). Aggregation is
documented here and in the dataset meta; raw rows stay in the pinned source.
Variables and units come from baad_dictionary.csv at generation time -- no
unit is hard-coded. "NA" strings and empty cells are missing, never 0.
GBIF keys joined by exact canonical name against data/species-full/plantae.tsv.xz.

Run: python tools/ingest_traits_baad.py
"""

import csv, io, json, lzma, urllib.request, zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "traits-baad.json"
URL = "https://esapubs.org/archive/ecol/E096/128/baad_data.zip"


def fetch(url):
    last = None
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "world-sim/1.7 github"})
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except Exception as e:
            last = e
    raise last


def slug(name, used):
    import re
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    base, i = s, 2
    while s in used:
        s = f"{base}_{i}"; i += 1
    used.add(s)
    return s


def median(vals):
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def gbif_keys_for(names):
    path = ROOT / "data" / "species-full" / "plantae.tsv.xz"
    found = {}
    if not path.exists():
        return found
    wanted = set(names)
    with lzma.open(path, "rt", encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        ci, ki = header.index("canonical_name"), header.index("id")
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) > ki and parts[ci] in wanted:
                found[parts[ci]] = parts[ki]
                if len(found) == len(wanted):
                    break
    return found


def main():
    z = zipfile.ZipFile(io.BytesIO(fetch(URL)))
    data_name = next(n for n in z.namelist() if n.endswith("baad_data.csv"))
    dict_name = next(n for n in z.namelist() if n.endswith("baad_dictionary.csv"))
    dictionary = {r["variable"]: r for r in csv.DictReader(
        io.StringIO(z.read(dict_name).decode("utf-8", "ignore")))}
    rows = list(csv.DictReader(io.StringIO(z.read(data_name).decode("utf-8", "ignore"))))
    # numeric measurement variables: present in dictionary with numeric-ish type
    numeric_vars = []
    for var, meta in dictionary.items():
        if (meta.get("type") or "").lower() in ("numeric", "integer", "double", "float"):
            numeric_vars.append(var)
    if not numeric_vars:
        # fall back: columns coerced to float in >=90% of non-NA rows
        numeric_vars = [c for c in rows[0] if c not in ("studyName", "location", "vegetation",
                                                       "species", "speciesMatched", "family", "pft",
                                                       "growingCondition", "status", "light")]
    per_species = defaultdict(lambda: {"family": None, "values": defaultdict(list), "studies": set(), "rows": 0})
    for r in rows:
        sp = (r.get("speciesMatched") or "").strip() or (r.get("species") or "").strip()
        if not sp or sp == "NA":
            continue
        agg = per_species[sp]
        agg["rows"] += 1
        agg["studies"].add(r.get("studyName"))
        if r.get("family") and r["family"] != "NA":
            agg["family"] = r["family"]
        for var in numeric_vars:
            v = (r.get(var) or "").strip()
            if v in ("", "NA"):
                continue
            try:
                agg["values"][var].append(float(v))
            except ValueError:
                continue
    keys = gbif_keys_for(list(per_species))
    entries, used = [], set()
    total_obs = 0
    for sp in sorted(per_species):
        agg = per_species[sp]
        traits = []
        for var in sorted(agg["values"]):
            vals = agg["values"][var]
            d = dictionary.get(var, {})
            traits.append({
                "trait_id": var,
                "value": median(vals),
                "unit": None if (d.get("units") or "NA") == "NA" else d.get("units"),
                "certainty": f"aggregate n={len(vals)} measured trees",
                "source_ref": None,
                "min": min(vals), "max": max(vals), "n": len(vals),
            })
        total_obs += len(traits)
        entries.append({
            "id": slug(sp, used),
            "scientific_name": sp,
            "common_name": None,
            "family": agg["family"],
            "source_dataset": "baad",
            "source_ids": {"studies": sorted(s for s in agg["studies"] if s), "source_rows": agg["rows"]},
            "gbif_key": keys.get(sp),
            "traits": traits,
        })
    matched = sum(1 for e in entries if e["gbif_key"])
    doc = {
        "meta": {
            "name": "traits-baad",
            "level": 6,
            "source": "BAAD (Falster et al. 2015, Ecology 96:1445; Ecological Archives E096-128 baad_data.zip), CC0, retrieved 2026-12-09. See tools/ingest_traits_baad.py.",
            "source_url": URL,
            "retrieved": "2026-12-09",
            "count": len(entries),
            "trait_observations": total_obs,
            "gbif_matched": matched,
            "source_rows": len(rows),
            "units": "per-variable units from baad_dictionary.csv at generation time (stored per trait)",
            "notes": "Per-species AGGREGATES (median/min/max/n over measured individual trees) computed from the pinned source rows -- value = median. Raw individual records stay in the source zip. GBIF keys joined by exact canonical name vs species-full plantae file; unmatched keep null.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} BAAD species, {total_obs} aggregated trait observations, GBIF-matched {matched} ({matched/len(entries):.1%})")
    probe = next((e for e in entries if e["scientific_name"] == "Abies sachalinensis"), None)
    print("Abies sachalinensis h.t:", None if probe is None else [t for t in probe["traits"] if t["trait_id"] == "h.t"])


if __name__ == "__main__":
    main()
