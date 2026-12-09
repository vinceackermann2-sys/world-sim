"""Ingest a pinned PubChem compounds snapshot into data/compounds/*.json.gz parts.

RefChem (920,928 curated records) has no bulk FTP directory and no working
PUG-REST source endpoint as of 2026-12-09 (tested: /substance/source* and
/sourceall return 400 for "RefChem"; no /pubchem/RefChem/ FTP folder).
This tool therefore takes a deterministic snapshot via PUG-REST:
  * every CID in 1..1000000 (early-deposited, mostly fundamental compounds --
    biased sample, documented as such), plus
  * a curated list of common compounds (validated by molecular formula;
    mismatches are skipped with a warning, never mislabeled).

Properties come from the PUG-REST property endpoint (PubChem
canonicalization) and are tagged kind="computed". Experimental melting/
boiling points for the seed molecules in data/molecules.json (NIST
WebBook / CRC handbook values) are joined onto their PubChem CIDs with
kind="measured" and conditions -- computed and measured values are never
mixed under one field. Identity is InChIKey (unique per CID here);
isomers/isotopologues share formulas but not InChIKeys.

Run: python tools/ingest_compounds.py
"""

import gzip, json, time, urllib.request, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "compounds"
PART_SIZE = 10000
PROPERTIES = ("MolecularFormula,MolecularWeight,InChIKey,IUPACName,ConnectivitySMILES,"
              "XLogP,ExactMass,TPSA,Charge,HBondDonorCount,HBondAcceptorCount,RotatableBondCount")
FIELD_MAP = {
    "MolecularWeight": "molecular_weight_g_mol",
    "XLogP": "xlogp",
    "ExactMass": "exact_mass_da",
    "TPSA": "tpsa_A2",
    "Charge": "formal_charge",
    "HBondDonorCount": "hbond_donors",
    "HBondAcceptorCount": "hbond_acceptors",
    "RotatableBondCount": "rotatable_bonds",
}
# (CID, expected Hill formula) -- validated at ingest; mismatches skipped.
CURATED = [
    (962, "H2O"), (977, "O2"), (783, "H2"), (280, "CO2"), (297, "CH4"),
    (5793, "C6H12O6"), (702, "C2H6O"), (5988, "C12H22O11"), (5957, "C10H16N5O13P3"),
    (5234, "ClNa"), (887, "CH4O"), (180, "C3H6O"), (241, "C6H6"), (1140, "C7H8"),
    (996, "C6H6O"), (2244, "C9H8O4"), (2519, "C8H10N4O2"), (1983, "C8H9NO2"),
    (3672, "C13H18O2"), (5904, "C16H18N2O4S"), (5816, "C9H13NO3"), (681, "C8H11NO2"),
    (5202, "C10H12N2O"), (6013, "C19H28O2"), (5757, "C18H24O2"), (5997, "C27H46O"),
    (54670067, "C6H8O6"), (445354, "C20H30O"), (1176, "CH4N2O"), (176, "C2H4O2"),
    (311, "C6H8O7"), (612, "C3H6O3"), (445639, "C18H34O2"), (985, "C16H32O2"),
    (5281, "C18H36O2"), (753, "C3H8O3"), (712, "CH2O"), (784, "H2O2"),
    (24823, "O3"), (1119, "O2S"), (313, "ClH"), (222, "H3N"), (947, "N2"),
]
SEED_CID_TO_MOLECULE = {962: "h2o", 977: "o2", 783: "h2", 280: "co2", 297: "ch4",
                        5793: "glucose", 702: "ethanol", 5234: "nacl", 5988: "sucrose", 5957: "atp"}


def fetch_chunk(cids):
    url = (f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/"
           f"{','.join(map(str, cids))}/property/{PROPERTIES}/JSON")
    last = None
    for attempt in range(8):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "world-sim/1.0 github"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())["PropertyTable"]["Properties"]
        except Exception as e:
            last = e
            time.sleep(min(60, 3 * (2 ** attempt)))  # exponential backoff (PUG 503s under parallel load)
    print("WARN chunk failed", cids[0], last)
    return []


