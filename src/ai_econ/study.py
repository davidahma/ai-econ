"""Compose, display, and verify a standalone study."""

import math

from ai_econ import __version__
from ai_econ.io import json_digest


def run_study(model_config, mobility_config, evidence, *, runs=None, grid_runs=None):
    from ai_econ.mobility import parse_mobility_config, run_mobility
    from ai_econ.model import run_study as run_model

    if model_config["evidence_as_of"] != evidence["as_of"]:
        raise ValueError("model and evidence cutoff dates must match")
    mobility = parse_mobility_config(mobility_config)
    model = run_model(model_config, runs=runs, grid_runs=grid_runs)
    return {
        "schema_version": 1,
        "package_version": __version__,
        "evidence_as_of": evidence["as_of"],
        "inputs": {
            "model_sha256": json_digest(model_config),
            "mobility_sha256": json_digest(mobility_config),
            "evidence_sha256": json_digest(evidence),
        },
        "model": model,
        "mobility": run_mobility(mobility),
    }


def verify_study(expected, actual, path="$"):
    """Compare structure, categorical values, and rounded numeric results."""
    if type(expected) is not type(actual):
        raise ValueError(f"different value types at {path}")
    if isinstance(expected, dict):
        if expected.keys() != actual.keys():
            raise ValueError(f"different keys at {path}")
        for key in expected:
            verify_study(expected[key], actual[key], f"{path}.{key}")
    elif isinstance(expected, list):
        if len(expected) != len(actual):
            raise ValueError(f"different row count at {path}")
        for index, (left, right) in enumerate(zip(expected, actual, strict=True)):
            verify_study(left, right, f"{path}[{index}]")
    elif isinstance(expected, float):
        if not math.isclose(expected, actual, rel_tol=1e-6, abs_tol=1e-6):
            raise ValueError(f"different numeric result at {path}: {expected} vs {actual}")
    elif expected != actual:
        raise ValueError(f"different value at {path}")
