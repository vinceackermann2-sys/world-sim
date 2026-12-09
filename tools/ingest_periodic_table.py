"""Ingest the periodic table into data/elements.json.

Source dataset: Bowserinator/Periodic-Table-JSON (which itself compiles
Wikipedia/RSC values). This is a SEED ingestion, not the final authority:
canonical values are IUPAC names/symbols and CIAAW standard atomic
weights (see docs/RESEARCH.md). The filter keeps only confirmed elements
1..118 (the source file also contains hypothetical element 119).

Run:  python tools/ingest_periodic_table.py
"""

import json
import urllib.request
from pathlib import Path

SOURCE_URL = "https://raw.githubusercontent.com/Bowserinator/Periodic-Table-JSON/master/PeriodicTableJSON.json"
OUT = Path(__file__).resolve().parent.parent / "data" / "elements.json"

KEEP = [
    "id", "name", "atomic_number", "symbol", "category", "period", "group", "block",
    "atomic_mass_u", "density_g_cm3", "melt_k", "boil_k", "phase_std",
    "electronegativity_pauling", "electron_configuration_semantic", "shells",
]

# CIAAW Standard Atomic Weights 2024 regimes (Prohaska et al. 2022; 2024 Gd/Lu/Zr rev.):
# 14 elements have only an INTERVAL standard atomic weight (natural variation
# exceeds measurement uncertainty); 34 have NO standard atomic weight (for these
# tables print [A], the mass number of the longest-lived isotope); 70 have a single value.
SAW_INTERVAL = {"H", "Li", "B", "C", "N", "O", "Mg", "Si", "S", "Cl", "Ar", "Br", "Tl", "Pb"}
SAW_NONE = {
    "Tc", "Pm", "Po", "At", "Rn", "Fr", "Ra", "Ac", "Np", "Pu", "Am", "Cm", "Bk", "Cf",
    "Es", "Fm", "Md", "No", "Lr", "Rf", "Db", "Sg", "Bh", "Hs", "Mt", "Ds", "Rg", "Cn",
    "Nh", "Fl", "Mc", "Lv", "Ts", "Og",
}


def main() -> None:
    raw = json.loads(urllib.request.urlopen(SOURCE_URL, timeout=30).read())
    entries = []
    for e in raw["elements"]:
        number = e.get("number")
        if not isinstance(number, int) or not (1 <= number <= 118):
            continue
        entries.append(
            {
                "id": e["symbol"].lower(),
                "name": e["name"],
                "atomic_number": number,
                "symbol": e["symbol"],
                "saw_kind": (
                    "interval" if e["symbol"] in SAW_INTERVAL
                    else "none" if e["symbol"] in SAW_NONE
                    else "single"
                ),
                "category": e.get("category"),
                "period": e.get("period"),
                "group": e.get("group"),
                "block": e.get("block"),
                "atomic_mass_u": e.get("atomic_mass"),
                "density_g_cm3": e.get("density_g_cm3", e.get("density")),
                "melt_k": e.get("melt"),
                "boil_k": e.get("boil"),
                "phase_std": e.get("phase"),
                "electronegativity_pauling": e.get("electronegativity_pauling"),
                "electron_configuration_semantic": e.get("electron_configuration_semantic"),
                "shells": e.get("shells"),
            }
        )
    entries.sort(key=lambda x: x["atomic_number"])
    assert len(entries) == 118, f"expected 118 elements, got {len(entries)}"
    assert [e["atomic_number"] for e in entries] == list(range(1, 119))

    doc = {
        "meta": {
            "name": "elements",
            "level": 2,
            "source": "Bowserinator/Periodic-Table-JSON seed ingestion (compiled from Wikipedia/RSC); canonical authority: IUPAC + CIAAW standard atomic weights. See docs/RESEARCH.md.",
            "source_url": SOURCE_URL,
            "units": {
                "atomic_mass_u": "u (standard atomic weight where defined; most-stable-isotope mass for elements without one)",
                "density_g_cm3": "g/cm^3",
                "melt_k": "K",
                "boil_k": "K",
            },
            "notes": "melt/boil/density are null where not measured (synthetic elements). atomic_mass_u semantics depend on saw_kind (CIAAW 2024): 'single' = standard atomic weight; 'interval' = a conventional/abridged value inside the CIAAW interval (the interval itself is ground truth, 14 elements); 'none' = representative longest-lived-isotope mass number, NOT a standard atomic weight (34 elements). Bandwidths/intervals are audited in Phase 2 ingestion from CIAAW tables.",
        },
        "entries": entries,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {len(entries)} elements -> {OUT}")


if __name__ == "__main__":
    main()
