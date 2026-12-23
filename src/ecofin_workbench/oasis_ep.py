"""Independent seasonal event catalogue and weighted Oasis-style year losses."""

import numpy as np
import pandas as pd
from scipy.special import ndtr, ndtri

from . import BENCHMARKS, CONFIG, bounded


def layer(loss, attachment, limit, coinsurance=1.0):
    """Occurrence excess of loss. Unlimited reinstatements, share after limit."""
    bounded("attachment", attachment, 0, 1e18)
    bounded("limit", limit, 0, 1e18)
    bounded("coinsurance", coinsurance, 0, 1)
    x = np.asarray(loss, dtype=float)
    if not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("Loss must be finite and non-negative")
    return np.clip(x - attachment, 0, limit) * coinsurance


def catalogue(probability, scale, cap, trigger=0):
    """Sixteen exponential severity strata with extra resolution in the tail."""
    bounded("probability", probability, 0, 1)
    for k, x in [("scale", scale), ("cap", cap), ("trigger", trigger)]:
        bounded(k, x, 0, 1e18)
    edges = (np.arange(17) / 16) ** 2
    severity = -scale * np.log((edges[:-1] + edges[1:]) / 2)
    return np.r_[0, np.clip(severity - trigger, 0, cap)], np.r_[
        1 - probability, probability * np.diff(edges)
    ]


def year_loss_table(
    probability,
    scale,
    cap,
    trigger=0,
    *,
    attachment=0,
    limit=1e18,
    coinsurance=1.0,
    years=0,
    seed=42,
):
    """Enumerate the product measure or draw seeded years, including zero years."""
    bounded("years", years, 0, 1000000, True)
    bounded("seed", seed, 0, 2**32 - 1, True)
    losses, weights = catalogue(probability, scale, cap, trigger)
    if years:
        ix = np.random.default_rng(seed).choice(len(losses), size=(years, 3), p=weights)
        mass = np.full(years, 1 / years)
    else:
        ix = np.indices((len(losses),) * 3).reshape(3, -1).T
        mass = weights[ix].prod(axis=1)
    gross = losses[ix]
    ceded = layer(gross, attachment, limit, coinsurance)
    return pd.DataFrame(
        dict(
            year=np.arange(1, len(ix) + 1),
            weight=mass,
            occurrence=gross.max(axis=1),
            aggregate=gross.sum(axis=1),
            ceded_occurrence=ceded.max(axis=1),
            ceded_aggregate=ceded.sum(axis=1),
        )
    )


def _distribution(values, w):
    x, i = np.unique(values, return_inverse=True)
    mass = np.bincount(i.ravel(), weights=w)
    cdf = np.minimum(1, np.cumsum(mass) / mass.sum())
    cdf[-1] = 1
    return x, cdf


def summarize(table, ceded=False, load=0.18):
    """Generalized inverse quantiles. TVaR splits probability atoms at the cut."""
    bounded("load", load, 0, 2)
    prefix = "ceded_" if ceded else ""
    w, o, a = (
        table[["weight", prefix + "occurrence", prefix + "aggregate"]]
        .to_numpy(dtype=float)
        .T
    )
    if (
        not w.size
        or not np.isfinite([w, o, a]).all()
        or min(w) < 0
        or w.sum() <= 0
        or (o < 0).any()
        or (o > a).any()
    ):
        raise ValueError("Invalid loss table")
    w = w / w.sum()
    aal = float(np.dot(a, w))
    sd = float(np.sqrt(np.dot((a - aal) ** 2, w)))
    result = {"aal": aal, "sd": sd, "sd_premium": aal + load * sd}
    rp = np.asarray(CONFIG["periods"])
    for label, values in [("oep", o), ("aep", a)]:
        x, cdf = _distribution(values, w)
        q = x[np.searchsorted(cdf, 1 - 1 / rp - 1e-13)]
        result[label] = q.tolist()
        if label == "aep":
            result.update(
                pml_100=float(q[list(rp).index(100)]),
                pml_250=float(q[list(rp).index(250)]),
            )
            result["tvar_99"] = float(
                x @ np.diff(np.maximum(0.99, np.r_[0, cdf])) / 0.01
            )
            survival = np.clip(1 - cdf[:-1], 0, 1)
            result["wang_premium"] = float(
                x[0] + np.diff(x) @ ndtr(ndtri(survival) + load)
            )
    result["periods"] = rp.tolist()
    return result


def treaty(
    probability,
    scale,
    cap,
    trigger=0,
    *,
    attachment=0,
    limit=1e18,
    coinsurance=1.0,
    load=0.18,
    years=0,
    seed=42,
):
    table = year_loss_table(
        probability,
        scale,
        cap,
        trigger,
        attachment=attachment,
        limit=limit,
        coinsurance=coinsurance,
        years=years,
        seed=seed,
    )
    return dict(
        gross=summarize(table, load=load),
        ceded=summarize(table, True, load),
        method="monte_carlo" if years else "analytical",
        states=len(table),
        probability=probability,
        scale=scale,
        cap=cap,
        trigger=trigger,
        attachment=attachment,
        limit=limit,
        coinsurance=coinsurance,
        load=load,
    )


def reversal(stock_value, buffer_fraction, *, years=0, seed=42):
    """Price the annual call above a per-event buffer on the stock exposure."""
    bounded("stock_value", stock_value, 0, 1e18)
    bounded("buffer_fraction", buffer_fraction, 0, 1)
    return treaty(
        0.065,
        0.092 * stock_value,
        stock_value,
        attachment=stock_value * buffer_fraction,
        limit=0.3 * stock_value,
        coinsurance=0.9,
        years=years,
        seed=seed,
    )


def hydro(
    dor=0.25,
    threshold=0.12,
    attachment=2e6,
    limit=8e6,
    tolerance=2,
    exposure=4e7,
    regime="seas_urb_u50",
    coinsurance=0.9,
    load=0.18,
    years=0,
    seed=42,
):
    """Drought deficit after a service threshold. Tolerance affects monitoring only."""
    bounded("dor", dor, 0, 5)
    bounded("threshold", threshold, 0, 1)
    bounded("tolerance", tolerance, 1, 5, True)
    bounded("exposure", exposure, 1, 1e12)
    anchor = next(
        (
            r
            for r in BENCHMARKS["caravan"]["bins"]
            if r["regime"] == regime and r["aridity"] == "0.85-1.15"
        ),
        None,
    )
    if not anchor:
        raise ValueError("Unknown demand regime")
    p = 0.16 + 0.26 * anchor["blindness"]
    scale = exposure * (0.15 + 0.32 * anchor["gms"]) / (1 + 1.35 * dor)
    out = treaty(
        p,
        scale,
        exposure * (1 - threshold),
        threshold * exposure,
        attachment=attachment,
        limit=limit,
        coinsurance=coinsurance,
        load=load,
        years=years,
        seed=seed,
    )
    readings = BENCHMARKS["hangzhou"]["monthly_contraction_pct"][tolerance - 1] / 100
    costs = BENCHMARKS["water"]["contracts"]
    voi = {}
    for contract, avoidable in [
        ("R_W1", 0.08 * out["gross"]["aal"]),
        ("R_W3", 0.55 * out["gross"]["aal"]),
    ]:
        w4 = avoidable * readings - costs[contract + "_W4"]["C_obs"]
        w5 = (
            avoidable * (readings if contract == "R_W1" else 0.96)
            - costs[contract + "_W5"]["C_obs"]
        )
        voi[contract] = dict(w4=w4, w5=w5, increment=w5 - w4)
    return dict(**out, voi=voi, anchor=anchor)
