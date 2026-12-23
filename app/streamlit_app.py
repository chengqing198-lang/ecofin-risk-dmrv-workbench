"""Interactive underwriting dashboard."""

import json

import pandas as pd
import streamlit as st

from ecofin_workbench import BENCHMARKS, CONFIG
from ecofin_workbench.cli import report

st.set_page_config(page_title="EcoFin Risk & dMRV", layout="wide")
st.title("EcoFin Risk & dMRV Underwriting Workbench")
st.caption(CONFIG["notice"] + " Historical replays use separate study windows.")
forest, water, finance, historical = st.tabs(
    [
        "Carbon dMRV & VCM",
        "Hydro-drought EP & treaty",
        "NGFS credit stress",
        "Historical replays",
    ]
)


def metrics(items):
    for col, (name, value) in zip(st.columns(len(items)), items.items()):
        col.metric(name, value)


def download(sheet):
    st.download_button(
        "Export JSON tear sheet",
        json.dumps(sheet, indent=2, allow_nan=False),
        sheet["model"] + ".json",
        "application/json",
        key=sheet["model"],
    )


def tail(risk):
    g, c = risk["gross"], risk["ceded"]
    st.subheader("Annual loss by return period")
    metrics(
        {
            k: f"${g[v]:,.0f}"
            for k, v in [
                ("Gross AAL", "aal"),
                ("100y PML", "pml_100"),
                ("250y PML", "pml_250"),
                ("TVaR 99%", "tvar_99"),
            ]
        }
    )
    st.line_chart(
        pd.DataFrame(
            {"OEP": g["oep"], "AEP": g["aep"], "Ceded AEP": c["aep"]},
            index=g["periods"],
        ),
        x_label="Return period (years)",
        y_label="USD",
    )
    metrics(
        {
            k: f"${c[v]:,.0f}"
            for k, v in [
                ("Ceded AAL", "aal"),
                ("SD premium", "sd_premium"),
                ("Wang premium", "wang_premium"),
            ]
        }
    )


with forest:
    left, right = st.columns([1, 2])
    with left:
        name = st.selectbox("Forest cohort", list(CONFIG["carbon"]))
        p = CONFIG["carbon"][name].copy()
        p["area_ha"] = st.number_input(
            "Area (ha)", 0.01, 1e8, float(p["area_ha"]), key=name + "ha"
        )
        poly = st.text_area("GeoJSON Polygon overrides area", key=name + "poly")
        p["plots"] = st.slider(
            "Calibration plots", 0, 100, p["plots"], key=name + "plots"
        )
        p["swath"] = st.slider(
            "LiDAR swath (%)", 0, 100, p["swath"], key=name + "swath"
        )
        p["price"] = st.number_input(
            "Carbon price ($/t)", 0, 10000, p["price"], key=name + "price"
        )
        standards = list(CONFIG["standards"])
        p["standard"] = st.selectbox(
            "Standard proxy",
            standards,
            index=standards.index(p["standard"]),
            key=name + "rule",
        )
        p["kernel"] = st.selectbox("Kernel", ["exponential", "spherical"])
        p.update(
            ccp=st.checkbox("ICVCM CCP assumed", True),
            ca=st.checkbox("Art. 6.2 CA + voluntary 2% / 5%"),
            corsia=st.checkbox("CORSIA buyer requires CA"),
        )
    with right:
        try:
            sheet = report(
                "carbon", **p, geojson=json.loads(poly) if poly.strip() else None
            )
        except ValueError as exc:
            st.error(str(exc))
        else:
            r = sheet["results"]
            x = r["current"]
            metrics(
                {
                    "Eligible tCO₂e": f"{x['eligible']:,.0f}",
                    "5y NPV": f"${x['npv']:,.0f}",
                    "Annual ENGS": f"${x['engs']:,.0f}",
                }
            )
            st.caption(
                f"{r['area_ha']:,.2f} ha · {r['agb_mg_ha']:.2f} Mg/ha · {r['flux_tco2e_ha']:.2f} tCO₂e/ha/yr · {x['buffer']:,.0f} buffered"
            )
            st.bar_chart(
                pd.DataFrame(
                    {"Relative SE (%)": [100 * x["naive_se"], 100 * x["se"]]},
                    index=["Independent", "Spatial"],
                )
            )
            st.line_chart(
                pd.DataFrame(r["frontier"]),
                x="cost",
                y="se",
                x_label="Monitoring spend ($)",
                y_label="Relative SE",
            )
            best = r["optimal"]
            st.write(
                f"Maximum grid NPV at {best['plots']} plots and {best['swath']}% swath."
            )
            tail(r["reversal"])
            download(sheet)
