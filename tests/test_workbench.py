"""Mathematical contracts, benchmark integrity and cross-runtime checks."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ecofin_workbench import BENCHMARKS, CONFIG, HISTORICAL_BACKTESTS, __version__
from ecofin_workbench.historical_backtests import historical_backtest
from ecofin_workbench.carbon_dmrv import (
    biomass,
    carbon,
    deductions,
    polygon_area,
    spatial_variance,
)
from ecofin_workbench.cli import report
from ecofin_workbench.credit_climate_risk import credit, merton
from ecofin_workbench.oasis_ep import (
    catalogue,
    hydro,
    layer,
    reversal,
    summarize,
    year_loss_table,
)

ROOT = Path(__file__).resolve().parents[1]
SQUARE = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
POLY = {"type": "Polygon", "coordinates": [SQUARE]}


def test_polygon_and_winding():
    assert polygon_area(POLY) == pytest.approx(1236371.8, rel=1e-5)
    assert polygon_area(
        {"type": "Feature", "geometry": dict(POLY, coordinates=[SQUARE[::-1]])}
    ) == polygon_area(POLY)


def test_holes():
    hole = [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75], [0.25, 0.25]]
    assert polygon_area(dict(POLY, coordinates=[SQUARE, hole])) / polygon_area(
        POLY
    ) == pytest.approx(0.75, abs=1e-5)


def test_dateline():
    p = dict(POLY, coordinates=[[[179, 0], [-180, 0], [-180, 1], [179, 1], [179, 0]]])
    assert polygon_area(p) == pytest.approx(polygon_area(POLY))


@pytest.mark.parametrize(
    "g",
    [
        {},
        None,
        dict(POLY, coordinates=[SQUARE[:-1]]),
        dict(POLY, coordinates=[[[181, 1]] * 4]),
        dict(POLY, coordinates=[SQUARE, SQUARE]),
    ],
)
def test_reject_bad_geometry(g):
    with pytest.raises(ValueError):
        polygon_area(g)


@pytest.mark.parametrize("kernel", ["spherical", "exponential"])
def test_covariance_bounds(kernel):
    values = [
        spatial_variance(1e5, 3, r, kernel) for r in (0, 1e-10, 1, 304, 714.5, 1e8)
    ]
    assert values[0] == pytest.approx(9 / 1e5)
    assert values[1] == pytest.approx(values[0])
    assert all(np.diff(values) >= 0)
    assert values[-1] == pytest.approx(9, rel=1e-5)


def test_single_pixel():
    assert spatial_variance(1, 3) == 9


def test_factorization():
    assert biomass(0.927, 1.437 / 0.927, 0.01, 0.02)["agb_mg_ha"] == pytest.approx(
        1.437
    )
    assert carbon(growth=0.001)["current"]["eligible"] == 0


@pytest.mark.parametrize("std", CONFIG["standards"])
def test_credit_conservation(std):
    r = deductions(100, 0.15, std, ca=True)
    base = r["issued"] - r["buffer"]
    assert r["omge"] == pytest.approx(0.02 * base)
    assert r["sop"] == pytest.approx(0.05 * base)
    assert r["net"] == pytest.approx(0.93 * base)
    assert 0 <= r["net"] <= r["issued"] <= 100


def test_buyer_gate():
    assert deductions(100, 0, corsia=True)["eligible"] == 0
    assert deductions(100, 0, ccp=False)["ccp_units"] == 0


def test_frontier():
    c = carbon()
    assert all(np.diff([r["cost"] for r in c["frontier"]]) > 0)
    assert all(np.diff([r["se"] for r in c["frontier"]]) < 0)
    assert c["optimal"]["npv"] >= c["current"]["npv"]
    assert carbon(plots=0, swath=0)["current"]["engs"] == 0


def test_excess_layer():
    assert np.allclose(layer([0, 5, 10, 20, 35], 5, 15, 0.8), [0, 0, 4, 12, 12])
    assert np.max(layer(np.arange(1000), 50, 40, 0.25)) <= 10


@pytest.mark.parametrize("years", [0, 5000])
def test_ylt(years):
    t = year_loss_table(0.31, 120, 200, attachment=5, limit=50, years=years)
    assert len(t) == (years or 17**3)
    assert t.weight.sum() == pytest.approx(1)
    assert (t.ceded_aggregate <= t["aggregate"]).all()
    for ceded in [True, False]:
        r = summarize(t, ceded)
        assert np.all(np.array(r["oep"]) <= r["aep"])
        assert np.all(np.diff(r["oep"]) >= 0) and np.all(np.diff(r["aep"]) >= 0)
        assert r["tvar_99"] >= r["pml_100"] - 1e-7
        assert r["wang_premium"] >= r["aal"]
        assert r["sd_premium"] >= r["aal"]


def test_first_moment():
    x, p = catalogue(0.2, 500, 2000)
    t = year_loss_table(0.2, 500, 2000)
    assert summarize(t)["aal"] == pytest.approx(3 * x @ p)
    assert summarize(t, load=0)["wang_premium"] == pytest.approx(3 * x @ p)


def test_seed_and_convergence():
    t = year_loss_table(0.3, 50, 200, years=60000)
    pd.testing.assert_frame_equal(t, year_loss_table(0.3, 50, 200, years=60000))
    assert summarize(t)["aal"] == pytest.approx(
        summarize(year_loss_table(0.3, 50, 200))["aal"], rel=0.03
    )


def test_quantile_atom():
    t = pd.DataFrame(
        {"occurrence": [0, 100], "aggregate": [0, 100], "weight": [0.995, 0.005]}
    )
    assert summarize(t)["tvar_99"] == pytest.approx(50)
    assert summarize(t)["pml_100"] == 0


def test_buffer_protects():
    assert reversal(1e6, 0.3)["ceded"]["aal"] < reversal(1e6, 0.1)["ceded"]["aal"]


def test_storage_and_meter():
    assert hydro(dor=0.8)["gross"]["aal"] < hydro(dor=0)["gross"]["aal"]
    a, b = hydro(tolerance=3), hydro(tolerance=4)
    assert a["gross"] == b["gross"]
    assert b["voi"]["R_W3"]["increment"] > a["voi"]["R_W3"]["increment"]
    assert a["voi"]["R_W1"]["increment"] == pytest.approx(-20600)


def test_merton_midpoint():
    assert merton(100, 100, 0.2, 0.02)[1] == pytest.approx(0.5)


def test_stress_direction():
    r = credit()["stressed"]
    assert credit(emissions=250000)["stressed"]["pd"] > r["pd"]
    assert credit(physical_aal=8e6)["stressed"]["pd"] > r["pd"]
    assert credit(hedge=1)["stressed"]["pd"] < r["pd"]
    assert r["lgd"] > credit()["baseline"]["lgd"]
    assert r["delta_bps"] > 0


def test_no_shock():
    r = credit(emissions=0, physical_aal=0)
    assert r["stressed"]["delta_bps"] == r["stressed"]["dd_shift"] == 0


@pytest.mark.parametrize(
    "fn,params",
    [
        (carbon, dict(price=np.nan)),
        (hydro, dict(dor=np.inf)),
        (hydro, dict(tolerance=0)),
        (credit, dict(assets=0)),
        (credit, dict(volatility=0)),
        (carbon, dict(plots=-1)),
        (hydro, dict(years=2.5)),
    ],
)
def test_fail_closed(fn, params):
    with pytest.raises(ValueError):
        fn(**params)


def test_finite_json():
    for r in [
        credit(ebitda=1),
        carbon(price=0),
        hydro(threshold=1),
        hydro(limit=0),
        credit(volatility=0.001),
    ]:
        json.dumps(r, allow_nan=False)


def test_data_snapshot():
    assert BENCHMARKS == json.loads(
        (ROOT / "data/audited_benchmarks.json").read_bytes()
    )
    assert BENCHMARKS["water"]["menu_switch"] == 163
    assert BENCHMARKS["flux"]["blocks"] == 395
    assert (
        sum(x["n"] for x in BENCHMARKS["caravan"]["bins"] if x["regime"] == "flat_u50")
        == 2478
    )
    data = json.loads(
        (ROOT / "docs/data.js")
        .read_text(encoding="utf-8")
        .split(" = ", 1)[1]
        .strip()
        .rstrip(";")
    )
    assert data == dict(
        benchmarks=BENCHMARKS, config=CONFIG, historical_backtests=HISTORICAL_BACKTESTS
    )
    raw = (ROOT / "data/historical_backtests.json").read_bytes()
    assert raw == (ROOT / "src/ecofin_workbench/historical_backtests.json").read_bytes()
    assert json.loads(raw) == HISTORICAL_BACKTESTS


def test_cli(capsys, monkeypatch):
    from ecofin_workbench.cli import main

    monkeypatch.setattr(sys, "argv", ["ecofin", "carbon", "--params", '{"plots": 12}'])
    main()
    assert json.loads(capsys.readouterr().out)["inputs"]["plots"] == 12


def test_api():
    pytest.importorskip("fastapi")
    import asyncio

    import httpx

    from app.api import app

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            for model in ["carbon", "hydro-ep", "credit-risk", "historical-backtest"]:
                path = "/underwrite/" + model
                assert (await client.post(path, json={})).json() == report(model)
                assert (await client.post(path, json={"typo": 1})).status_code == 422
            path = "/underwrite/historical-backtest"
            for params in REPLAYS:
                response = await client.post(path, json=params)
                assert response.status_code == 200
                assert response.json() == report("historical-backtest", **params)
            for params in BAD_REPLAYS:
                assert (await client.post(path, json=params)).status_code == 422
            assert (
                await client.post("/underwrite/carbon", json={"geojson": POLY})
            ).status_code == 200
            assert (
                await client.post("/underwrite/carbon", json={"geojson": {}})
            ).status_code == 422
            assert (
                await client.post("/underwrite/hydro-ep", json={"tolerance": 6})
            ).status_code == 422

    asyncio.run(run())


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for browser parity")
def test_browser_parity():
    cases = [
        report("carbon", **p, ca=True, corsia=True) for p in CONFIG["carbon"].values()
    ]
    cases += [
        report("carbon", kernel="spherical", geojson=POLY),
        report("carbon", price=0),
    ]
    cases += [report("hydro-ep", **p) for p in CONFIG["hydro"].values()]
    cases += [
        report("hydro-ep", load=0.35, threshold=1),
        report("hydro-ep", load=0.31, coinsurance=0.5),
    ]
    cases += [report("credit-risk", scenario=s) for s in CONFIG["credit"]]
    cases += [
        report(
            "credit-risk",
            assets=5e8,
            debt=1e8,
            volatility=0.20,
            emissions=0,
            physical_aal=0,
        )
    ]
    js = """require('./docs/data.js');require('./docs/engine.js');
    const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));
    console.log(JSON.stringify(cases.map(r=>EcoEngine[r.model](r.inputs))))"""
    out = subprocess.run(
        ["node", "-e", js],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
    )

    def check(actual, expected):
        if isinstance(expected, dict):
            assert actual.keys() == expected.keys()
            for k, v in expected.items():
                check(actual[k], v)
        elif isinstance(expected, list):
            for a, b in zip(actual, expected, strict=True):
                check(a, b)
        elif isinstance(expected, str):
            assert actual == expected
        elif expected != 0 and abs(expected) < 1e-8:
            assert actual == pytest.approx(expected, rel=1e-6, abs=1e-20)
        else:
            assert actual == pytest.approx(expected, rel=1e-8, abs=1e-6)

    for actual, case in zip(json.loads(out.stdout), cases, strict=True):
        check(actual, case["results"])


REPLAYS = [
    {},
    dict(
        case="carb_2020_2021",
        fire_frequency_multiplier=2.7,
        spatial_buffer_surcharge_pct=1.3,
    ),
    dict(
        case="carb_2020_2021",
        fire_frequency_multiplier=4,
        spatial_buffer_surcharge_pct=100,
    ),
    dict(case="water_oot_2022"),
    dict(case="water_oot_2022", meter_tolerance_pct=5, consecutive_trigger_days=3),
    dict(
        case="water_oot_2022",
        meter_tolerance_pct=1,
        consecutive_trigger_days=14,
        dual_chloride_trigger=True,
    ),
    dict(case="eudr_vm0047"),
    dict(
        case="eudr_vm0047",
        plantation_contamination_pct=0,
        calibration_mode="uncalibrated_gedi",
    ),
    dict(case="eudr_vm0047", plantation_contamination_pct=12.35),
    dict(case="eudr_vm0047", plantation_contamination_pct=50),
]
BAD_REPLAYS = [
    dict(case="typo"),
    dict(case=None),
    dict(calibration_mode="field4"),
    dict(fire_frequency_multiplier=0.99),
    dict(fire_frequency_multiplier=4.1),
    dict(spatial_buffer_surcharge_pct=-1),
    dict(spatial_buffer_surcharge_pct=101),
    dict(meter_tolerance_pct=0.9),
    dict(meter_tolerance_pct=5.01),
    dict(meter_tolerance_pct="2"),
    dict(consecutive_trigger_days=2),
    dict(consecutive_trigger_days=15),
    dict(consecutive_trigger_days=3.5),
    dict(dual_chloride_trigger=1),
    dict(dual_chloride_trigger="false"),
    dict(plantation_contamination_pct=-1),
    dict(plantation_contamination_pct=51),
    dict(plantation_contamination_pct=True),
]


def test_fire_clocks_and_stress():
    r = historical_backtest()
    assert __version__ == "1.1.0"
    assert len(r["projects"]) == 85 and r["portfolio"]["gross"] == 120648473
    assert r["paid_2020_2021"] == 276867
    assert r["fire_retirements"] == 4539523
    assert r["shortfall"] == pytest.approx(884411.4254)
    rows = {p["project_id"]: p["crisis_retired"] for p in r["projects"]}
    assert [rows[k] for k in ("ACR255", "ACR260", "ACR273", "CAR1102")] == [
        3183617,
        None,
        1145363,
        210543,
    ]
    assert [m["two_year"]["empirical_p"] for m in r["models"].values()] == [
        0.00296,
        0.00417,
        0.00474,
    ]
    for key, m in r["models"].items():
        assert m["range_km"] == (0 if key == "A" else 714.5)
        assert m["annual"]["AEP_100"] < m["two_year"]["VaR99"] < r["fire_retirements"]
        for curve in m["EP"].values():
            assert all(x["p_ge"] == x["count_ge"] / 200000 for x in curve)
    stress = historical_backtest(
        fire_frequency_multiplier=2, spatial_buffer_surcharge_pct=1
    )
    assert stress["adjusted_buffer"] == pytest.approx(3655111.5746 + 1206484.73)
    assert (
        stress["shortfall"] == 0 and stress["fire_retirements"] == r["fire_retirements"]
    )
    assert stress["stressed_shortfall"] == 2 * 4539523 - stress["adjusted_buffer"]
    assert stress["models"]["C"]["stressed_two_year_ep"] == 0.00948


def test_daily_threshold_and_conditional_rider():
    r = historical_backtest("water_oot_2022")
    assert len(r["dams"]) == 180 and len(r["small_ids"]) == 14
    assert (
        round(r["router_gain_usd_yr"]) == 171657 and r["hidden_shortage_days"] == 97956
    )
    assert [
        d["DAM_ID"]
        for d in r["dams"]
        if d["DAM_ID"] in r["small_ids"] and d["RW2_W5_trap"]
    ] == [524, 882, 969, 974, 1028]
    assert any(
        d["DAM_ID"] == 132 and d["year"] == 2014 and d["shortage_days"] == 195
        for d in r["western_peaks"]
    )
    assert r["rejected_months"] == [2, 3, 4, 5, 6, 7, 8, 9, 11]
    assert r["constant_minus5_rejections"] == r["constant_plus5_rejections"] == 12
    assert r["trigger_days"] == 65 and r["first_trigger"] == "2022-07-31"
    assert round(r["index_cny"], 2) == 28390335.24
    for m, ref in zip(
        r["months"], HISTORICAL_BACKTESTS[r["case"]]["months"], strict=True
    ):
        assert m["trigger_days"] == ref["trigger"]
        assert m["index_cny"] == pytest.approx(ref["index_cny"])
    assert r["flow_gap_days"] == r["conditional_gap_days"] == 3
    quick = historical_backtest(
        "water_oot_2022", consecutive_trigger_days=3, meter_tolerance_pct=5
    )
    assert quick["rejected_months"] == []
    assert (
        quick["constant_minus5_rejections"] == quick["constant_plus5_rejections"] == 0
    )
    assert quick["flow_gap_days"] == 2 and quick["trigger_days"] > 65
    dual = historical_backtest("water_oot_2022", dual_chloride_trigger=True)
    assert dual["flow_gap_days"] == 3 and dual["conditional_gap_days"] == 0
    assert dual["chloride_payout"] is None and dual["index_cny"] == r["index_cny"]


def test_plantation_placebo():
    clean = historical_backtest(
        "eudr_vm0047",
        calibration_mode="uncalibrated_gedi",
        plantation_contamination_pct=0,
    )
    assert clean["inversions"] == 999 and clean["retained_tCO2e"] == 0
    assert clean["false_significance_count"] == 0
    assert all(i["natural_gap"] == i["mixed_gap"] for i in clean["intervals"])
    r = historical_backtest("eudr_vm0047")
    assert r["inversions"] == 283 and r["pair_count"] == 1529
    assert r["retained_tCO2e"] == 59383553.1017683
    assert len(r["stands"]) == 5 and len(r["projects"]) == 52
    assert sum(x["retained_tCO2e"] for x in r["projects"]) == pytest.approx(
        r["retained_tCO2e"]
    )
    assert not r["vm0047_eligible"] and r["natural_hits"] == 0
    assert r["false_significance_count"] == 9 and len(r["intervals"]) == 11
    for x, ref in zip(
        r["intervals"], HISTORICAL_BACKTESTS[r["case"]]["intervals"], strict=True
    ):
        assert x["mixed_gap"] == ref["mixed_gap_tCO2e_ha"]
        assert x["mixed_z"] == ref["mixed_Z"]
        assert x["trigger"] == ref["mixed_trigger"]


@pytest.mark.parametrize(
    "params",
    BAD_REPLAYS
    + [dict(meter_tolerance_pct=np.nan), dict(fire_frequency_multiplier=np.inf)],
)
def test_historical_bounds(params):
    with pytest.raises(ValueError):
        historical_backtest(**params)


@pytest.mark.parametrize("params", REPLAYS)
def test_replay_cli(params, capsys, monkeypatch):
    from ecofin_workbench.cli import main

    monkeypatch.setattr(
        sys, "argv", ["ecofin", "historical-backtest", "--params", json.dumps(params)]
    )
    main()
    assert json.loads(capsys.readouterr().out) == report(
        "historical-backtest", **params
    )


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for browser parity")
def test_historical_exact_parity():
    params = REPLAYS + [
        dict(case="water_oot_2022", consecutive_trigger_days=i, meter_tolerance_pct=3.3)
        for i in range(3, 15)
    ]
    js = """require('./docs/data.js');require('./docs/engine.js');
    const [params,invalid]=JSON.parse(require('fs').readFileSync(0,'utf8'));
    const run=EcoEngine['historical-backtest'];
    for (const input of [...invalid,{case:"constructor"},{typo:true},{meter_tolerance_pct:NaN}]) {
      require('assert').throws(()=>run(input));
    }
    process.stdout.write(JSON.stringify(params.map(run)));"""
    out = subprocess.run(
        ["node", "-e", js],
        cwd=ROOT,
        input=json.dumps([params, BAD_REPLAYS]),
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    for p, actual in zip(params, json.loads(out.stdout), strict=True):
        assert actual == historical_backtest(**p)
