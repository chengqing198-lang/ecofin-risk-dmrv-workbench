"""One-year structural credit stress under transparent scenario proxies."""

from math import exp, log

from scipy.special import ndtr, ndtri

from . import CONFIG, bounded


def merton(assets, debt, volatility, drift=0.03):
    bounded("assets", assets, 1e-9, 1e16)
    bounded("debt", debt, 1, 1e15)
    bounded("volatility", volatility, 0.001, 3)
    bounded("drift", drift, -2, 2)
    dd = (log(assets / debt) + drift - 0.5 * volatility**2) / volatility
    return dd, float(ndtr(-dd))


def credit(
    assets=5e8,
    debt=3e8,
    volatility=0.24,
    ebitda=65e6,
    emissions=125000,
    physical_aal=42e5,
    hedge=0.2,
    scenario="Net Zero 2050",
):
    bounded("assets", assets, 1, 1e15)
    bounded("ebitda", ebitda, 1, 1e15)
    bounded("emissions", emissions, 0, 1e12)
    bounded("physical_aal", physical_aal, 0, 1e15)
    bounded("hedge", hedge, 0, 1)
    if scenario not in CONFIG["credit"]:
        raise ValueError("Unknown scenario")

    def state(price, multiplier):
        transition = emissions * price * (1 - hedge)
        physical = physical_aal * multiplier
        shock = transition + physical
        value = assets * exp(-min(20, 0.55 * shock / ebitda))
        dd, pd = merton(value, debt, volatility)
        haircut = min(0.9, 4 * physical / assets)
        lgd = 1 - 0.65 * (1 - haircut)
        # One percent terminal asset quantile and shortfall against debt.
        q01 = value * exp(0.03 - 0.5 * volatility**2 + volatility * float(ndtri(0.01)))
        return dict(
            assets=value,
            carbon_price=price,
            physical_multiplier=multiplier,
            transition=transition,
            physical=physical,
            ebitda_after=ebitda - shock,
            dd=dd,
            pd=pd,
            pd_bps=1e4 * pd,
            haircut=haircut,
            lgd=lgd,
            ecl=pd * lgd * debt,
            climate_var_99=max(0, debt - q01 * (1 - haircut)),
        )

    base = state(0, 0)
    cases = {name: state(*params) for name, params in CONFIG["credit"].items()}
    for row in cases.values():
        row.update(
            dd_shift=row["dd"] - base["dd"],
            delta_bps=(row["ecl"] - base["ecl"]) / debt * 1e4,
        )
    return dict(baseline=base, stressed=cases[scenario], scenarios=cases)
