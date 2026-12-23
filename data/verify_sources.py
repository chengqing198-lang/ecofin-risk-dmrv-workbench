"""Check privately held source files against the public benchmark manifest.

Usage: python data/verify_sources.py SYNTHESIS.md DOI.md TABLES_DIR PHASE.csv
All source handles are read-only. No private data are copied.
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def check(condition, label):
    if not condition:
        raise ValueError(f"Benchmark mismatch: {label}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("synthesis", "inventory", "tables", "phase"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    b = json.loads(Path(__file__).with_name("audited_benchmarks.json").read_bytes())
    paths = {p.name: p for p in [args.synthesis, args.inventory, args.phase]}
    for name, digest in b["sources"].items():
        path = paths.get(name, args.tables / name)
        check(hashlib.sha256(path.read_bytes()).hexdigest() == digest, name)
    inventory = args.inventory.read_text(encoding="utf-8")
    for links in b["zenodo"].values():
        for url in links:
            check(url in inventory, url)
    outline = args.synthesis.read_text(encoding="utf-8")
    for token in [
        "1,529",
        "0.927",
        "1.437",
        "339.20",
        "339.79",
        "714.5",
        "304.0",
        "260.6",
        "36.5%",
        "8.20%",
        "26.80%",
    ]:
        check(token in outline, token)
    bins = {
        (r["regime"], r["aridity_bin"]): r
        for r in rows(args.phase)
        if r["scope"] == "GLOBAL" and float(r["alpha"]) == 1
    }
    for anchor in b["caravan"]["bins"]:
        r = bins[anchor["regime"], anchor["aridity"]]
        check(
            int(r["N"]) == anchor["n"]
            and float(r["GMS_median"]) == anchor["gms"]
            and float(r["drought_blindness_median"]) == anchor["blindness"],
            anchor,
        )
    t = args.tables
    blocks = {r["block"] for r in rows(t / "M4_flux395_block_decisions.csv")}
    check(len(blocks) == b["flux"]["blocks"], "flux blocks")
    costs = {
        r["area_ha"]: float(r["source_F3_cycle_per_ha"])
        for r in rows(t / "M4_smallholder_pooling_verified.csv")
        if r["area_ha"]
    }
    check(costs == b["pooling"]["cycle_usd_per_ha"], "cost simulation")
    rmse = {
        r["regime"]: float(r["rmse"])
        for r in rows(t / "M3_global_loso57_summary.csv")
        if r["scope"] == "All57"
    }
    check(rmse == b["loso"]["rmse_mg_ha"], "LOSO")
    switch = next(
        r
        for r in rows(t / "M2_within_dam_cross_contract_contrasts.csv")
        if (r["cohort"], r["first"], r["second"], r["from_contract"], r["to_contract"])
        == ("all", "W4", "W5", "R_W1", "R_W3")
    )
    for key, field in [
        ("dams", "N"),
        ("menu_switch", "full_menu_exact_ab_transition_count"),
        ("pair_switch", "pair_switch_N"),
    ]:
        check(int(switch[field]) == b["water"][key], key)
    contracts = {
        r["regime"] + "_" + r["sensor"]: {
            k: float(r[k]) for k in ["EVSI", "C_obs", "ENGS"]
        }
        for r in rows(t / "M2_water_scale_trap_and_hangzhou_summary.csv")
        if r["cohort"] == "all" and r["sensor"] in ["W4", "W5"]
    }
    check(contracts == b["water"]["contracts"], "monitoring contracts")
    print("Source checksums, DOI inventory and selected cohort statistics verified.")


if __name__ == "__main__":
    main()
