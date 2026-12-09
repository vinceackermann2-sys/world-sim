"""Ingest PanTHERIA 1.0 mammal traits into data/traits-pantheria.json.

Source: Jones et al. 2009, Ecology 90:2648 (Ecological Archives E090-184),
WR05 file (MSW05 taxonomy, 5,416 species rows):
  https://esapubs.org/archive/ecol/E090/184/PanTHERIA_1-0_WR05_Aug2008.txt
Missing values are coded -999 in the source and are EXCLUDED (never stored
as measurements). Column names encode trait group/variable/unit suffixes
(e.g. 5-1_AdultBodyMass_g, 25-1_WeaningAge_d, 26-1_GR_Area_km2); trait_id
preserves the published column name verbatim so category codes
(ActivityCycle, DietBreadth, ...) stay raw and unambiguous. The row-level
References column (PanTHERIA internal reference IDs) is preserved per species.

GBIF keys are joined by canonical name against data/species-full/animalia.tsv.xz
(reusing ingest_traits_elton.gbif_keys_for); unmatched species keep null.

Run: python tools/ingest_traits_pantheria.py
"""

import csv, io, json, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_traits_elton import gbif_keys_for, slug

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "traits-pantheria.json"
URL = "https://esapubs.org/archive/ecol/E090/184/PanTHERIA_1-0_WR05_Aug2008.txt"
UNITS = {"g": "g", "mm": "mm", "d": "d", "mLO2hr": "mL O2/hr", "km2": "km^2",
         "dd": "decimal degrees", "n/km2": "n/km^2"}


def fetch(url):
    last = None
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "world-sim/1.6 github"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
    raise last


def unit_of(col):
    suffix = col.rsplit("_", 1)[-1] if "_" in col else ""
    return UNITS.get(suffix)


def main():
    rows = list(csv.DictReader(io.StringIO(fetch(URL)), delimiter="\t"))
    keys = gbif_keys_for([r["MSW05_Binomial"] for r in rows])
    entries, used = [], set()
    total_traits = 0
    for r in rows:
        name = r["MSW05_Binomial"]
        traits = []
        for col, val in r.items():
            if col.startswith("MSW05_") or col == "References":
                continue
            try:
                v = float(val)
            except (TypeError, ValueError):
                continue
            if v == -999:
                continue
            traits.append({"trait_id": col, "value": v, "unit": unit_of(col),
                           "certainty": None, "source_ref": None})
        total_traits += len(traits)
        refs = [s.strip() for s in (r.get("References") or "").split(";") if s.strip()]
        entries.append({
            "id": slug(name, used),
            "scientific_name": name,
            "common_name": None,
            "family": r.get("MSW05_Family"),
            "order": r.get("MSW05_Order"),
            "genus": r.get("MSW05_Genus"),
            "species_epithet": r.get("MSW05_Species"),
            "source_dataset": "pantheria_wr05",
            "source_ids": {"references": refs},
            "gbif_key": keys.get(name),
            "traits": traits,
        })
    matched = sum(1 for e in entries if e["gbif_key"])
    doc = {
        "meta": {
            "name": "traits-pantheria",
            "level": 6,
            "source": "PanTHERIA 1.0 WR05 (Jones et al. 2009, Ecology 90:2648; Ecological Archives E090-184), retrieved 2026-12-09. See tools/ingest_traits_pantheria.py.",
            "retrieved": "2026-12-09",
            "count": len(entries),
            "trait_observations": total_traits,
            "gbif_matched": matched,
            "units": {"body_mass_columns": "g (suffix _g)", "length_columns": "mm (suffix _mm)",
                      "age/gestation_columns": "d (suffix _d) unless _m (months, MaxLongevity_m)",
                      "note": "trait_id preserves the published column name incl. unit suffix; unit field is parsed from that suffix where unambiguous"},
            "notes": "Missing source values (-999) excluded, never stored. Category-code traits (ActivityCycle, DietBreadth, HabitatBreadth, Terrestriality, TrophicLevel...) are raw published codes -- read PanTHERIA metadata for code meanings. Row References are PanTHERIA internal reference IDs preserved per species. GBIF keys joined by exact canonical name vs species-full animalia file; unmatched keep null.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} PanTHERIA species, {total_traits} trait observations, GBIF-matched {matched} ({matched/len(entries):.1%})")
    camel = next(e for e in entries if e["scientific_name"] == "Camelus dromedarius")
    bm = next(t for t in camel["traits"] if t["trait_id"].endswith("AdultBodyMass_g"))
    print("Camelus dromedarius adult body mass:", bm)


if __name__ == "__main__":
    main()
