"""EcoFin underwriting models. Historical series retain their labeled units."""

import json
from importlib.resources import files

__version__ = "1.1.0"


def read_data(name):
    return json.loads(
        files(__package__).joinpath(name + ".json").read_text(encoding="utf-8")
    )


BENCHMARKS = read_data("audited_benchmarks")
CONFIG = read_data("scenarios")
HISTORICAL_BACKTESTS = read_data("historical_backtests")


def bounded(name, x, low, high, integer=False):
    if (
        type(x) not in (int, float)
        or not low <= x <= high
        or (integer and type(x) != int)
    ):
        raise ValueError(
            f"{name} must be {'an integer ' if integer else ''}in [{low}, {high}]"
        )
    return x
