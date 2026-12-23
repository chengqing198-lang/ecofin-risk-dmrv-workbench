"""Run with uvicorn app.api:app from the repository root."""

from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ecofin_workbench import __version__
from ecofin_workbench.cli import report

app = FastAPI(title="EcoFin Risk & dMRV", version=__version__)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


class Simulation(Request):
    years: int = Field(0, ge=0, le=100000)
    seed: int = Field(42, ge=0, le=2**32 - 1)


class Carbon(Simulation):
    area_ha: float = Field(10000, ge=0.01, le=1e8)
    plots: int = Field(4, ge=0, le=1000)
    swath: float = Field(15, ge=0, le=100)
    price: float = Field(45, ge=0, le=10000)
    standard: Literal["VM0047", "ART-TREES", "CCER", "CARB"] = "VM0047"
    ccp: bool = True
    ca: bool = False
    corsia: bool = False
    agb: float = 180
    density_ratio: float = 1.437 / 0.927
    growth: float = 0.038
    mortality: float = 0.014
    kernel: Literal["exponential", "spherical"] = "exponential"
    geojson: dict | None = None


class Hydro(Simulation):
    dor: float = Field(0.25, ge=0, le=5)
    threshold: float = Field(0.12, ge=0, le=1)
    attachment: float = 2e6
    limit: float = 8e6
    tolerance: int = Field(2, ge=1, le=5)
    exposure: float = 4e7
    regime: Literal["flat_u50", "seas_urb_u50", "seas_irr_u50"] = "seas_urb_u50"
    coinsurance: float = Field(0.9, ge=0, le=1)
    load: float = Field(0.18, ge=0, le=2)


class Credit(Request):
    assets: float = 5e8
    debt: float = 3e8
    volatility: float = 0.24
    ebitda: float = 65e6
    emissions: float = 125000
    physical_aal: float = 42e5
    hedge: float = 0.2
    scenario: Literal["Net Zero 2050", "Delayed Transition", "Current Policies"] = (
        "Net Zero 2050"
    )


class HistoricalBacktest(Request):
    case: Literal["carb_2020_2021", "water_oot_2022", "eudr_vm0047"] = "carb_2020_2021"
    fire_frequency_multiplier: float = Field(1, ge=1, le=4)
    spatial_buffer_surcharge_pct: float = Field(0, ge=0, le=100)
    meter_tolerance_pct: float = Field(2, ge=1, le=5)
    consecutive_trigger_days: int = Field(7, ge=3, le=14)
    dual_chloride_trigger: bool = False
    plantation_contamination_pct: float = Field(25, ge=0, le=50)
    calibration_mode: Literal["uncalibrated_gedi", "m4_4plot"] = "m4_4plot"


def run(name, body):
    try:
        return report(name, **body.model_dump())
    except ValueError as e:
        raise HTTPException(422, detail=str(e)) from e


@app.post("/underwrite/carbon")
def underwrite_carbon(body: Carbon):
    return run("carbon", body)


@app.post("/underwrite/hydro-ep")
def underwrite_hydro(body: Hydro):
    return run("hydro-ep", body)


@app.post("/underwrite/credit-risk")
def underwrite_credit(body: Credit):
    return run("credit-risk", body)


@app.post("/underwrite/historical-backtest")
def underwrite_historical_backtest(body: HistoricalBacktest):
    return run("historical-backtest", body)
