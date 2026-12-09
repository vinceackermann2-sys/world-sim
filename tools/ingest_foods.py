"""Ingest USDA FoodData Central Foundation Foods into data/foods.json.

Pinned source: FoodData_Central_foundation_food_csv_2026-10-29.zip
https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_foundation_food_csv_2026-10-29.zip
Foundation Foods = analytically determined values for commodity / minimally
processed foods (424 records in this release). Amounts are per 100 g edible
portion. Each nutrient record preserves USDA derivation info:
  derivation_id 1  -> code "A",  "Analytical"                          (verified via FDC API 2026-12-09)
  derivation_id 49 -> code "NC", "Calculated"                         (verified via FDC API 2026-12-09)
  derivation_id 4  -> code "AS", "Summed"                             (FDC food_nutrient_derivation
                      table in the pinned SR Legacy bulk file; same FDC id space)
Blank derivation_id stays null. An assumed-zero value (amount 0 with a
calculation/imputation derivation) is data, not a measurement -- the
derivation fields travel with every amount so consumers can tell.

SR Legacy (7,793 frozen records) is a separate pinned ingestion (Phase 3).

Run: python tools/ingest_foods.py
"""

import csv, io, json, urllib.request, zipfile
from pathlib import Path

URL = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_foundation_food_csv_2026-10-29.zip"
OUT = Path(__file__).resolve().parent.parent / "data" / "foods.json"
DERIVATION_MAP = {
    1: ("A", "Analytical"),
    4: ("AS", "Summed"),  # per FDC food_nutrient_derivation table in SR Legacy bulk file
    49: ("NC", "Calculated"),
}
CORE_NUTRIENTS = {  # nutrient_nbr -> per_100g friendly key
    "208": "energy_kcal", "255": "water_g", "203": "protein_g", "204": "fat_g",
    "205": "carbohydrate_g", "291": "fibre_g", "269": "sugars_g",
    "301": "calcium_mg", "303": "iron_mg", "304": "magnesium_mg", "305": "phosphorus_mg",
    "306": "potassium_mg", "307": "sodium_mg", "309": "zinc_mg", "312": "copper_mg",
    "315": "manganese_mg", "317": "selenium_ug", "401": "vitamin_c_mg", "404": "thiamin_mg",
    "405": "riboflavin_mg", "406": "niacin_mg", "415": "vitamin_b6_mg", "417": "folate_ug",
    "418": "vitamin_b12_ug", "320": "vitamin_a_ug_rae", "323": "vitamin_e_mg",
    "414": "vitamin_d_ug", "601": "cholesterol_mg",
}


def fnum(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _zip_complete(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = z.namelist()
        return any(n.endswith("/food.csv") for n in names) and z.testzip() is None
    except Exception:
        return False


def download_bytes(url):
    """Validated download with fresh retries: USDA's server truncates
    chunked responses intermittently, so each attempt must pass a full
    ZIP CRC/member validation before being accepted."""
    best = b""
    for _attempt in range(10):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "world-sim/0.8 github", "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=300) as r:
                data = r.read()
        except Exception:
            continue
        if len(data) > len(best):
            best = data
        if _zip_complete(data):
            return data
    raise RuntimeError(f"download incomplete after retries: {len(best)} bytes")


def main():
    raw = download_bytes(URL)
    z = zipfile.ZipFile(io.BytesIO(raw))
    base = [n for n in z.namelist() if n.endswith("food.csv")][0].rsplit("/", 1)[0] + "/"

    def rows(name):
        return list(csv.DictReader(io.StringIO(z.read(base + name).decode("utf-8", "ignore"))))

    foundation_ids = {r["fdc_id"] for r in rows("foundation_food.csv")}
    categories = {r["id"]: r["description"] for r in rows("food_category.csv")}
    foods = {r["fdc_id"]: r for r in rows("food.csv") if r["fdc_id"] in foundation_ids}
    nutrients_by_id = {r["id"]: r for r in rows("nutrient.csv")}
    fn_rows = [r for r in rows("food_nutrient.csv") if r["fdc_id"] in foundation_ids]

    by_food = {}
    skipped_blank = 0
    for r in fn_rows:
        amount = fnum(r["amount"])
        if amount is None:
            skipped_blank += 1
            continue
        by_food.setdefault(r["fdc_id"], []).append(r)

    entries = []
    for fid in sorted(foundation_ids, key=lambda x: int(x)):
        food = foods[fid]
        nutrient_records = []
        per_100g = {}
        for r in sorted(by_food.get(fid, []),
                        key=lambda r: float(nutrients_by_id.get(r["nutrient_id"], {}).get("rank") or 9999)):
            meta = nutrients_by_id.get(r["nutrient_id"], {})
            did = int(r["derivation_id"]) if (r.get("derivation_id") or "").strip() else None
            code, desc = DERIVATION_MAP.get(did, (None, None))
            rec = {
                "nutrient_id": int(r["nutrient_id"]),
                "number": meta.get("nutrient_nbr"),
                "name": meta.get("name"),
                "unit": meta.get("unit_name"),
                "amount_per_100g": fnum(r["amount"]),
                "derivation_id": did,
                "derivation_code": code,
                "derivation_description": desc,
                "data_points": int(float(r["data_points"])) if fnum(r.get("data_points")) is not None else None,
                "min": fnum(r.get("min")), "max": fnum(r.get("max")), "median": fnum(r.get("median")),
            }
            nutrient_records.append(rec)
            key = CORE_NUTRIENTS.get(str(meta.get("nutrient_nbr")))
            if key:
                per_100g[key] = rec["amount_per_100g"]
        if "energy_kcal" not in per_100g:
            # Foundation records carry Atwater energy (957 general / 958 specific), not 208
            for rec in nutrient_records:
                if str(rec["number"]) in ("957", "958"):
                    per_100g["energy_kcal"] = rec["amount_per_100g"]
                    break
        entries.append({
            "id": f"fdc_{fid}",
            "name": food["description"],
            "fdc_id": int(fid),
            "data_type": food["data_type"],
            "food_category": categories.get(food["food_category_id"]),
            "publication_date": food.get("publication_date"),
            "per_100g": per_100g,
            "nutrients": nutrient_records,
        })

    doc = {
        "meta": {
            "name": "foods",
            "level": 6,
            "source": "USDA FoodData Central Foundation Foods, bulk CSV release 2026-10-29 (pinned file; see tools/ingest_foods.py).",
            "source_url": URL,
            "retrieved": "2026-12-09",
            "count": len(entries),
            "nutrient_records": sum(len(e["nutrients"]) for e in entries),
            "skipped_blank_amounts": skipped_blank,
            "units": {"nutrients.amount_per_100g": "per 100 g edible portion, unit per nutrient record",
                      "per_100g": "core nutrients only; see nutrients[] for the full record with units"},
            "notes": "BASE ingredients only (raw/minimally processed commodities). Derivation codes verified via FDC API 2026-12-09: id 1 = A Analytical, id 49 = NC Calculated; id 4 and blank preserved numeric/unmapped (never guessed). min/max/median/data_points preserved where USDA published them. SR Legacy not yet ingested.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} Foundation foods, {doc['meta']['nutrient_records']} nutrient records ({skipped_blank} blank amounts skipped)")
    sp = next(e for e in entries if e["id"] == "fdc_2346404")
    print("sweet potato:", sp["name"], "| per_100g core:", sp["per_100g"])
    codes = {}
    for e in entries:
        for n in e["nutrients"]:
            codes[n["derivation_code"]] = codes.get(n["derivation_code"], 0) + 1
    print("derivation_code distribution:", codes)


if __name__ == "__main__":
    main()
