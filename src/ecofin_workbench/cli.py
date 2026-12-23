"""Shared report envelope and command-line entry point."""

import argparse
import inspect
import json

from . import CONFIG, __version__
from .carbon_dmrv import carbon
from .credit_climate_risk import credit
from .oasis_ep import hydro
from .historical_backtests import historical_backtest

MODELS = {
    "carbon": carbon,
    "hydro-ep": hydro,
    "credit-risk": credit,
    "historical-backtest": historical_backtest,
}


def report(model, **kwargs):
    try:
        engine = MODELS[model]
        args = inspect.signature(engine).bind(**kwargs)
    except (TypeError, KeyError) as e:
        raise ValueError(str(e)) from e
    args.apply_defaults()
    results = engine(**args.arguments)
    return dict(
        version=__version__,
        model=model,
        notice=CONFIG[
            "historical_notice" if model == "historical-backtest" else "notice"
        ],
        inputs=args.arguments,
        results=results,
    )


def main():
    parser = argparse.ArgumentParser(
        description="EcoFin underwriting and historical replay tear sheet"
    )
    parser.add_argument("model", choices=MODELS)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--params", default="{}", help="JSON object of model parameters")
    group.add_argument(
        "--file",
        type=argparse.FileType("r", encoding="utf-8"),
        help="JSON parameter file",
    )
    args = parser.parse_args()
    try:
        params = json.load(args.file) if args.file else json.loads(args.params)
        if not isinstance(params, dict):
            raise ValueError("Expected a JSON object")
        print(json.dumps(report(args.model, **params), indent=2, allow_nan=False))
    except (ValueError, TypeError, OverflowError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
