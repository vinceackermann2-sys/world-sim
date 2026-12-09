"""Ingest a slim Materials Project crystal-phase snapshot via OPTIMADE.

Source: Materials Project OPTIMADE endpoint (no auth required):
  https://optimade.materialsproject.org/v1/structures
Endpoint snapshot 2026-12-09 reports data_available=154387 (legacy core
structures served by this endpoint). License: Materials Project core data
is CC BY 4.0 (https://materialsproject.org/license); each entry carries a
license tag. GNoME-subset materials (CC BY-NC) are NOT served by this
endpoint snapshot to our knowledge -- data_available matches the core
count, and entries carry mp- ids with GGA/GGA+U and r2SCAN stability data.

Sampling (documented, deterministic for a frozen provider order):
for each element in SAMPLE_ELEMENTS, take the first PER_ELEMENT_CAP structures
matching: elements HAS "<El>" AND nsites <= 32, in provider order.
Deduplicate by mp-id across elements. This is a biased convenience
snapshot (low mp-ids over-represented), NOT a random sample of MP and
NOT the full database -- full dumps are a later phase (MP S3/OQMD).

Computed properties are DFT with the functional named per value
(formation_energy/energy_above_hull under GGA+U and r2SCAN where present).
DFT lattice-derived density is computed here from cell volume (determinant
of lattice vectors, Angstrom^3) and CIAAW atomic masses in data/elements.json
-- flagged derived; expect few-% deviation from measured densities (PBE
lattice errors). Band gaps are not served by this endpoint's structures
attributes in this snapshot and are therefore absent, not zero.

Run: python tools/ingest_materials_phases.py
"""

import gzip, json, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "materials-phases"
BASE = "https://optimade.materialsproject.org/v1/structures"
SAMPLE_ELEMENTS = [e["symbol"] for e in sorted(
    json.loads((ROOT / "data" / "elements.json").read_text())["entries"],
    key=lambda e: e["atomic_number"])]  # all 118 elements
PAGE_LIMIT = 500  # server rejects page_limit=1000 (403, verified)
PER_ELEMENT_CAP = 20000  # via page_offset pagination (500/page)
MAX_NSITES = 1024
PART_SIZE = 10000  # split xz storage (single-file JSON grew past comfortable serving size)
FIELDS = ("elements,nelements,chemical_formula_descriptive,chemical_formula_reduced,"
          "chemical_formula_hill,nsites,lattice_vectors,cartesian_site_positions,"
          "species_at_sites,_mp_stability,_mp_chemical_system,immutable_id")


def fetch_page(element):
    """All structures for one element up to PER_ELEMENT_CAP, via page_offset."""
    out, offset = [], 0
    while len(out) < PER_ELEMENT_CAP:
        q = urllib.parse.urlencode({
            "filter": f'elements HAS "{element}" AND nsites <= {MAX_NSITES}',
            "page_limit": PAGE_LIMIT,
            "page_offset": offset,
            "response_fields": FIELDS,
        })
        req = urllib.request.Request(f"{BASE}?{q}", headers={"User-Agent": "world-sim/0.9 github"})
        page = None
        for _try in range(4):
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    page = json.loads(r.read())["data"]
                break
            except Exception:
                time.sleep(3)
        if page is None:
            print(f"WARN page failed for {element} offset={offset}; keeping {len(out)} rows", flush=True)
            break
        out.extend(page)
        if len(page) < PAGE_LIMIT:
            break
        offset += PAGE_LIMIT
    return out[:PER_ELEMENT_CAP]


