"""Ingest EltonTraits 1.0 (birds + mammals) as TraitObservation records.

Source: Wilman et al. 2014, Ecology 95:2027 (Ecological Archives E095-178)
  https://esapubs.org/archive/ecol/E095/178/MamFuncDat.txt  (5,403 mammals)
  https://esapubs.org/archive/ecol/E095/178/BirdFuncDat.txt (~10k birds)
License: Ecological Archives data -- cite Wilman et al. 2014; see archive terms.

Schema (per docs/RESEARCH.md TraitObservation design): one entry per species,
with traits[] long-form observations {trait_id, value, unit, certainty,
source_ref}. Diet/foraging percentages are recorded only where > 0 in the
source (omission = 0). Certainty/specimen-level codes are preserved RAW as
published (Diet-Certainty, *-SpecLevel) -- e.g. mammal Diet-Certainty "ABC"
vs body-mass SpecLevel 1/2/3 imputation levels: consumers must read the
EltonTraits metadata for code meanings, this tool does not invent them.
GBIF keys are joined by canonical name against data/species-full/animalia.tsv.xz
(single streaming pass, wanted-names set only); unmatched species keep
gbif_key=null (naming differences between EltonTraits taxonomy and GBIF
backbone are real and reported in the summary print).

Run: python tools/ingest_traits_elton.py
"""

import csv, io, json, lzma, re, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "traits.json"
URLS = {
    "mammal": "https://esapubs.org/archive/ecol/E095/178/MamFuncDat.txt",
    "bird": "https://esapubs.org/archive/ecol/E095/178/BirdFuncDat.txt",
}
DIET_COLS = ["Diet-Inv", "Diet-Vend", "Diet-Vect", "Diet-Vfish", "Diet-Vunk",
             "Diet-Scav", "Diet-Fruit", "Diet-Nect", "Diet-Seed", "Diet-PlantO"]


def fetch(url):
    last = None
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "world-sim/1.5 github"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
    raise last


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def trait(trait_id, value, unit=None, certainty=None, source=None):
    return {"trait_id": trait_id, "value": value, "unit": unit,
            "certainty": certainty, "source_ref": source}


def slug(name, used):
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    base, i = s, 2
    while s in used:
        s = f"{base}_{i}"; i += 1
    used.add(s)
    return s


def parse_mammal(r):
    traits = []
    for c in DIET_COLS:
        v = num(r.get(c))
        if v:
            traits.append(trait(c.lower(), v, "%", r.get("Diet-Certainty"), r.get("Diet-Source")))
    if r.get("ForStrat-Value"):
        traits.append(trait("foraging_stratum", r["ForStrat-Value"], None,
                            r.get("ForStrat-Certainty"), r.get("ForStrat-Comment") or None))
    for col, tid in [("Activity-Nocturnal", "nocturnal"), ("Activity-Crepuscular", "crepuscular"),
                     ("Activity-Diurnal", "diurnal")]:
        if (r.get(col) or "").strip() in ("1", "0"):
            traits.append(trait(tid, bool(int(r[col])), None,
                                r.get("Activity-Certainty"), r.get("Activity-Source")))
    mass = num(r.get("BodyMass-Value"))
    if mass is not None:
        traits.append(trait("body_mass", mass, "g", r.get("BodyMass-SpecLevel"), r.get("BodyMass-Source")))
    return {
        "scientific_name": r["Scientific"],
        "family": r.get("MSWFamilyLatin"),
        "source_ids": {"MSW3_ID": r.get("MSW3_ID")},
        "traits": traits,
    }, "mammal"