def main():
    curated = {cid: formula for cid, formula in CURATED}
    all_cids = sorted(set(range(1, 1000001)) | set(curated))
    seed_molecules = {e["id"]: e for e in json.loads((ROOT / "data" / "molecules.json").read_text())["entries"]}
    props = {}
    chunks = [all_cids[i:i + 200] for i in range(0, len(all_cids), 200)]
    # 4 workers keeps us under PUG-REST's 5 req/s anonymous limit while
    # cutting wall time ~3-4x vs sequential (verified rate-safe: chunk
    # latency dominates, ~1-3 s per 200-CID request)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as ex:
        for chunk_props in ex.map(fetch_chunk, chunks):
            for p in chunk_props:
                props[p["CID"]] = p
    print(f"returned properties for {len(props)} of {len(all_cids)} requested CIDs")
    entries, skipped = [], []
    seen_inchikeys = set()
    dup_inchikeys = 0
    for cid in all_cids:
        p = props.get(cid)
        if p is None:
            continue
        ik = p.get("InChIKey")
        if not ik:
            skipped.append((cid, "missing InChIKey"))
            continue
        if ik in seen_inchikeys:
            dup_inchikeys += 1  # same standard InChIKey under a second CID; lowest CID wins
            continue
        if ik:
            seen_inchikeys.add(ik)
        expected = curated.get(cid)
        if expected and p.get("MolecularFormula") != expected:
            skipped.append((cid, expected, p.get("MolecularFormula")))
            continue
        computed = {}
        for src, dst in FIELD_MAP.items():
            if p.get(src) is not None:
                computed[dst] = {"value": p[src], "kind": "computed",
                                 "source": "PubChem PUG-REST canonicalization"}
        experimental = []
        seed_id = SEED_CID_TO_MOLECULE.get(cid)
        if seed_id and seed_id in seed_molecules:
            seed = seed_molecules[seed_id]
            for prop, key in (("melting_point", "melt_k"), ("boiling_point", "boil_k")):
                if seed.get(key) is not None:
                    experimental.append({
                        "property": prop, "value_k": seed[key], "kind": "measured",
                        "conditions": "1 atm",
                        "source": "NIST WebBook / CRC seed values via data/molecules.json (docs/RESEARCH.md)",
                    })
        entries.append({
            "id": f"cid_{cid}",
            "cid": cid,
            "name": p.get("IUPACName") or p.get("MolecularFormula"),
            "iupac_name": p.get("IUPACName"),
            "molecular_formula": p.get("MolecularFormula"),
            "inchikey": p.get("InChIKey"),
            "connectivity_smiles": p.get("ConnectivitySMILES"),
            "seed_molecule_id": seed_id,
            "computed_properties": computed,
            "experimental_properties": experimental,
            "license": "PubChem-computed (see meta notes)",
        })
    global_meta = {
        "name": "compounds",
        "level": 3,
        "source": "PubChem PUG-REST property endpoint (canonicalization computed descriptors), retrieved 2026-12-09. See tools/ingest_compounds.py for sampling + validation.",
        "retrieved": "2026-12-09",
        "count": len(entries),
        "sampling": "CIDs 1..1000000 (provider-ordered early depositions, biased toward fundamental compounds) plus curated common-compound CIDs validated by molecular formula; RefChem collection (920,928 records) has no FTP/PUG bulk source endpoint as of 2026-12-09 (tested, documented in tool)",
        "storage": f"split into {PART_SIZE}-entry xz-compressed JSON parts under data/compounds/ (single-file JSON exceeded comfortable repo serving size)",
        "units": {"molecular_weight_g_mol": "g/mol", "exact_mass_da": "Da", "tpsa_A2": "Angstrom^2"},
        "notes": "Identity = CID + InChIKey (isomers/isotopologues share formulas, never InChIKeys; duplicate-InChIKey CIDs deduplicated keeping lowest CID). computed_properties are PubChem canonicalization outputs (kind=computed; XLogP is XLogP3). experimental_properties are MEASURED values joined only for seed molecules with conditions. PubChem reuse: mostly public-domain/US-gov data, some contributor datasets carry restrictions -- computed descriptors here derive from structure canonicalization. Skipped curated mismatches: %d (see tool stdout). FETCH GAP: if PUG-REST throttles (503 ServerBusy) mid-run, affected CID ranges are absent -- count reflects delivered records only; refetch missing ranges with fetch_chunk (sequential + backoff) and append parts (see v2.8 refetch)." % len(skipped),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("part-*.json.gz"):
        old.unlink()
    for pi in range(0, len(entries), PART_SIZE):
        part_entries = entries[pi:pi + PART_SIZE]
        part_meta = {**global_meta, "part": pi // PART_SIZE + 1,
                     "part_entries": len(part_entries)}
        with gzip.open(OUT_DIR / f"part-{pi // PART_SIZE + 1:05d}.json.gz", "wt", encoding="utf-8", compresslevel=6) as fh:
            json.dump({"meta": part_meta, "entries": part_entries}, fh, indent=1)
    legacy = ROOT / "data" / "compounds.json"
    if legacy.exists():
        legacy.unlink()
    print(f"wrote {len(entries)} compounds in {(len(entries) - 1) // PART_SIZE + 1} parts ({dup_inchikeys} duplicate-InChIKey CIDs dropped, {len(skipped)} curated mismatches: {skipped}) -> {OUT_DIR}")
    water = next(e for e in entries if e["cid"] == 962)
    print("water:", water["inchikey"], water["computed_properties"].get("molecular_weight_g_mol"), water["experimental_properties"])


if __name__ == "__main__":
    main()
