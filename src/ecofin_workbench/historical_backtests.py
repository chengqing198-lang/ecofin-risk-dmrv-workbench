"""Replay frozen observations and label changes to contract or model assumptions."""

from copy import deepcopy
from math import sqrt

from . import HISTORICAL_BACKTESTS, bounded


def _fire(data, frequency, surcharge):
    gross = data["portfolio"]["gross"]
    base = data["buffer"]["fire_reconstructed"]
    crisis = data["tests"]["fire_year_subset_2021"]
    loss = crisis["threshold"]
    # Additional percentage points of gross. Hold the documented debits fixed.
    reserve = min(gross, base + gross * surcharge / 100)
    required = loss * frequency
    models = {}
    for key, model in data["models"].items():
        window = crisis["models"][key]
        models[key] = dict(
            **model,
            two_year=window,
            stressed_aal=model["annual"]["AAL"] * frequency,
            # Linear rare-event approximation, not a new copula fit.
            stressed_two_year_ep=min(1, window["empirical_p"] * frequency),
        )
    debits = {r["project_id"]: r for r in data["ledger"] if r["crisis_related"]}
    projects = []
    for row in data["projects"]:
        debit = debits.get(row["project_id"], {})
        projects.append(
            dict(
                **row, crisis_retired=debit.get("retired"), debit_date=debit.get("date")
            )
        )
    return dict(
        cutoff=data["cutoff"],
        portfolio=data["portfolio"],
        models=models,
        projects=projects,
        ledger=data["ledger"],
        paid_2020_2021=data["tests"]["paid_2021"]["threshold"],
        fire_retirements=loss,
        reconstructed_buffer=base,
        adjusted_buffer=reserve,
        shortfall=max(0, loss - reserve),
        adequacy_pct=100 * reserve / loss,
        stressed_requirement=required,
        stressed_shortfall=max(0, required - reserve),
        stressed_adequacy_pct=100 * reserve / required,
    )


def _water(data, tolerance, days, dual):
    months, audit = [], []
    run = total = 0
    first = None
    value = 0.0
    for row in data["months"]:
        month = row["period"]
        count = 0
        index = 0.0
        for day, gap in enumerate(row["daily_gaps"], 1):
            run = run + 1 if gap > 0 else 0
            hit = run >= days
            date = f"2022-{month:02d}-{day:02d}"
            if hit:
                first = first or date
                count += 1
                index += gap * 1_000_000 * data["cny_per_m3"]
            if month == 10 and 28 <= day <= 30:
                audit.append(
                    dict(
                        date=date,
                        run_days=run,
                        flow_trigger=hit,
                        conditional_trigger=hit or dual,
                    )
                )
        total += count
        value += index
        raw = row["raw_intake_MCM"]
        error = (row["uniform_meter_MCM"] / raw - 1) * 100
        months.append(
            dict(
                month=month,
                precip_mm=row["precip_mm"],
                norm_precip_mm=row["norm_precip_mm"],
                inflow_MCM=row["inflow_MCM"],
                norm_inflow_MCM=row["norm_inflow_MCM"],
                raw_intake_MCM=raw,
                uniform_meter_MCM=row["uniform_meter_MCM"],
                meter_error_pct=error,
                rejected=abs(error) > tolerance,
                low_days=row["inflow_low"],
                trigger_days=count,
                index_cny=index,
            )
        )
    all_dams = data["cohorts"]["all"]
    return dict(
        cohorts=data["cohorts"],
        dams=data["dams"],
        small_ids=data["small_ids"],
        western_peaks=data["western_peaks"],
        router_gain_usd_yr=all_dams["RW2"]["mean_vs_W5_usd_yr"],
        hidden_shortage_days=all_dams["monthly_missed_days"],
        months=months,
        rejected_months=[m["month"] for m in months if m["rejected"]],
        constant_plus5_rejections=12 if tolerance < 5 else 0,
        constant_minus5_rejections=12 if tolerance < 5 else 0,
        first_trigger=first,
        trigger_days=total,
        index_cny=value,
        audit=audit,
        flow_gap_days=sum(not d["flow_trigger"] for d in audit),
        conditional_gap_days=sum(not d["conditional_trigger"] for d in audit),
        rider_status="conditional_on_both_logs" if dual else "disabled",
        chloride_payout=None,
    )


