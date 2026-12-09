"""Ingest AME2020 masses + NUBASE2020 properties into data/isotopes.json.

Sources (pinned, IAEA Atomic Mass Data Center):
  AME2020 mass table : https://www-nds.iaea.org/amdc/ame2020/mass.mas20.txt
      Huang et al., Chin. Phys. C 45, 030002/030003 (2021)
  NUBASE2020        : https://www-nds.iaea.org/amdc/ame2020/nubase_4.mas20.txt
      Kondev et al., Chin. Phys. C 45, 030001 (2021)

AME gives atomic masses + binding/A (token format documented in-file);
NUBASE gives half-lives, spin/parity, decay modes, isotopic abundances
(fixed columns documented in-file). Ground states are joined on (Z, A);
isomers/levels/resonances come from NUBASE with atomic mass derived from
mass excess (M = A + ME/c^2 in u) and flagged derived.

Half-life units: y = 365.25 d (declared). '#' in a value = estimated from
systematics (AME/NUBASE convention), preserved as *_estimated flags.
'stbl' => observationally stable (half_life null, never 0).

Run: python tools/ingest_isotopes.py
"""

import json, re, urllib.request
from pathlib import Path

AME_URL = "https://www-nds.iaea.org/amdc/ame2020/mass.mas20.txt"
NUBASE_URL = "https://www-nds.iaea.org/amdc/ame2020/nubase_4.mas20.txt"
OUT = Path(__file__).resolve().parent.parent / "data" / "isotopes.json"
UC2_KEV = 931494.10242  # atomic mass unit in keV/c^2 (CODATA approx, for derived masses)
ELEMENTS = {e["symbol"] for e in json.loads(
    (Path(__file__).resolve().parent.parent / "data" / "elements.json").read_text())["entries"]} | {"n"}
YEAR_S = 365.25 * 86400
HL_UNITS = {"ys": 1e-24, "zs": 1e-21, "as": 1e-18, "fs": 1e-15, "ps": 1e-12,
            "ns": 1e-9, "us": 1e-6, "µs": 1e-6, "ms": 1e-3, "s": 1.0,
            "m": 60.0, "h": 3600.0, "d": 86400.0, "y": YEAR_S, "ky": 1e3 * YEAR_S,
            "My": 1e6 * YEAR_S, "Gy": 1e9 * YEAR_S, "Ty": 1e12 * YEAR_S,
            "Py": 1e15 * YEAR_S, "Ey": 1e18 * YEAR_S, "Zy": 1e21 * YEAR_S,
            "Yy": 1e24 * YEAR_S}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "world-sim/0.7 github"})
    return urllib.request.urlopen(req, timeout=120).read().decode("utf-8", "ignore")


def fnum(tok):
    """Parse AME/NUBASE float token; '#' = estimated, '*' = not calculable."""
    if tok is None:
        return None, False
    t = str(tok).strip()
    est = "#" in t
    t = t.replace("#", "")
    if t in ("", "*"):
        return None, est
    try:
        return float(t), est
    except ValueError:
        return None, est


def parse_ame(text):
    lines = text.splitlines()
    ruler = next(i for i, l in enumerate(lines) if l.startswith("....+"))
    out = {}
    for line in lines[ruler + 1:]:
        toks = line.split()
        if len(toks) < 14:
            continue
        el_idx = next((i for i in range(4, len(toks)) if toks[i] in ELEMENTS), None)
        if el_idx is None or el_idx < 4:
            continue
        try:
            n_, z_, a_ = int(toks[el_idx - 3]), int(toks[el_idx - 2]), int(toks[el_idx - 1])
        except ValueError:
            continue
        el = toks[el_idx]
        rest = toks[el_idx + 1:]
        origin = None
        if rest:
            v, _ = fnum(rest[0])
            if v is None and rest[0] not in ("*",):
                origin, rest = rest[0], rest[1:]
        if len(rest) < 9:
            continue
        mass_exc, est_me = fnum(rest[0])
        binding, _ = fnum(rest[2])
        # atomic mass from tail tokens: [.., atomic_int, atomic_frac, atomic_unc]
        try:
            atomic = int(rest[-3]) + float(rest[-2].replace("#", "")) / 1e6
        except ValueError:
            atomic = None
        out[(z_, a_)] = {
            "element": el, "Z": z_, "N": n_, "A": a_,
            "atomic_mass_u": atomic,
            "mass_excess_kev": mass_exc,
            "mass_estimated": est_me,
            "binding_per_nucleon_mev": (binding / 1000.0 if binding is not None else None),
            "ame_origin": origin,
        }
    return out