with water:
    left, right = st.columns([1, 2])
    with left:
        name = st.selectbox("Hydrology cohort", list(CONFIG["hydro"]))
        p = CONFIG["hydro"][name].copy()
        for k, label in [
            ("exposure", "Exposure"),
            ("attachment", "Attachment"),
            ("limit", "Limit"),
        ]:
            p[k] = st.number_input(
                label + " ($)", 1 if k == "exposure" else 0, 10**12, p[k], key=name + k
            )
        p["dor"] = st.slider(
            "Degree of regulation", 0.0, 2.0, p["dor"], key=name + "dor"
        )
        p["threshold"] = st.slider(
            "Shortage fraction", 0.0, 1.0, p["threshold"], key=name + "threshold"
        )
        p["tolerance"] = st.slider(
            "Meter tolerance (±%)", 1, 5, p["tolerance"], key=name + "tol"
        )
        p["coinsurance"] = st.slider("Coinsurance", 0.0, 1.0, 0.9)
        p["load"] = st.slider("Risk load", 0.0, 1.0, 0.18)
        p["years"] = st.selectbox("Simulated years (0 for exact)", [0, 10000, 100000])
    with right:
        sheet = report("hydro-ep", **p)
        tail(sheet["results"])
        st.subheader("Metering net value ($/year)")
        st.dataframe(pd.DataFrame(sheet["results"]["voi"]).T)
        st.caption(
            f"Full-menu W4 → W5 switches in the reference cohort · {BENCHMARKS['water']['menu_switch']} of 180"
        )
        download(sheet)
with finance:
    left, right = st.columns([1, 2])
    with left:
        scenario = st.selectbox("NGFS narrative", list(CONFIG["credit"]))
        p = CONFIG["borrower"].copy()
        for k, label in [
            ("assets", "Assets ($)"),
            ("debt", "Debt face ($)"),
            ("ebitda", "EBITDA ($)"),
            ("emissions", "Scope 1+2+3 FLAG (tCO₂e)"),
            ("physical_aal", "Physical AAL ($)"),
        ]:
            p[k] = st.number_input(
                label, 0 if k in ("emissions", "physical_aal") else 1, 10**12, p[k]
            )
        p["volatility"] = st.slider("Asset volatility", 0.01, 1.0, 0.24)
        p["hedge"] = st.slider("CCP offset hedge", 0.0, 1.0, 0.2)
    with right:
        sheet = report("credit-risk", scenario=scenario, **p)
        r = sheet["results"]
        x = r["stressed"]
        metrics(
            {
                "DD": f"{x['dd']:.2f}",
                "PD": f"{x['pd']:.2%}",
                "LGD": f"{x['lgd']:.2%}",
                "Δ ECL": f"{x['delta_bps']:.1f} bp",
            }
        )
        df = pd.DataFrame({"Baseline": r["baseline"], **r["scenarios"]}).T.fillna(0)
        st.bar_chart(df["pd_bps"], y_label="PD (bp)")
        st.dataframe(
            df[["dd", "pd_bps", "lgd", "ecl", "climate_var_99", "ebitda_after"]]
        )
        download(sheet)

