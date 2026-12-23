"""Extract the three frozen studies. Only the repository snapshot is written."""

import csv
import hashlib
import json
import sys
from pathlib import Path


def pick(record, keys):
    return {k: record[k] for k in keys.split()}


def scalar(value):
    if value in ("not_documented", ""):
        return None
    if value in ("True", "False"):
        return value == "True"
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return value


class Study:
    def __init__(self, root, number):
        (self.folder,) = root.glob(f"case{number}_*")
        self.hashes = {}
        self.read("CASE*REPORT.md")
        self.metrics = json.loads(self.read("outputs/*backtest_metrics.json"))

    def read(self, pattern):
        (path,) = self.folder.glob(pattern)
        raw = path.read_bytes()
        self.hashes[path.name] = hashlib.sha256(raw).hexdigest()
        return raw.decode("utf-8-sig")

    def rows(self, pattern, keys):
        for row in csv.DictReader(self.read("outputs/" + pattern).splitlines()):
            yield {k: scalar(v) for k, v in pick(row, keys).items()}


def curve(ep):
    # Preserve source knots at selected ranks, including both ends and zero.
    n = len(ep["loss"])
    ranks = {0, 1, n - 1} | {
        n - i
        for i in (
            2,
            5,
            10,
            20,
            50,
            100,
            200,
            400,
            500,
            800,
            1000,
            1500,
            2000,
            3000,
            4000,
            5000,
            6000,
            7000,
            8000,
            9000,
        )
        if i < n
    }
    return [
        {k: ep[k][i] for k in ("loss", "count_ge", "p_ge", "p_gt")}
        for i in sorted(ranks)
    ]


def fire(study):
    m = study.metrics
    projects = list(
        study.rows(
            "*frozen*csv",
            "project_id arb_id_positive_pre2020 name state pre2020_issued_tco2e "
            "fire_contribution_reconstructed 2020_names 2021_names 2020_fraction 2021_fraction",
        )
    )
    portfolio = pick(
        m["portfolio"], "frozen_count positive_count gross active_sensitivity"
    )
    assert len(projects) == portfolio["frozen_count"] == 85
    assert sum(p["pre2020_issued_tco2e"] for p in projects) == portfolio["gross"]
    tests = {}
    for name, test in m["tests"].items():
        if name.startswith("area_proxy"):
            continue
        tests[name] = dict(
            years=test["years"],
            threshold=test["threshold"],
            models={
                k: pick(
                    v["cumulative"],
                    "empirical_p exceedances trials VaR99 TVaR99 return_years",
                )
                for k, v in test["models"].items()
            },
        )
    ledger = m["outcomes"]["ledger"]
    assert (
        sum(r["retired"] for r in ledger if r["crisis_related"])
        == tests["fire_year_subset_2021"]["threshold"]
    )
    models = {
        k: dict(
            **pick(v, "copula range_km annual pricing sensitivity"),
            EP={kind: curve(ep) for kind, ep in v["EP"].items()},
        )
        for k, v in m["models"].items()
    }
    return dict(
        **pick(m, "cutoff annual_trials buffer assumptions"),
        portfolio=portfolio,
        projects=projects,
        models=models,
        tests=tests,
        ledger=ledger,
        boundary="The 2020–21 fire subset includes mixed causes at Colville. Warm Springs has no verified debit. Later retirements may cover newer vintages. The reconstructed fire allocation is part of a pooled account. The 714.5 km range comes from mortality errors, and a single episode cannot establish a wildfire trend.",
        sources=study.hashes,
    )


