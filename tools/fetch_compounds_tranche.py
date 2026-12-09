"""Append a CID-range tranche to the PubChem compounds split parts.

Streaming successor to the one-shot ingest_compounds.py: loads only the
present CID/InChIKey sets (not full entries), fetches missing CIDs in
200-record chunks with 4 parallel workers (PUG-REST <5 req/s), converts
results to entries incrementally and writes new part-*.json.gz files as
buffers fill -- memory stays bounded regardless of tranche size.
Updates part-00001 meta count at the end.

Usage: python tools/fetch_compounds_tranche.py [END_CID]   (default 2000000)
"""

import gzip, json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_compounds import CURATED, FIELD_MAP, SEED_CID_TO_MOLECULE, fetch_chunk

PARTS_DIR = ROOT / "data" / "compounds"
PART_SIZE = 10000


def load_present():
    cids, ikeys, meta0, nparts = set(), set(), None, 0
    for part in sorted(PARTS_DIR.glob("part-*.json.gz")):
        with gzip.open(part, "rt", encoding="utf-8") as fh:
            d = json.load(fh)
        if meta0 is None:
            meta0 = d["meta"]
        for e in d["entries"]:
            cids.add(e["cid"]); ikeys.add(e["inchikey"])
        nparts += 1
    return cids, ikeys, meta0, nparts


def build_entry(p, seed_molecules):
    cid = p["CID"]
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
                    "source": "NIST WebBook / CRC seed values via data/molecules.json (docs/RESEARCH.md)"})
    return {
        "id": f"cid_{cid}", "cid": cid,
        "name": p.get("IUPACName") or p.get("MolecularFormula"),
        "iupac_name": p.get("IUPACName"),
        "molecular_formula": p.get("MolecularFormula"),
        "inchikey": p.get("InChIKey"),
        "connectivity_smiles": p.get("ConnectivitySMILES"),
        "seed_molecule_id": seed_id,
        "computed_properties": computed,
        "experimental_properties": experimental,
        "license": "PubChem-computed (see meta notes)",
    }


def main():
    end_cid = int(sys.argv[1]) if len(sys.argv) > 1 else 2000000
    present_cids, seen_ik, meta0, nparts = load_present()
    total_before = len(present_cids)
    print(f"present {total_before} compounds in {nparts} parts", flush=True)
    seed_molecules = {e["id"]: e for e in json.loads((ROOT / "data" / "molecules.json").read_text())["entries"]}
    requested = sorted(set(range(1, end_cid + 1)) | {cid for cid, _ in CURATED})
    missing = [c for c in requested if c not in present_cids]
    print(f"missing candidates to CID {end_cid}: {len(missing)}", flush=True)
    chunks = [missing[i:i + 200] for i in range(0, len(missing), 200)]

    next_part = nparts + 1
    buffer = []
    added = dropped_dup = dropped_noik = 0

    def flush_buffer(force=False):
        nonlocal buffer, next_part
        while len(buffer) >= PART_SIZE or (force and buffer):
            chunk_entries = buffer[:PART_SIZE]
            buffer = buffer[PART_SIZE:]
            m = {**meta0, "part": next_part, "part_entries": len(chunk_entries)}
            with gzip.open(PARTS_DIR / f"part-{next_part:05d}.json.gz", "wt", encoding="utf-8", compresslevel=6) as fh:
                json.dump({"meta": m, "entries": chunk_entries}, fh, indent=1)
            print(f"  wrote part {next_part} ({len(chunk_entries)} entries)", flush=True)
            next_part += 1
            if not force:
                break

    with ThreadPoolExecutor(max_workers=4) as ex:
        for ci, chunk_props in enumerate(ex.map(fetch_chunk, chunks)):
            for p in chunk_props:
                ik = p.get("InChIKey")
                if not ik:
                    dropped_noik += 1; continue
                if ik in seen_ik:
                    dropped_dup += 1; continue
                seen_ik.add(ik); present_cids.add(p["CID"])
                buffer.append(build_entry(p, seed_molecules))
                added += 1
            flush_buffer()
            if ci % 250 == 0:
                print(f"  ...chunk {ci}/{len(chunks)} added={added}", flush=True)
    flush_buffer(force=True)
    new_total = total_before + added
    # update global count (+ tranche note) in part-00001 meta
    p1 = PARTS_DIR / "part-00001.json.gz"
    with gzip.open(p1, "rt", encoding="utf-8") as fh:
        d1 = json.load(fh)
    d1["meta"]["count"] = new_total
    note = (f" Tranche to CID {end_cid} appended parts {nparts + 1}-{next_part - 1}: "
            f"+{added} compounds ({dropped_dup} duplicate-InChIKey dropped, {dropped_noik} without InChIKey skipped).")
    if "Tranche to CID" not in d1["meta"].get("notes", ""):
        d1["meta"]["notes"] = d1["meta"].get("notes", "") + note
    with gzip.open(p1, "wt", encoding="utf-8", compresslevel=6) as fh:
        json.dump(d1, fh, indent=1)
    print(f"DONE total {new_total} (+{added})")


if __name__ == "__main__":
    main()