def parse_bird(r):
    traits = []
    for c in DIET_COLS:
        v = num(r.get(c))
        if v:
            traits.append(trait(c.lower(), v, "%", r.get("Diet-Certainty"), r.get("Diet-Source")))
    if r.get("Diet-5Cat"):
        traits.append(trait("diet_5cat", r["Diet-5Cat"], None, r.get("Diet-Certainty"), r.get("Diet-Source")))
    for c in ["ForStrat-watbelowsurf", "ForStrat-wataroundsurf", "ForStrat-ground",
              "ForStrat-understory", "ForStrat-midhigh", "ForStrat-canopy", "ForStrat-aerial"]:
        v = num(r.get(c))
        if v:
            traits.append(trait(c.lower(), v, "%", r.get("ForStrat-SpecLevel"), r.get("ForStrat-Source")))
    if (r.get("PelagicSpecialist") or "").strip() in ("1", "0"):
        traits.append(trait("pelagic_specialist", bool(int(r["PelagicSpecialist"])), None,
                            r.get("ForStrat-SpecLevel"), r.get("ForStrat-Source")))
    if (r.get("Nocturnal") or "").strip() in ("1", "0"):
        traits.append(trait("nocturnal", bool(int(r["Nocturnal"])), None, None, None))
    mass = num(r.get("BodyMass-Value"))
    if mass is not None:
        traits.append(trait("body_mass", mass, "g", r.get("BodyMass-SpecLevel"), r.get("BodyMass-Source")))
    return {
        "scientific_name": r["Scientific"],
        "common_name": r.get("English"),
        "family": r.get("BLFamilyLatin"),
        "source_ids": {"SpecID": r.get("SpecID"), "IOCOrder": r.get("IOCOrder")},
        "traits": traits,
    }, "bird"


def gbif_keys_for(names):
    """Stream animalia.tsv.xz once, keeping only wanted canonical names."""
    path = ROOT / "data" / "species-full" / "animalia.tsv.xz"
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
    entries, used = [], set()
    for kind, url in URLS.items():
        text = fetch(url)
        for r in csv.DictReader(io.StringIO(text), delimiter="\t"):
            parsed, _ = (parse_mammal(r) if kind == "mammal" else parse_bird(r))
            name = parsed["scientific_name"]
            if not name or not name.strip():
                if parsed["traits"]:
                    raise ValueError(f"EltonTraits {kind} row has traits without a scientific name")
                continue  # The source contains empty trailing rows.
            entries.append({
                "id": slug(name, used),
                "scientific_name": name,
                "common_name": parsed.get("common_name"),
                "family": parsed.get("family"),
                "source_dataset": f"elton_traits_{kind}",
                "source_ids": parsed["source_ids"],
                "gbif_key": None,
                "traits": parsed["traits"],
            })
    keys = gbif_keys_for([e["scientific_name"] for e in entries])
    for e in entries:
        if e["scientific_name"] in keys:
            e["gbif_key"] = keys[e["scientific_name"]]
    matched = sum(1 for e in entries if e["gbif_key"])
    total_traits = sum(len(e["traits"]) for e in entries)
    doc = {
        "meta": {
            "name": "traits",
            "level": 6,
            "source": "EltonTraits 1.0 (Wilman et al. 2014, Ecology 95:2027; Ecological Archives E095-178) MamFuncDat.txt + BirdFuncDat.txt, retrieved 2026-12-09. See tools/ingest_traits_elton.py.",
            "retrieved": "2026-12-09",
            "count": len(entries),
            "trait_observations": total_traits,
            "gbif_matched": matched,
            "units": {"body_mass": "g (as published)", "diet_percent": "% of diet (only >0 recorded; omission = 0 in source)"},
            "notes": "Long-form TraitObservations grouped per species. Certainty/specimen-level codes preserved raw as published (read EltonTraits metadata for meanings; SpecLevel>1 rows are imputed from higher taxa -- value is NOT a species measurement). GBIF keys joined by exact canonical name against data/species-full/animalia.tsv.xz; unmatched species (taxonomy drift since 2014) keep gbif_key null. TRY/PanTHERIA ingestion is a later phase (TRY requires registration).",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} species, {total_traits} trait observations, GBIF-matched {matched} ({matched/len(entries):.1%})")
    ostrich = next(e for e in entries if e["scientific_name"] == "Struthio camelus")
    print("ostrich body_mass:", [t for t in ostrich["traits"] if t["trait_id"] == "body_mass"], "gbif:", ostrich["gbif_key"])


if __name__ == "__main__":
    main()