with historical:
    cases = {
        "1 · CARB wildfire buffer, 2020–21": "carb_2020_2021",
        "3 · ResOpsUS and Qiantang saltwater, 2022": "water_oot_2022",
        "2 · Xishuangbanna EUDR and La Selva VM0047": "eudr_vm0047",
    }
    left, right = st.columns([1, 2])
    with left:
        case = cases[st.selectbox("Historical event", list(cases), key="replay_case")]
        if case == "carb_2020_2021":
            inputs = dict(
                fire_frequency_multiplier=st.slider(
                    "Post-2019 fire frequency (×)", 1.0, 4.0, 1.0, 0.1
                ),
                spatial_buffer_surcharge_pct=st.slider(
                    "Spatial surcharge (% of frozen gross)", 0.0, 100.0, 0.0, 0.1
                ),
            )
            st.caption(
                "Frequency scales the stress requirement, AAL and rare-event probabilities linearly."
            )
        elif case == "water_oot_2022":
            inputs = dict(
                meter_tolerance_pct=st.slider(
                    "Intake tolerance (±%)", 1.0, 5.0, 2.0, 0.1
                ),
                consecutive_trigger_days=st.slider("Consecutive low days", 3, 14, 7),
                dual_chloride_trigger=st.checkbox("Dual chloride rider"),
            )
            st.caption(
                "The rider assumes both a chloride breach and a logged pumping restriction each audit day."
            )
        else:
            inputs = dict(
                calibration_mode=st.selectbox(
                    "Calibration",
                    ["m4_4plot", "uncalibrated_gedi"],
                    format_func={
                        "m4_4plot": "M4 + four plots",
                        "uncalibrated_gedi": "Uncalibrated GEDI",
                    }.__getitem__,
                ),
                plantation_contamination_pct=st.slider(
                    "Rubber in donor pool (%)", 0, 50, 25
                ),
            )
            st.caption("The donor mixture applies only to the La Selva placebo.")
        sheet = report("historical-backtest", case=case, **inputs)
        r = sheet["results"]
        download(sheet)
    with right:
        if case == "carb_2020_2021":
            metrics(
                {
                    "Adjusted buffer": f"{r['adjusted_buffer']:,.0f}",
                    "Observed shortfall": f"{r['shortfall']:,.0f}",
                    "Stress shortfall": f"{r['stressed_shortfall']:,.0f}",
                }
            )
            st.caption(
                f"85 projects frozen at end-2019 · {r['fire_retirements']:,} later fire-related debits · {r['paid_2020_2021']:,} paid in 2020–21 for an earlier fire"
            )
            st.bar_chart(
                pd.DataFrame(
                    {
                        m["copula"]: [m["annual"][f"AEP_{n}"] for n in (50, 100, 250)]
                        for m in r["models"].values()
                    },
                    index=["50y", "100y", "250y"],
                ),
                stack=False,
                y_label="Annual aggregate loss (credits)",
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Model": m["copula"],
                            "Range km": m["range_km"],
                            "Stressed AAL": m["stressed_aal"],
                            "Frozen 2y EP": m["two_year"]["empirical_p"],
                            "Stress 2y EP": m["stressed_two_year_ep"],
                        }
                        for m in r["models"].values()
                    ]
                )
            )
            st.dataframe(
                pd.DataFrame(r["projects"]).sort_values(
                    "crisis_retired", ascending=False
                )
            )
        elif case == "water_oot_2022":
            metrics(
                {
                    "Meter rejections": f"{len(r['rejected_months'])}/12",
                    "Flow trigger days": r["trigger_days"],
                    "Oct 28–30 scenario gap": f"{r['conditional_gap_days']}/3",
                }
            )
            st.caption(
                f"Flow alone misses {r['flow_gap_days']} audit days · index CNY {r['index_cny']:,.2f} · first trigger {r['first_trigger']}"
            )
            df = pd.DataFrame(r["months"]).set_index("month")
            st.line_chart(
                df[["inflow_MCM", "norm_inflow_MCM"]],
                y_label="Hangzhou inflow (million m³)",
            )
            st.dataframe(df)
            st.subheader("ResOpsUS · 180 held-out dams")
            st.write(
                f"Router vs W5 +${r['router_gain_usd_yr']:,.0f}/dam/year · {r['hidden_shortage_days']:,} short days hidden by monthly netting"
            )
            st.caption(
                "Western 2012–16 peaks by daily payout in years with full annual coverage and ≥30 short days"
            )
            st.dataframe(pd.DataFrame(r["western_peaks"]))
            st.caption(
                "14 small dams · 10 negative W5 results, including 5 with positive savings below the fee"
            )
            st.dataframe(pd.DataFrame(r["dams"]).sort_values("Q_train_MCM"))
        else:
            metrics(
                {
                    "Inversions": f"{r['inversion_pct']:.2f}%",
                    "REDD+ retained": f"{r['retained_tCO2e']/1e6:.2f} Mt",
                    "Induced flags": f"{r['false_significance_count']}/11",
                }
            )
            st.caption(
                f"{r['inversions']} of 1,529 mapped pairs · {r['retention_pct']:.2f}% retained · {r['natural_hits']} clean flags"
            )
            df = pd.DataFrame(r["intervals"]).set_index("year")
            st.line_chart(
                df[["static_gap", "natural_gap", "mixed_gap"]],
                y_label="Annual placebo gap (tCO₂e/ha)",
            )
            st.dataframe(df)
            st.caption("Liu harvest stands · Mg AGB/ha")
            st.dataframe(pd.DataFrame(r["stands"]))
            st.caption("REDD+ project ledger · proxy tCO₂e")
            st.dataframe(pd.DataFrame(r["projects"]))
        st.subheader("Residual Basis Risk & Evidence Boundary")
        st.warning(r["boundary"])