def parse_decay(br_raw):
    modes, abundance = [], None
    for tok in br_raw.split(";"):
        tok = tok.strip()
        if not tok:
            continue
        if tok.startswith("IS="):
            m = re.search(r"IS=\s*([0-9.+\-eE]+)", tok)
            if m:
                abundance, _ = fnum(m.group(1))
            continue
        if "=" in tok:
            mode, rhs = tok.split("=", 1)
            m = re.search(r"([0-9]*\.?[0-9]+(?:[eE][+\-]?[0-9]+)?)", rhs)
            modes.append({"mode": mode.strip(), "intensity_percent": float(m.group(1)) if m else None})
    return modes, abundance


def parse_nubase(text):
    entries = []
    for line in text.splitlines():
        if len(line) < 80:
            continue
        aaa = line[0:3].strip()
        if not aaa.isdigit():
            continue
        zzi = line[4:8]
        try:
            z_ = int(zzi[:3])
        except ValueError:
            continue
        i_digit = zzi[3] if len(zzi) > 3 else "0"
        a_ = int(aaa)
        s_flag = line[16].strip()
        mass_exc, est_me = fnum(line[18:31])
        exc, est_ex = fnum(line[42:54])
        t_raw = line[69:78].strip()
        unit = line[78:80].strip()
        stable = t_raw == "stbl"
        p_unstable = "p-unst" in t_raw
        hl_s, hl_est = None, False
        if not stable and not p_unstable and t_raw:
            clean = t_raw.replace("#", "")
            hl_est = "#" in t_raw
            m = re.search(r"([0-9]*\.?[0-9]+(?:[eE][+-]?[0-9]+)?)", clean)
            if m and unit in HL_UNITS:
                hl_s = float(m.group(1)) * HL_UNITS[unit]
        limit = {}
        if hl_s is not None and t_raw.startswith(("<", ">")):
            limit = {"half_life_limit_s": hl_s, "half_life_bound": "upper" if t_raw[0] == "<" else "lower"}
            hl_s = None
        kinds = {"0": "ground_state", "1": "isomer", "2": "isomer", "3": "level",
                 "4": "level", "5": "resonance", "8": "ias", "9": "ias"}
        kind = kinds.get(i_digit, "isomer" if s_flag in "mnpqrxij" else "ground_state")
        if s_flag in ("m", "n") and kind == "ground_state":
            kind = "isomer"
        modes, abundance = parse_decay(line[119:].strip())
        disc = line[114:118].strip() if len(line) > 114 else ""
        entries.append({
            "A": a_, "Z": z_, "kind": kind, "s_flag": s_flag or None,
            "mass_excess_kev": mass_exc, "mass_estimated": est_me,
            "excitation_kev": exc,
            "half_life_s": hl_s, "half_life_raw": (f"{t_raw} {unit}".strip() or None),
            **limit,
            "half_life_estimated": hl_est,
            "observationally_stable": stable,
            "particle_unstable": p_unstable,
            "spin_parity": line[88:102].strip() or None,
            "discovery_year": int(disc) if disc.isdigit() else None,
            "isotopic_abundance_percent": abundance,
            "decay_modes": modes,
        })
    return entries


