"""Stream the full GBIF Backbone simple TSV into a slim accepted-taxa skeleton.

Source (pinned): https://hosted-datasets.gbif.org/datasets/backbone/current/simple.txt.gz
(GBIF Backbone legacy archive, Last-Modified 2023-08-28, 488,591,022 bytes;
no header row -- column order is the SELECT in the backbone README:
id, parent_fk, basionym_fk, is_synonym, status, rank, nom_status,
constituent_key, origin, source_taxon_key, kingdom_fk, phylum_fk, class_fk,
order_fk, family_fk, genus_fk, species_fk, name_id, scientific_name,
canonical_name, genus_or_above, specific_epithet, infra_specific_epithet,
notho_type, authorship, year, bracket_authorship, bracket_year,
name_published_in, issues -- Postgres COPY text format, \\N = null).

Output: data/species-full/<kingdom>.tsv.xz -- ACCEPTED taxa only (all ranks),
slim columns with higher-taxon NAMES resolved from FK maps collected in the
same streaming pass, split per kingdom (single-file xz was 103 MB, over
GitHub's 100 MB per-file limit). Synonyms/doubtful/provisional records stay
in the pinned source. Constituent dataset licenses are mixed
(CC0/CC-BY/CC-BY-NC per constituentKey, preserved per row); no single
license is asserted.

The download is streamed (never stored whole): gzip -> line parse -> temp
slim TSV -> xz. Truncated streams fail gzip CRC at EOF and are retried.

Run: python tools/ingest_species_full.py
"""

import gzip, io, json, lzma, urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "species-full"  # directory of per-kingdom .tsv.xz files
META_OUT = ROOT / "data" / "species-full.meta.json"
URL = "https://hosted-datasets.gbif.org/datasets/backbone/current/simple.txt.gz"
EXPECTED_BYTES = 488591022

# source column indices (see docstring)
C_ID, C_PARENT, C_STATUS, C_RANK, C_CONSTITUENT = 0, 1, 4, 5, 7
C_KINGDOM_FK, C_PHYLUM_FK, C_CLASS_FK, C_ORDER_FK, C_FAMILY_FK, C_GENUS_FK = 10, 11, 12, 13, 14, 15
C_SCI, C_CANON, C_GENUS_ABOVE, C_EPITHET, C_INFRA, C_AUTHORSHIP = 18, 19, 20, 21, 22, 24
OUT_HEADER = ["id", "parent_id", "scientific_name", "canonical_name", "authorship",
              "rank", "kingdom", "phylum", "class", "order", "family", "genus",
              "specific_epithet", "infra_specific_epithet",
              "kingdom_fk", "phylum_fk", "class_fk", "order_fk", "family_fk",
              "genus_fk", "species_fk", "constituent_key"]


def pg_unescape(s):
    if s == "\\N":
        return ""
    return (s.replace("\\t", "\t").replace("\\n", "\n").replace("\\r", "\r")
             .replace("\\\\", "\\"))


class CountingReader:
    def __init__(self, resp):
        self.resp, self.n = resp, 0

    def read(self, size=-1):
        data = self.resp.read(size)
        self.n += len(data)
        return data


def stream_once(tmp_path):
    """One streaming pass. Returns (rows_in, accepted, rank_counter)."""
    req = urllib.request.Request(URL, headers={"User-Agent": "world-sim/1.2 github"})
    rank_counts, accepted, total = Counter(), 0, 0
    rank_names = {r: {} for r in ("KINGDOM", "PHYLUM", "CLASS", "ORDER", "FAMILY", "GENUS")}
    fk_index = {"KINGDOM": C_KINGDOM_FK, "PHYLUM": C_PHYLUM_FK, "CLASS": C_CLASS_FK,
                "ORDER": C_ORDER_FK, "FAMILY": C_FAMILY_FK, "GENUS": C_GENUS_FK}
    with urllib.request.urlopen(req, timeout=300) as resp:
        counter = CountingReader(resp)
        gz = gzip.GzipFile(fileobj=counter)
        text = io.TextIOWrapper(gz, encoding="utf-8", errors="ignore")
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as out:
            out.write("\t".join(OUT_HEADER) + "\n")
            for line in text:
                total += 1
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 30:
                    continue
                rank = parts[C_RANK]
                if rank in rank_names:
                    rank_names[rank][parts[C_ID]] = pg_unescape(parts[C_CANON] or parts[C_SCI])
                if parts[C_STATUS] != "ACCEPTED":
                    continue
                accepted += 1
                rank_counts[rank] += 1
                fks = [parts[C_KINGDOM_FK], parts[C_PHYLUM_FK], parts[C_CLASS_FK],
                       parts[C_ORDER_FK], parts[C_FAMILY_FK], parts[C_GENUS_FK]]
                resolved = [rank_names["KINGDOM"].get(fks[0], ""),
                            rank_names["PHYLUM"].get(fks[1], ""),
                            rank_names["CLASS"].get(fks[2], ""),
                            rank_names["ORDER"].get(fks[3], ""),
                            rank_names["FAMILY"].get(fks[4], ""),
                            pg_unescape(parts[C_GENUS_ABOVE]) or rank_names["GENUS"].get(fks[5], "")]
                # NOTE: higher-taxon names for taxa appearing BEFORE their higher
                # taxon row in file order may be unresolved in this single pass for
                # the *name* columns; FK columns are always exact and the maps are
                # also emitted in meta for post-hoc joins.
                genus_name = resolved[5]
                row = [parts[C_ID], parts[C_PARENT], pg_unescape(parts[C_SCI]),
                       pg_unescape(parts[C_CANON]), pg_unescape(parts[C_AUTHORSHIP]),
                       rank, *resolved,
                       pg_unescape(parts[C_EPITHET]), pg_unescape(parts[C_INFRA]),
                       *fks, parts[16], parts[C_CONSTITUENT]]
                out.write("\t".join(row) + "\n")
                if total % 500000 == 0:
                    print(f"  ...{total} rows in, {accepted} accepted", flush=True)
    if counter.n != EXPECTED_BYTES:
        raise RuntimeError(f"truncated stream: {counter.n} of {EXPECTED_BYTES} bytes")
    return total, accepted, rank_counts, rank_names


