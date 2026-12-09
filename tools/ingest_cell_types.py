"""Build the cell-types catalog from pinned Cell Ontology and Plant Ontology sources.

Run from the checkout with ``python tools/ingest_cell_types.py``. Optional
``--cl-file`` and ``--po-file`` arguments reuse local copies of the releases.
"""

import argparse
from collections import defaultdict, deque
import hashlib
from html import unescape
import json
from pathlib import Path
import re
from urllib.request import urlopen


SOURCES = {
    "CL": {
        "name": "Cell Ontology (CL base)",
        "attribution": "Cell Ontology contributors (Diehl et al., 2016, doi:10.1186/s13326-016-0088-7)",
        "version": "2026-11-13",
        "url": "https://github.com/obophenotype/cell-ontology/releases/download/v2026-11-13/cl-base.obo",
        "sha256": "4e95710fd0b93bc915506c3bd8653b67e3e40515528e9b1d84bdcba274be7c2c",
        "license": "CC-BY-4.0",
    },
    "PO": {
        "name": "Plant Ontology (Planteome)",
        "attribution": "Plant Ontology contributors (Cooper et al., 2013, doi:10.1093/pcp/pcs163)",
        "version": "2026-01-09",
        "url": "https://raw.githubusercontent.com/Planteome/plant-ontology/v2026-01-09/po.obo",
        "sha256": "d90949737a9925bdb775ba7dd4a9521cb63ca4acd40211e4c7661655f379f4c9",
        "license": "CC-BY-4.0",
    },
}
PLANT_CELL = "PO:0009002"
OUT = Path(__file__).resolve().parents[1] / "data" / "cell-types.json"
OBO_TEXT = re.compile(r'^"((?:[^"\\]|\\.)*)"')
OBO_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "W": " ", '"': '"', "\\": "\\"}


def read_release(prefix: str, file: Path | None) -> str:
    source = SOURCES[prefix]
    if file is None:
        with urlopen(source["url"], timeout=60) as response:
            data = response.read()
    else:
        data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != source["sha256"]:
        raise ValueError(f"{prefix} release does not match the pinned SHA-256")
    return data.decode("utf-8")


def ontology_text(value: str) -> str:
    match = OBO_TEXT.match(value)
    if match is None:
        raise ValueError(f"Invalid quoted OBO text: {value!r}")
    return unescape(re.sub(r"\\([nrtW\"\\])", lambda m: OBO_ESCAPES[m[1]], match[1]))


def active_terms(content: str, prefix: str) -> dict:
    terms = {}
    for stanza in re.split(r"(?m)^\[Term\]\r?$", content)[1:]:
        fields = defaultdict(list)
        for line in stanza.splitlines():
            if line.startswith("["):
                break
            key, separator, value = line.partition(": ")
            if separator:
                fields[key].append(value)
        identifier, = fields["id"]
        if not identifier.startswith(prefix + ":") or "true" in fields["is_obsolete"]:
            continue
        name, = fields["name"]
        entry = {
            "id": identifier,
            "name": name,
            "source": prefix,
            "ontology_url": ontology_url(identifier),
            "parents": sorted({value.split()[0] for value in fields["is_a"]}),
        }
        if fields["def"]:
            definition, = fields["def"]
            entry["definition"] = ontology_text(definition)
        if fields["synonym"]:
            aliases = sorted({ontology_text(value) for value in fields["synonym"]})
            entry["synonyms"] = aliases
        terms[identifier] = entry
    return terms


def ontology_url(identifier: str) -> str:
    return f"https://purl.obolibrary.org/obo/{identifier.replace(':', '_', 1)}"


def subtree(terms: dict, root: str) -> dict:
    children = defaultdict(list)
    for identifier, term in terms.items():
        for parent in term["parents"]:
            children[parent].append(identifier)
    seen = {root}
    pending = deque([root])
    while pending:
        for child in children[pending.popleft()]:
            if child not in seen:
                seen.add(child)
                pending.append(child)
    return {identifier: terms[identifier] for identifier in sorted(seen)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cl-file", type=Path)
    parser.add_argument("--po-file", type=Path)
    args = parser.parse_args()
    cells = active_terms(read_release("CL", args.cl_file), "CL")
    plant_cells = subtree(active_terms(read_release("PO", args.po_file), "PO"), PLANT_CELL)
    all_terms = cells | plant_cells
    for entry in all_terms.values():
        entry["parents"] = [
            {"id": parent, "relation": "is_a"}
            | ({"catalog": "cell-types"} if parent in all_terms else {"url": ontology_url(parent)})
            for parent in entry["parents"]
        ]
    document = {
        "meta": {
            "name": "cell-types",
            "level": 5,
            "source": "Cell Ontology base 2026-11-13 and Planteome Plant Ontology 2026-01-09",
            "count": len(all_terms),
            "counts_by_source": {"CL": len(cells), "PO": len(plant_cells)},
            "root_ids": ["CL:0000000", PLANT_CELL],
            "sources": SOURCES,
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "notes": "Active CL namespace terms plus the active PO plant cell term and its active asserted is_a descendants. Definitions and synonyms are extracted from source ontology fields. Parent edges retain asserted scope, including external terms. These classes describe cell identity and taxonomy. Experimental traits and simulation parameters are supplied by other catalogs.",
        },
        "entries": [all_terms[identifier] for identifier in sorted(all_terms)],
    }
    OUT.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(cells)} CL and {len(plant_cells)} PO records to {OUT}")


if __name__ == "__main__":
    main()