def main():
    ame = parse_ame(fetch(AME_URL))
    nub = parse_nubase(fetch(NUBASE_URL))
    print(f"AME entries: {len(ame)}  NUBASE entries: {len(nub)}")
    out, used = [], set()
    for e in nub:
        el = ame.get((e["Z"], e["A"]), {}).get("element")
        if el is None:
            # element symbol from the periodic table by Z
            el = None
        suffix = e["s_flag"] or ""
        base_id = f"{e['A']}{el.lower() if el else 'z' + str(e['Z'])}"
        eid = base_id + (suffix if e["kind"] != "ground_state" else "")
        if eid in used:
            eid = f"{eid}_{e['kind']}"
            k = 2
            while eid in used:
                eid = f"{base_id}{suffix}_{k}"; k += 1
        used.add(eid)
        ame_rec = ame.get((e["Z"], e["A"])) if e["kind"] == "ground_state" else None
        if ame_rec and ame_rec["atomic_mass_u"] is not None:
            atomic, derived = ame_rec["atomic_mass_u"], False
            binding = ame_rec["binding_per_nucleon_mev"]
        elif e["mass_excess_kev"] is not None:
            atomic = e["A"] + e["mass_excess_kev"] / UC2_KEV
            derived, binding = True, None
        else:
            atomic, derived, binding = None, True, None
        out.append({
            "id": eid, "element": el, "Z": e["Z"], "N": e["A"] - e["Z"], "A": e["A"],
            "kind": e["kind"],
            "atomic_mass_u": atomic, "atomic_mass_derived": derived,
            "mass_excess_kev": e["mass_excess_kev"], "mass_estimated": e["mass_estimated"],
            "binding_per_nucleon_mev": binding,
            "excitation_energy_kev": e["excitation_kev"],
            "half_life_s": e["half_life_s"], "half_life_raw": e["half_life_raw"],
            **{key: e[key] for key in ("half_life_limit_s", "half_life_bound") if key in e},
            "half_life_estimated": e["half_life_estimated"],
            "observationally_stable": e["observationally_stable"],
            "particle_unstable": e["particle_unstable"],
            "spin_parity": e["spin_parity"],
            "discovery_year": e["discovery_year"],
            "isotopic_abundance_percent": e["isotopic_abundance_percent"],
            "decay_modes": e["decay_modes"],
        })
    # fill element symbols for entries with no AME ground-state join (isomers of known Z)
    zsym = {}
    for (z_, _a), rec in ame.items():
        zsym.setdefault(z_, rec["element"])
    for e in out:
        if e["element"] is None:
            e["element"] = zsym.get(e["Z"])
        if e["element"] is None:
            e["id"] = re.sub(r"z\d+", "", e["id"])
    gs = [e for e in out if e["kind"] == "ground_state"]
    stable_gs = [e for e in gs if e["observationally_stable"]]
    print(f"ground states: {len(gs)}  observationally stable gs: {len(stable_gs)}  total: {len(out)}")
    for probe in ("12c", "56fe", "238u", "14c"):
        hit = next((e for e in out if e["id"] == probe), None)
        print(probe, hit if hit else "MISSING")
    doc = {
        "meta": {
            "name": "isotopes",
            "level": 2,
            "source": "AME2020 atomic masses (Huang et al., Chin Phys C 45, 030002/3) joined to NUBASE2020 properties (Kondev et al., Chin Phys C 45, 030001), IAEA AMDC pinned files; see tools/ingest_isotopes.py.",
            "retrieved": "2026-12-09",
            "count": len(out), "ground_states": len(gs), "observationally_stable_ground_states": len(stable_gs),
            "units": {"atomic_mass_u": "u", "mass_excess_kev": "keV",
                      "binding_per_nucleon_mev": "MeV", "half_life_s": "seconds (y = 365.25 d)",
                      "half_life_limit_s": "seconds (y = 365.25 d)",
                      "excitation_energy_kev": "keV", "isotopic_abundance_percent": "% (normal terrestrial)"},
            "notes": "'#' estimated-from-systematics values flagged via mass_estimated/half_life_estimated. Stable nuclides have half_life_s null (never 0). Atomic mass for non-ground-states derived from mass excess and flagged atomic_mass_derived. Decay-mode intensities are % branching as published in NUBASE (missing token => limit/qualitative). NUBASE2020 flags 253 ground states 'stbl' (incl. 124Xe/126Xe, whose double-beta decays were measured later; commonly cited observationally-stable count is 251) -- the flag is preserved faithfully.",
        },
        "entries": out,
    }
    OUT.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
