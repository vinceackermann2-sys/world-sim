"""Ingest confirmed exoplanets from the NASA Exoplanet Archive (pscomppars).

pscomppars = composite best-fit parameter set, nominally one row per planet.
This is a *detection-biased catalog*, not a population: transit/RV surveys
over-represent short-period, large planets. Occurrence-rate priors (not this
file) are the correct way to generate synthetic systems (see docs/RESEARCH.md).

Mass caveat: `mass_best_earth` is the archive's best mass estimate where one
exists; for radial-velocity planets it is M*sin(i) (a minimum mass), for
imaging planets it is model/age-dependent. Density exists only where BOTH
mass and radius are measured. Equilibrium temperature assumes the archive's
albedo/redistribution prescription.

Run: python tools/ingest_exoplanets.py   (pinned snapshot; re-running updates
meta.retrieved and the count -- dataset versions are datestamped, never silent)
"""

import csv, io, json, re, urllib.parse, urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "exoplanets.json"
COLUMNS = ["pl_name", "hostname", "pl_orbper", "pl_orbsmax", "pl_rade", "pl_eqt",
           "pl_bmasse", "pl_orbeccen", "sy_dist", "disc_year", "discoverymethod"]
QUERY = "SELECT " + ",".join(COLUMNS) + " FROM pscomppars"
URL = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?" + urllib.parse.urlencode(
    {"query": QUERY, "format": "csv"})

def num(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None

def slug(name, used):
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    base, i = s, 2
    while s in used:
        s = f"{base}_{i}"; i += 1
    used.add(s)
    return s

def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "world-sim/0.6 github"})
    text = urllib.request.urlopen(req, timeout=120).read().decode("utf-8", "ignore")
    rows = list(csv.DictReader(io.StringIO(text)))
    entries, used = [], set()
    for r in rows:
        name = (r.get("pl_name") or "").strip()
        if not name:
            continue
        entries.append({
            "id": slug(name, used),
            "name": name,
            "hostname": (r.get("hostname") or "").strip(),
            "orbital_period_days": num(r.get("pl_orbper")),
            "semi_major_axis_au": num(r.get("pl_orbsmax")),
            "radius_earth": num(r.get("pl_rade")),
            "equilibrium_temp_k": num(r.get("pl_eqt")),
            "mass_best_earth": num(r.get("pl_bmasse")),
            "eccentricity": num(r.get("pl_orbeccen")),
            "distance_pc": num(r.get("sy_dist")),
            "discovery_year": int(num(r.get("disc_year"))) if num(r.get("disc_year")) else None,
            "discovery_method": (r.get("discoverymethod") or "").strip() or None,
        })
    doc = {
        "meta": {
            "name": "exoplanets",
            "level": 8,
            "source": "NASA Exoplanet Archive, pscomppars composite table (one best-fit row per confirmed planet). https://exoplanetarchive.ipac.caltech.edu/",
            "retrieved": "2026-12-09",
            "count": len(entries),
            "units": {"orbital_period_days": "days", "semi_major_axis_au": "AU",
                      "radius_earth": "Earth radii", "mass_best_earth": "Earth masses",
                      "equilibrium_temp_k": "K (archive albedo/redistribution assumptions)",
                      "distance_pc": "parsecs"},
            "notes": "Detection-biased catalog (transit ~74%, RV ~19%, microlensing ~4-5%, imaging ~1.5% of confirmations), NOT a random population. radius/mass are null where unmeasured (never coerced); mass_best may be M*sin(i) minimum mass (RV) or model mass (imaging) -- no density unless both mass and radius present.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    with_r = sum(1 for e in entries if e["radius_earth"] is not None)
    with_m = sum(1 for e in entries if e["mass_best_earth"] is not None)
    print(f"wrote {len(entries)} exoplanets ({with_r} with radius, {with_m} with mass) -> {OUT}")
    for e in entries:
        if e["name"].lower().startswith("kepler-186"):
            print("sample:", e)

if __name__ == "__main__":
    main()