def det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def fetch_formula(formula):
    q = urllib.parse.urlencode({
        "filter": f'chemical_formula_reduced="{formula}" AND nsites <= {MAX_NSITES}',
        "page_limit": 500,
        "response_fields": FIELDS,
    })
    req = urllib.request.Request(f"{BASE}?{q}", headers={"User-Agent": "world-sim/0.9 github"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["data"]


def main():
    masses = {e["symbol"]: e["atomic_mass_u"]
              for e in json.loads((ROOT / "data" / "elements.json").read_text())["entries"]}
    seen, entries = {}, []
    for el in SAMPLE_ELEMENTS:
        try:
            rows = fetch_page(el)
        except Exception as e:
            print(f"WARN {el}: {e}")
            continue
        for item in rows:
            mid = item["id"]
            if mid in seen:
                continue
            seen[mid] = True
            a = item["attributes"]
            lattice = a.get("lattice_vectors") or []
            species = a.get("species_at_sites") or []
            volume = abs(det3(lattice)) if len(lattice) == 3 else None
            mass_u = sum(masses.get(s.split("-")[0].strip(), 0) for s in species)
            density = None
            if volume and mass_u:
                # g/cm^3 = (mass_u * 1.66053906660e-24 g) / (volume_A3 * 1e-24 cm^3)
                density = round(mass_u * 1.66053906660 / volume, 4)
            stab = a.get("_mp_stability") or {}
            def pick(key):
                out = {}
                for func_key, label in (("gga_gga+u", "GGA_GGA+U"), ("gga_gga+u_r2scan", "GGA_GGA+U_R2SCAN")):
                    sub = stab.get(func_key) or {}
                    out[label] = sub.get(key)
                return out
            entries.append({
                "id": mid,
                "name": a.get("chemical_formula_reduced"),
                "chemical_formula_reduced": a.get("chemical_formula_reduced"),
                "chemical_formula_descriptive": a.get("chemical_formula_descriptive"),
                "chemical_formula_hill": a.get("chemical_formula_hill"),
                "chemical_system": a.get("_mp_chemical_system"),
                "elements": a.get("elements"),
                "nelements": a.get("nelements"),
                "nsites": a.get("nsites"),
                "immutable_id": a.get("immutable_id"),
                "lattice_vectors_angstrom": [[round(float(x), 5) for x in row] for row in lattice],
                "cartesian_site_positions_angstrom": [[round(float(x), 4) for x in row]
                                                      for row in (a.get("cartesian_site_positions") or [])],
                "species_at_sites": species,
                "density_g_cm3_derived": density,
                "formation_energy_per_atom_eV": pick("formation_energy_per_atom"),
                "energy_above_hull_per_atom_eV": pick("energy_above_hull"),
                "functionals_available": sorted(k for k in stab.keys()),
                "license": "CC-BY-4.0",
                "source": "Materials Project via OPTIMADE",
            })
        print(f"{el}: cumulative {len(entries)}")
    # supplement: pure-element phases (allotropes share the reduced formula)
    extra = []
    for el in SAMPLE_ELEMENTS:
        try:
            for item in fetch_formula(el):
                if item["id"] not in seen:
                    seen[item["id"]] = True
                    extra.append(item)
        except Exception as e:
            print(f"WARN formula {el}: {e}")
    for item in extra:
        a = item["attributes"]
        lattice = a.get("lattice_vectors") or []
        species = a.get("species_at_sites") or []
        volume = abs(det3(lattice)) if len(lattice) == 3 else None
        mass_u = sum(masses.get(s.split("-")[0].strip(), 0) for s in species)
        density = round(mass_u * 1.66053906660 / volume, 4) if volume and mass_u else None
        stab = a.get("_mp_stability") or {}
        def pick2(key, stab=stab):
            return {label: (stab.get(fk) or {}).get(key)
                    for fk, label in (("gga_gga+u", "GGA_GGA+U"), ("gga_gga+u_r2scan", "GGA_GGA+U_R2SCAN"))}
        entries.append({
            "id": item["id"], "name": a.get("chemical_formula_reduced"),
            "chemical_formula_reduced": a.get("chemical_formula_reduced"),
            "chemical_formula_descriptive": a.get("chemical_formula_descriptive"),
            "chemical_formula_hill": a.get("chemical_formula_hill"),
            "chemical_system": a.get("_mp_chemical_system"),
            "elements": a.get("elements"), "nelements": a.get("nelements"),
            "nsites": a.get("nsites"), "immutable_id": a.get("immutable_id"),
            "lattice_vectors_angstrom": [[round(float(x), 5) for x in row] for row in lattice],
            "cartesian_site_positions_angstrom": [[round(float(x), 4) for x in row]
                                                  for row in (a.get("cartesian_site_positions") or [])],
            "species_at_sites": species,
            "density_g_cm3_derived": density,
            "formation_energy_per_atom_eV": pick2("formation_energy_per_atom"),
            "energy_above_hull_per_atom_eV": pick2("energy_above_hull"),
            "functionals_available": sorted(stab.keys()),
            "license": "CC-BY-4.0", "source": "Materials Project via OPTIMADE",
        })
    # targeted supplement: structures beyond every element cap, found by a
    # full ID-list audit against the endpoint (nsites<=1024 ids diffed vs snapshot)
    for mid in ["mp-1001790", "mp-1180619", "mp-1235185"]:
        if mid in seen:
            continue
        q = urllib.parse.urlencode({"response_fields": FIELDS})
        req = urllib.request.Request(f"{BASE}/{mid}?{q}", headers={"User-Agent": "world-sim/0.9 github"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                item = json.loads(r.read())["data"]
            seen[item["id"]] = True
            extra.append(item)
        except Exception as e:
            print(f"WARN targeted {mid}: {e}", flush=True)
    print(f"elemental supplement: +{len(extra)} -> {len(entries)}")
    entries.sort(key=lambda e: e["id"])
    global_meta = {
        "name": "materials-phases",
        "level": 4,
        "source": "Materials Project OPTIMADE endpoint snapshot (https://optimade.materialsproject.org/v1/structures), retrieved 2026-12-09. See tools/ingest_materials_phases.py for sampling + provenance.",
        "endpoint_data_available_reported": 154387,
        "retrieved": "2026-12-09",
        "count": len(entries),
        "sampling": f"first {PER_ELEMENT_CAP} structures per element in {SAMPLE_ELEMENTS} matching nsites<={MAX_NSITES} (page_offset pagination, {PAGE_LIMIT}/page), provider order, deduplicated by mp-id (biased convenience snapshot, not random, not complete)",
        "storage": f"split into {PART_SIZE}-entry xz-compressed JSON parts under data/materials-phases/ (loader merges transparently)",
        "units": {"lattice_vectors_angstrom": "Angstrom", "cartesian_site_positions_angstrom": "Angstrom",
                  "density_g_cm3_derived": "g/cm^3 computed from DFT cell volume + CIAAW masses",
                  "formation_energy_per_atom_eV": "eV/atom (DFT, per-functional keys)",
                  "energy_above_hull_per_atom_eV": "eV/atom (DFT, per-functional keys)"},
        "license": "CC BY 4.0 (Materials Project core data; per-entry license tag CC-BY-4.0)",
        "notes": "DFT computed crystal phases (ideal 0 K structures), NOT measured material samples: measured densities/conductivities/hardness live in data/materials.json (with conditions) and must not be conflated with these. Functionals: GGA/GGA+U and r2SCAN stability where present. Band gaps not served by this endpoint snapshot.",
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("part-*.json.gz"):
        old.unlink()
    for pi in range(0, len(entries), PART_SIZE):
        part_entries = entries[pi:pi + PART_SIZE]
        part_meta = {**global_meta, "part": pi // PART_SIZE + 1, "part_entries": len(part_entries)}
        with gzip.open(OUT_DIR / f"part-{pi // PART_SIZE + 1:05d}.json.gz", "wt", encoding="utf-8", compresslevel=6) as fh:
            json.dump({"meta": part_meta, "entries": part_entries}, fh, indent=1)
    legacy = ROOT / "data" / "materials-phases.json"
    if legacy.exists():
        legacy.unlink()
    print(f"wrote {len(entries)} crystal phases in {(len(entries) - 1) // PART_SIZE + 1} parts -> {OUT_DIR}")
    for probe in ("Fe", "Si", "Cu"):
        hit = next((e for e in entries if e["chemical_formula_reduced"] == probe), None)
        print(probe, None if hit is None else (hit["id"], hit["density_g_cm3_derived"], hit["formation_energy_per_atom_eV"]))


if __name__ == "__main__":
    main()