def _forest(data, contamination, mode):
    weight = contamination / 100
    rubber = data["rubber_proxy_Mgha_yr"]["ages7_19"]
    physics = mode == "m4_4plot"
    design = "physics4" if physics else "GEDI"
    pairs = data["pairs"]["all"]
    screen = pairs["M4_Physics_SemiSup" if physics else "gedi_agbd"]
    retention = data["redd52"]["selected"][design]
    series = []
    for row in data["intervals"]:
        # Annual gaps use annual growth. Z uses cumulative slopes through each endpoint.
        slope = (1 - weight) * row["natural_control_slope"] + weight * rubber
        se = (1 - weight) * row["natural_control_se"]
        p_se = row["project_se"]
        z = (row["project_slope"] - slope) / sqrt(p_se * p_se + se * se)
        natural = row["natural_Mgha_yr"]
        gap = (
            row["project_growth_Mgha_yr"] - natural - weight * (rubber - natural)
        ) * (0.47 * 44 / 12)
        series.append(
            dict(
                year=row["interval_end"],
                static_gap=row["static_gap_tCO2e_ha"],
                natural_gap=row["natural_gap_tCO2e_ha"],
                mixed_gap=gap,
                natural_z=row["natural_Z"],
                mixed_z=z,
                trigger=abs(z) >= 1.96,
                natural_trigger=row["natural_trigger"],
            )
        )
    return dict(
        pair_count=pairs["n"],
        inversions=screen["inversions"],
        inversion_pct=screen["inversion_pct"],
        retention_pct=retention["retention_pct"],
        retained_tCO2e=retention["retained_tCO2e"],
        stands=data["stands"],
        matches=data["matches"],
        vm0047_eligible=data["vm0047_eligible"],
        projects=[
            dict(
                id=p["id"],
                country=p["country"],
                signed_refit_tCO2e=p["signed_refit_tCO2e"],
                retained_tCO2e=p[design],
            )
            for p in data["projects"]
        ],
        intervals=series,
        natural_hits=sum(x["natural_trigger"] for x in series),
        false_significance_count=sum(
            x["trigger"] and not x["natural_trigger"] for x in series
        ),
    )


def historical_backtest(
    case="carb_2020_2021",
    *,
    fire_frequency_multiplier=1.0,
    spatial_buffer_surcharge_pct=0.0,
    meter_tolerance_pct=2.0,
    consecutive_trigger_days=7,
    dual_chloride_trigger=False,
    plantation_contamination_pct=25.0,
    calibration_mode="m4_4plot",
):
    """Replay one study. Percentage parameters use points, e.g. 25 for 25%."""
    if not isinstance(case, str) or case not in HISTORICAL_BACKTESTS:
        raise ValueError("Unknown historical case")
    bounded("fire_frequency_multiplier", fire_frequency_multiplier, 1, 4)
    bounded("spatial_buffer_surcharge_pct", spatial_buffer_surcharge_pct, 0, 100)
    bounded("meter_tolerance_pct", meter_tolerance_pct, 1, 5)
    bounded("consecutive_trigger_days", consecutive_trigger_days, 3, 14, integer=True)
    bounded("plantation_contamination_pct", plantation_contamination_pct, 0, 50)
    if type(dual_chloride_trigger) is not bool:
        raise ValueError("dual_chloride_trigger must be boolean")
    if calibration_mode not in ("uncalibrated_gedi", "m4_4plot"):
        raise ValueError("Unknown calibration mode")
    data = HISTORICAL_BACKTESTS[case]
    if case == "carb_2020_2021":
        result = _fire(data, fire_frequency_multiplier, spatial_buffer_surcharge_pct)
    elif case == "water_oot_2022":
        result = _water(
            data, meter_tolerance_pct, consecutive_trigger_days, dual_chloride_trigger
        )
    else:
        result = _forest(data, plantation_contamination_pct, calibration_mode)
    return deepcopy(dict(case=case, boundary=data["boundary"], **result))