def water(study):
    a, b = study.metrics["part_a"], study.metrics["part_b"]
    dams = list(
        study.rows(
            "*180dams*csv",
            "DAM_ID DAM_NAME STATE freeze n_test Q_train_MCM router_choice_RW2 RW2_router_engs_usd_yr "
            "RW2_W5_engs_usd_yr RW2_gain_vs_W5_usd_yr RW2_W5_trap oot_monthly_missed_days western_event_years",
        )
    )
    assert len(dams) == 180 and sum(d["oot_monthly_missed_days"] for d in dams) == 97956
    for dam in dams:
        years = dam["western_event_years"]
        dam["western_event_years"] = (
            [int(year) for year in str(years).split("|")] if years else []
        )
    small = [r for r in dams if r["Q_train_MCM"] < 50]
    assert len(small) == 14
    west = study.rows(
        "*west_2012_2016.csv",
        "DAM_ID DAM_NAME STATE year annual_coverage_pct shortage_days annual_surplus_blind daily_payout_usd annual_payout_usd",
    )
    # One peak blind year per dam, breaking ties by shortage days.
    peaks = {}
    for row in sorted(
        west, key=lambda r: (-r["daily_payout_usd"], -r["shortage_days"], r["year"])
    ):
        if row["annual_surplus_blind"]:
            peaks.setdefault(row["DAM_ID"], row)
    months = [
        r
        for r in study.rows(
            "*monthly_replay.csv",
            "year frequency period days precip_mm norm_precip_mm inflow_MCM norm_inflow_MCM raw_intake_MCM "
            "terminal_MCM inflow_low trigger index_cny uniform_meter_MCM plus_meter_MCM minus_meter_MCM uniform_reject_2",
        )
        if r["year"] == 2022 and r["frequency"] == "month"
    ]
    daily = [
        r
        for r in study.rows("*hangzhou_daily.csv", "date low_gap_MCM")
        if r["date"].startswith("2022-")
    ]
    assert len(months) == 12 and len(daily) == 365
    for r in months:
        r["daily_gaps"] = [
            d["low_gap_MCM"] for d in daily if int(d["date"][5:7]) == r["period"]
        ]
        assert len(r["daily_gaps"]) == r["days"]
        assert sum(v > 0 for v in r["daily_gaps"]) == r["inflow_low"]
    cohorts = pick(
        a["cohorts"], "all small_train west_any_2012_2016 west_full_2012_2016"
    )
    return dict(
        cohorts=cohorts,
        dams=dams,
        small_ids=[r["DAM_ID"] for r in small],
        western_peaks=list(peaks.values())[:10],
        months=months,
        **pick(
            b,
            "basis_risk baseline first_trigger observed_terminal_days replay_2022 cny_per_m3",
        ),
        boundary="US guarantees and payouts are simulated. Fixed W4 beat the router on mean daily-service savings. Hangzhou uses reanalysis and modeled intake with no observed terminal deliveries. Oct 28–30 are audit dates. Neither intake chloride nor pumping restrictions were logged, so actual saltwater coverage and compensation remain unknown.",
        sources=study.hashes,
    )


def forest(study):
    m = study.metrics
    a, b = m["part_a"], m["part_b"]
    stands = {}
    for r in study.rows("*audit_summary.csv", "cohort n method value unit"):
        if r["cohort"].startswith("Liu_") and r["n"] == 1 and r["unit"] == "Mg_AGB/ha":
            stands.setdefault(r["cohort"], {"id": r["cohort"]})[r["method"]] = r[
                "value"
            ]
    redd = pick(m["redd52"], "n positive positive_tCO2e signed_tCO2e delta_four_MtCO2e")
    redd["selected"] = pick(m["redd52"]["selected"], "GEDI physics0 physics4 field4")
    projects = {}
    designs = {
        v["design_id"]: k
        for k, v in redd["selected"].items()
        if k in ("GEDI", "physics4")
    }
    for r in study.rows(
        "*redd52*csv",
        "row_type id country design_id signed_refit_tCO2e retained_proxy_tCO2e",
    ):
        if r["row_type"] == "REDD52" and r["design_id"] in designs:
            projects.setdefault(r["id"], pick(r, "id country signed_refit_tCO2e"))[
                designs[r["design_id"]]
            ] = r["retained_proxy_tCO2e"]
    intervals = [
        r
        for r in study.rows(
            "*tropical*csv",
            "freeze_year orientation interval_end site_context project_growth_Mgha_yr natural_Mgha_yr "
            "static_gap_tCO2e_ha natural_gap_tCO2e_ha rubber_scenario rubber_weight mixed_gap_tCO2e_ha "
            "project_slope project_se natural_control_slope natural_control_se natural_Z natural_trigger "
            "mixed_Z mixed_trigger mixed_PB_t",
        )
        if (
            r["freeze_year"],
            r["orientation"],
            r["rubber_scenario"],
            r["rubber_weight"],
        )
        == (2007, "primary", "ages7_19", 0.25)
    ]
    assert len(stands) == 5 and len(projects) == 52 and len(intervals) == 11
    assert sum(r["mixed_trigger"] for r in intervals) == 9
    return dict(
        cutoff=m["cutoff"],
        **pick(a, "pairs harvest"),
        stands=list(stands.values()),
        redd52=redd,
        projects=list(projects.values()),
        intervals=intervals,
        matches=b["matches"]["2007"],
        reference=b["scenarios"][b["main"]],
        **pick(b, "rubber_proxy_Mgha_yr vm0047_eligible annual_abs_gap_tCO2e_ha"),
        boundary="Pair inversions measure proxy disagreement. Parcel history and legality remain unresolved. The M4 screen and REDD+ four-plot design are separate comparisons. Retained tonnes are illustrative. La Selva is untreated old growth with nine plots per arm. Overlapping endpoints and a fixed retrospective rubber slope cannot establish drought causality or issuance.",
        sources=study.hashes,
    )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    data = dict(
        carb_2020_2021=fire(Study(root, 1)),
        water_oot_2022=water(Study(root, 3)),
        eudr_vm0047=forest(Study(root, 2)),
    )
    Path(__file__).with_name("historical_backtests.json").write_bytes(
        (
            json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            + "\n"
        ).encode()
    )