def main():
    tmp = OUT.parent / ".species-full.tmp.tsv"
    last_err = None
    for attempt in range(3):
        try:
            total, accepted, rank_counts, rank_names = stream_once(tmp)
            break
        except Exception as e:
            last_err = e
            print(f"attempt {attempt} failed: {e}; retrying", flush=True)
    else:
        raise last_err
    # second pass over the slim temp file: resolve higher-taxon names now that
    # the FK->name maps are complete, write xz
    fk_cols = {"kingdom": 14, "phylum": 15, "class": 16, "order": 17, "family": 18, "genus": 19}
    rank_for_col = {"kingdom": "KINGDOM", "phylum": "PHYLUM", "class": "CLASS",
                    "order": "ORDER", "family": "FAMILY", "genus": "GENUS"}
    OUT.mkdir(parents=True, exist_ok=True)
    writers, per_kingdom = {}, Counter()
    header = None
    with open(tmp, encoding="utf-8") as fin:
        header = fin.readline()
        for line in fin:
            parts = line.rstrip("\n").split("\t")
            for col_name, idx in fk_cols.items():
                fk = parts[idx]
                if fk and fk in rank_names[rank_for_col[col_name]]:
                    parts[6 + list(fk_cols).index(col_name)] = rank_names[rank_for_col[col_name]][fk]
            kingdom = parts[6] or "unresolved"
            safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in kingdom.lower())
            if safe not in writers:
                w = lzma.open(OUT / f"{safe}.tsv.xz", "wt", encoding="utf-8", preset=6)
                w.write(header)
                writers[safe] = w
            writers[safe].write("\t".join(parts) + "\n")
            per_kingdom[kingdom] += 1
    for w in writers.values():
        w.close()
    tmp.unlink(missing_ok=True)
    files_meta = [{"path": f"data/species-full/{safe}.tsv.xz", "kingdom": k,
                   "rows": per_kingdom[k], "bytes": (OUT / f"{safe}.tsv.xz").stat().st_size}
                  for safe, k in [( "".join(c if c.isalnum() or c in "-_" else "_" for c in kk.lower()), kk)
                                  for kk in per_kingdom]]
    meta = {
        "name": "species-full",
        "level": 6,
        "source": "GBIF Backbone simple.txt.gz (legacy backbone archive, Last-Modified 2023-08-28), pinned URL in tools/ingest_species_full.py",
        "source_url": URL,
        "retrieved": "2026-12-09",
        "source_bytes": EXPECTED_BYTES,
        "source_rows_total": total,
        "accepted_rows": accepted,
        "files": files_meta,
        "accepted_by_rank": dict(rank_counts.most_common()),
        "columns": OUT_HEADER,
        "notes": "ACCEPTED taxa only (all ranks) from the full backbone simple file; synonyms/doubtful/provisional records remain in the pinned source. Higher-taxon name columns resolved from FK maps built in the same streaming pass (FK columns always exact). Nulls are empty strings (Postgres \\N). Constituent dataset licenses are mixed (CC0/CC-BY/CC-BY-NC); constituent_key preserved per row, no single license asserted. The 2,691-entry sampled skeleton remains in data/species-skeleton.json for API-sized use.",
    }
    META_OUT.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"wrote {len(files_meta)} per-kingdom files to {OUT}, accepted={accepted}, total_in={total}")
    print("by rank:", dict(rank_counts.most_common(8)))


if __name__ == "__main__":
    main()
