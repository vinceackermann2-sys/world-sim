"""Ingest USDA SR Legacy foods (slim core-nutrient snapshot) -> data/foods-sr-legacy.json.

Pinned source: FoodData_Central_sr_legacy_food_csv_2018-04.zip (final SR Legacy
release, frozen April 2018; 7,793 foods, 644,125 nutrient records in source).
Full-nutrient JSON for 644k records would be ~90 MB, so this snapshot keeps a
documented core-nutrient set (CORE_NUTRIENTS) per 100 g with derivation codes;
the pinned source zip remains the full-fidelity record. Derivation codes are
read from the source's own food_nutrient_derivation.csv table (id->code).

Run: python tools/ingest_foods_sr_legacy.py
"""

import csv, io, json, sys, urllib.request, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_foods import download_bytes, CORE_NUTRIENTS  # validated download + core map

URL = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip"
OUT = Path(__file__).resolve().parent.parent / "data" / "foods-sr-legacy.json"

def fnum(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def main():
    raw = download_bytes(URL)
    z = zipfile.ZipFile(io.BytesIO(raw))
    base = [n for n in z.namelist() if n.endswith("sr_legacy_food.csv")][0].rsplit("/", 1)[0] + "/"

    def rows(name):
        return list(csv.DictReader(io.StringIO(z.read(base + name).decode("utf-8", "ignore"))))

    ndb = {r["fdc_id"]: r["NDB_number"] for r in rows("sr_legacy_food.csv")}
    categories = {r["id"]: r["description"] for r in rows("food_category.csv")}
    foods = {r["fdc_id"]: r for r in rows("food.csv") if r["fdc_id"] in ndb}
    nutrients_by_id = {r["id"]: r for r in rows("nutrient.csv")}
    derivation = {int(r["id"]): (r["code"], r["description"]) for r in rows("food_nutrient_derivation.csv")}
    core_by_nbr = {nbr: key for nbr, key in CORE_NUTRIENTS.items()}
    # extra core nutrients beyond Foundation mapping (same friendly-key scheme)
    core_by_nbr.update({"606": "saturated_fat_g", "645": "monounsaturated_fat_g",
                        "646": "polyunsaturated_fat_g", "605": "trans_fat_g",
                        "262": "caffeine_mg", "221": "alcohol_g", "268": "energy_kj"})

    per_food = {fid: {"per_100g": {}, "derivation_codes": {}, "total": 0} for fid in ndb}
    for r in rows("food_nutrient.csv"):
        bucket = per_food.get(r["fdc_id"])
        if bucket is None:
            continue
        bucket["total"] += 1
        meta = nutrients_by_id.get(r["nutrient_id"], {})
        key = core_by_nbr.get(str(meta.get("nutrient_nbr")))
        amount = fnum(r["amount"])
        if key and amount is not None:
            bucket["per_100g"][key] = amount
            did = int(r["derivation_id"]) if (r.get("derivation_id") or "").strip() else None
            bucket["derivation_codes"][key] = derivation.get(did, (None, None))[0]

    entries = []
    for fid in sorted(ndb, key=lambda x: int(x)):
        food = foods[fid]
        entries.append({
            "id": f"fdc_{fid}",
            "name": food["description"],
            "fdc_id": int(fid),
            "ndb_number": ndb[fid],
            "data_type": food["data_type"],
            "food_category": categories.get(food["food_category_id"]),
            "publication_date": food.get("publication_date"),
            "per_100g": per_food[fid]["per_100g"],
            "derivation_codes": per_food[fid]["derivation_codes"],
            "source_nutrient_count": per_food[fid]["total"],
            "source_dataset": "sr_legacy",
        })
    doc = {
        "meta": {
            "name": "foods-sr-legacy",
            "level": 6,
            "source": "USDA FoodData Central SR Legacy bulk CSV 2018-04 (final frozen release), pinned file; see tools/ingest_foods_sr_legacy.py.",
            "source_url": URL,
            "retrieved": "2026-12-09",
            "count": len(entries),
            "units": {"per_100g": "per 100 g edible portion; keys carry units (g, mg, ug, kcal, kJ)"},
            "notes": "Slim core-nutrient snapshot: per_100g holds the documented core set only; source_nutrient_count records the full per-food nutrient count in the pinned zip (644,125 records total). Derivation codes come from the source's food_nutrient_derivation.csv (e.g. A analytical, AS summed, Z assumed zero -- an assumed-zero code is NOT a measurement). Foundation (analytical, current) records live in data/foods.json; where both exist for the same food, Foundation supersedes SR Legacy.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} SR Legacy foods -> {OUT}")
    sp = next(e for e in entries if e["fdc_id"] == 168482)
    print("SR sweet potato 168482:", sp["name"], sp["per_100g"].get("water_g"), sp["per_100g"].get("protein_g"), sp["per_100g"].get("energy_kcal"))


if __name__ == "__main__":
    main()
