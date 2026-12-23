"""Forest stock, spatial error and five-year monitoring economics."""

import math
from functools import lru_cache

import numpy as np

from . import BENCHMARKS, CONFIG, bounded
from .oasis_ep import reversal


def polygon_area(geojson):
    """Spherical trapezoids in hectares. Accept a simple Polygon or Feature."""
    g = geojson
    if isinstance(g, dict) and g.get("type") == "Feature":
        g = g.get("geometry")
    if not isinstance(g, dict) or g.get("type") != "Polygon":
        raise ValueError("Expected a GeoJSON Polygon")
    rings = g.get("coordinates")
    if not isinstance(rings, list) or not rings or len(rings) > 100:
        raise ValueError("Missing or excessive rings")
    total = 0
    for i, ring in enumerate(rings):
        if (
            not isinstance(ring, list)
            or not 4 <= len(ring) <= 50000
            or ring[0] != ring[-1]
        ):
            raise ValueError("Each ring needs at least four positions and must close")
        for pt in ring:
            if not isinstance(pt, list) or len(pt) not in (2, 3):
                raise ValueError("Expected longitude, latitude positions")
            bounded("longitude", pt[0], -180, 180)
            bounded("latitude", pt[1], -90, 90)
            if len(pt) == 3:
                bounded("altitude", pt[2], -1e7, 1e7)
        terms = []
        for a, b in zip(ring, ring[1:]):
            dl = math.radians((b[0] - a[0] + 180) % 360 - 180)
            terms.append(
                dl * (math.sin(math.radians(a[1])) + math.sin(math.radians(b[1])))
            )
        area = abs(math.fsum(terms)) * 6371008.8**2 / 20000
        if area <= 0:
            raise ValueError("Degenerate ring")
        total += area if not i else -area
    if total <= 0:
        raise ValueError("Holes exceed the exterior")
    return total


@lru_cache(maxsize=256)
def _correlation(area_ha, range_km, kernel):
    # |X1-X2| for two uniform unit coordinates has density 2(1-x).
    if not range_km:
        return 0.0
    x = (np.arange(32) + 0.5) / 32
    r = np.hypot(x[:, None], x) * math.sqrt(area_ha / 100) / range_km
    if kernel == "spherical":
        u = np.minimum(r, 1)
        values = 1 - 1.5 * u + 0.5 * u**3
    else:
        values = np.exp(-r)
    return float(np.sum(values * np.outer(1 - x, 1 - x)) / 256)


def spatial_variance(
    area_ha, pixel_sd, range_km=714.5, kernel="exponential", pixel_ha=1
):
    """Variance of the area mean with the diagonal handled exactly."""
    bounded("area_ha", area_ha, 0.01, 1e9)
    bounded("pixel_sd", pixel_sd, 0, 1e12)
    bounded("range_km", range_km, 0, 1e9)
    bounded("pixel_ha", pixel_ha, 1e-8, 1e9)
    if kernel not in ("spherical", "exponential"):
        raise ValueError("Unknown kernel")
    inv_n = min(1, pixel_ha / area_ha)
    return pixel_sd**2 * (inv_n + (1 - inv_n) * _correlation(area_ha, range_km, kernel))


def biomass(agb, density_ratio, growth, mortality):
    """Annual net dry biomass change converted with carbon fraction 0.47."""
    bounded("agb", agb, 0, 2000)
    bounded("density_ratio", density_ratio, 0.01, 5)
    bounded("growth", growth, 0, 1)
    bounded("mortality", mortality, 0, 1)
    corrected = agb * density_ratio
    return dict(
        agb_mg_ha=corrected,
        flux_tco2e_ha=corrected * (growth - mortality) * 0.47 * 44 / 12,
    )


def deductions(gross, relative_se, standard="VM0047", ccp=True, ca=False, corsia=False):
    """Illustrative desk assumptions, including voluntary CA-linked reserves."""
    bounded("gross", gross, 0, 1e16)
    bounded("relative_se", relative_se, 0, 100)
    if standard not in CONFIG["standards"] or not all(
        type(x) == bool for x in (ccp, ca, corsia)
    ):
        raise ValueError("Invalid standard or eligibility flag")
    threshold, slope, buffer = CONFIG["standards"][standard]
    haircut = min(1, slope * max(0, 1.645 * relative_se - threshold))
    issued = gross * (1 - haircut)
    base = issued * (1 - buffer)
    omge, sop = (0.02 * base, 0.05 * base) if ca else (0.0, 0.0)
    net = base - omge - sop
    return dict(
        gross=gross,
        uncertainty=haircut,
        issued=issued,
        buffer_rate=buffer,
        buffer=issued * buffer,
        omge=omge,
        sop=sop,
        net=net,
        ccp_units=net if ccp else 0,
        corsia_units=net if corsia and ca else 0,
        eligible=net if not corsia or ca else 0,
    )


def carbon(
    area_ha=10000,
    plots=4,
    swath=15,
    price=45,
    standard="VM0047",
    ccp=True,
    ca=False,
    corsia=False,
    agb=180,
    density_ratio=1.437 / 0.927,
    growth=0.038,
    mortality=0.014,
    kernel="exponential",
    geojson=None,
    years=0,
    seed=42,
):
    if geojson is not None:
        area_ha = polygon_area(geojson)
    bounded("area_ha", area_ha, 0.01, 1e8)
    bounded("plots", plots, 0, 1000, True)
    bounded("swath", swath, 0, 100)
    bounded("price", price, 0, 10000)
    stock = biomass(agb, density_ratio, growth, mortality)
    gross = max(0, area_ha * stock["flux_tco2e_ha"])
    flux = BENCHMARKS["flux"]
    var = sum(
        spatial_variance(area_ha, sd, flux[k + "_km"], kernel)
        for k, sd in [("mortality", 0.32), ("growth", 0.18)]
    )
    naive = math.sqrt((0.32**2 + 0.18**2) / max(1, area_ha))
    unit_price = (
        price * (1 + 0.08 * ccp + 0.04 * corsia)
        if type(ccp) == bool and type(corsia) == bool
        else price
    )
    annuity = sum(1.08 ** (-i) for i in range(1, 6))

    def design(n, s):
        factor = math.sqrt(1 + 0.5 * n + 0.045 * s)
        se = math.sqrt(var) / factor
        credits = deductions(gross, se, standard, ccp, ca, corsia)
        cost = 1500 * n + area_ha * (0.25 + 0.12 * s)
        cash = credits["eligible"] * unit_price
        return dict(
            plots=n,
            swath=s,
            cost=cost,
            se=se,
            naive_se=naive / factor,
            revenue=cash,
            npv=cash * annuity - cost,
            **credits,
        )

    base = design(0, 0)

    def evaluate(n, s):
        row = design(n, s)
        row["engs"] = (row["npv"] - base["npv"]) / annuity
        return row

    current = evaluate(plots, swath)
    choices = [
        evaluate(n, s)
        for n in sorted({0, 2, 4, 8, 12, 24, 48, plots})
        for s in sorted({0, 5, 15, 25, 50, 75, 100, swath})
    ]
    frontier = []
    for row in sorted(choices, key=lambda r: (r["cost"], r["se"])):
        if not frontier or row["se"] < frontier[-1]["se"]:
            frontier.append(row)
    tail = reversal(
        stock["agb_mg_ha"] * area_ha * 0.47 * 44 / 12 * price,
        current["buffer_rate"],
        years=years,
        seed=seed,
    )
    return dict(
        area_ha=area_ha,
        **stock,
        current=current,
        frontier=frontier,
        optimal=max(frontier, key=lambda r: r["npv"]),
        reversal=tail,
    )
