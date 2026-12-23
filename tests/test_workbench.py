"""Mathematical contracts, benchmark integrity and cross-runtime checks."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ecofin_workbench import BENCHMARKS, CONFIG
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
    assert data == dict(benchmarks=BENCHMARKS, config=CONFIG)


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
            for model in ["carbon", "hydro-ep", "credit-risk"]:
                path = "/underwrite/" + model
                assert (await client.post(path, json={})).json() == report(model)
                assert (await client.post(path, json={"typo": 1})).status_code == 422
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
