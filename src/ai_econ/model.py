"""Offline US scenario model derived from the November 2026 v2 prototype."""

from __future__ import annotations

import copy
import math
import re
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import least_squares
from scipy.special import ndtri

from ai_econ.io import json_digest, read_json

DT = 0.25
MAX_RUNS = 100_000
MAX_PATH_QUARTERS = 2_500_000
REGIMES = ("plateau", "trend", "breakthrough")
ANCHORS = ("modest", "substantial", "extreme")
PARAMETERS = (
    "loss_per_automated_share",
    "loss_elasticity",
    "rehire_annual_hazard",
    "growth_to_rehire",
    "absorption_capacity",
    "absorption_curvature",
    "automated_output_coefficient",
    "automated_output_elasticity",
)
CAL_INITIAL = [0.38, 0.39, 0.63, 0.42, 2.4, 3.2, 168.0, 1.29]
CAL_LOWER = [0.05, 0.0, 0.05, 0.0, 0.1, 0.5, 5.0, 0.6]
CAL_UPPER = [1.0, 2.0, 5.0, 20.0, 10.0, 8.0, 1000.0, 2.5]
ANCHOR_OUTCOMES = (
    "gdp_uplift_pct",
    "unemployment_increment_pp",
    "cognitive_employment_change_pct",
)
PRIOR_RANGES = {
    "adoption_feedback": (0, 2),
    "rollout_lag_years": (0.01, 10),
    "adoption_ceiling": (0, 1),
    "adoption_backlash_multiplier": (0, 1),
    "automation_fraction_noise": (-1, 1),
    "displacement_multiplier": (0.01, 4),
    "adjustment_multiplier": (0.01, 4),
    "exit_fraction": (0, 0.95),
    "exposed_cognitive_share": (0.001, 1),
    "separations_per_quarter": (0.001, 1),
    "foregone_hiring_capacity_share": (0, 1),
    "entry_hiring_share": (0.001, 1),
    "entry_hiring_cut_weight": (0, 10),
}
METRICS = (
    "gdp_uplift_pct",
    "unemployment_pct",
    "peak_unemployment_pct",
    "entry_hiring_index",
    "minimum_entry_hiring_index",
    "automated_task_pct",
    "assisted_task_pct",
    "frontier_task_pct",
    "integrated_task_pct",
    "frontier_unused_pct",
    "gross_cognitive_job_equivalents_m",
    "cumulative_job_equivalents_as_cognitive_employment_pct",
    "unemployment_increment_pp",
    "nonemployment_pressure_pp",
    "layoff_share_of_displacement",
)


def _record(value: Any, name: str, keys: tuple | set) -> dict:
    prefix = f"{name} must contain exactly"
    if not isinstance(value, dict) or value.keys() != set(keys):
        raise ValueError(f"{prefix} {', '.join(sorted(keys))}")
    return value


def _number(value: Any, name: str, low: float, high: float) -> float:
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"{name} must be a finite number in [{low}, {high}]")
    return float(value)


def _integer(value: Any, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    return value


def _pair(
    value: Any, name: str, low: float, high: float, *, ordered: bool = True
) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{name} must contain two numbers")
    first, second = (_number(item, name, low, high) for item in value)
    if ordered and first > second:
        raise ValueError(f"{name} lower bound cannot exceed its upper bound")
    return first, second


def _quarter(value: Any, name: str) -> int:
    if not isinstance(value, str) or re.fullmatch(r"[2-9][0-9]{3}-Q[1-4]", value) is None:
        raise ValueError(f"{name} must use the YYYY-Qn format")
    return 4 * int(value[:4]) + int(value[-1]) - 1


def _label(quarter: int) -> str:
    year, index = divmod(quarter, 4)
    return f"{year}-Q{index + 1}"


def _validate_config(config: Any) -> None:
    _record(
        config,
        "configuration",
        {
            "model_version",
            "vintage",
            "evidence_as_of",
            "seed",
            "runs",
            "grid_runs",
            "time",
            "reference",
            "anchors",
            "priors",
            "calibration_settings",
            "experiments",
            "stress_tests",
        },
    )
    version = config["model_version"]
    if not isinstance(version, str) or re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) is None:
        raise ValueError("model_version must use major.minor.patch notation")
    vintage = config["vintage"]
    if not isinstance(vintage, str) or re.fullmatch(r"[2-9][0-9]{3}-q[1-4]", vintage) is None:
        raise ValueError("vintage must use the YYYY-qn format")
    try:
        as_of = config["evidence_as_of"]
        if not isinstance(as_of, str) or date.fromisoformat(as_of).isoformat() != as_of:
            raise ValueError
    except ValueError:
        raise ValueError("evidence_as_of must be a YYYY-MM-DD date") from None
    _integer(config["seed"], "seed", 0, 2**32 - 1)
    _integer(config["runs"], "runs", 1, MAX_RUNS)
    _integer(config["grid_runs"], "grid_runs", 1, MAX_RUNS)
    time = _record(config["time"], "time", {"start", "end", "calibration"})
    start, end, anchor = (
        _quarter(time[key], f"time.{key}") for key in ("start", "end", "calibration")
    )
    if not start < anchor <= end or not 5 <= end - start <= 80:
        raise ValueError(
            "calibration must follow the start and fall within a 5 to 80 quarter horizon"
        )
    reference = _record(
        config["reference"],
        "reference",
        {
            "frontier_task_share",
            "adoption_share",
            "unemployment_pct",
            "calibration_unemployment_pct",
            "cognitive_employment_share",
            "labor_force_m",
            "assistance_output_coefficient",
            "automation_frontier_knots",
            "automation_shares",
        },
    )
    _number(reference["frontier_task_share"], "frontier_task_share", 0.01, 1)
    _number(reference["adoption_share"], "adoption_share", 0.001, 0.999)
    for key in ("unemployment_pct", "calibration_unemployment_pct"):
        _number(reference[key], key, 0.0, 99.0)
    _number(reference["cognitive_employment_share"], "cognitive_employment_share", 0.001, 1)
    _number(reference["labor_force_m"], "labor_force_m", 0.01, 1_000)
    _number(reference["assistance_output_coefficient"], "assistance_output_coefficient", 0, 100)
    knots = reference["automation_frontier_knots"]
    shares = reference["automation_shares"]
    if (
        not isinstance(knots, list)
        or not isinstance(shares, list)
        or not 2 <= len(knots) == len(shares) <= 20
    ):
        raise ValueError("automation knots and shares must have the same length, from 2 to 20")
    for knot in knots:
        _number(knot, "automation knot", 0, 1)
    for share in shares:
        _number(share, "automation share", 0, 1)
    if any(a >= b for a, b in pairwise(knots)):
        raise ValueError("automation knots must increase strictly")
    anchors = _record(config["anchors"], "anchors", ANCHORS)
    for name, row in anchors.items():
        _record(
            row, f"anchors.{name}", {"frontier", "adoption", "automated_fraction", *ANCHOR_OUTCOMES}
        )
        _number(row["frontier"], f"{name} frontier", reference["frontier_task_share"], 1)
        _number(row["adoption"], f"{name} adoption", reference["adoption_share"], 0.999)
        _number(row["automated_fraction"], f"{name} automated_fraction", 0, 1)
        for metric in ANCHOR_OUTCOMES:
            _number(
                row[metric], f"{name} {metric}", -100 if metric == ANCHOR_OUTCOMES[-1] else 0, 100
            )
    settings = _record(
        config["calibration_settings"], "calibration_settings", {"fixed_absorption_curvature"}
    )
    _number(settings["fixed_absorption_curvature"], "fixed_absorption_curvature", 0.5, 8.0)
    priors = _record(
        config["priors"],
        "priors",
        {
            *PRIOR_RANGES,
            "regime_weights",
            "frontier_end",
            "breakthrough_speed_years",
            "adoption_speed_median",
            "adoption_speed_log_sigma",
        },
    )
    weights = _record(priors["regime_weights"], "regime weights", REGIMES)
    total = sum(_number(weights[regime], f"{regime} weight", 0, 1) for regime in REGIMES)
    if not math.isclose(total, 1.0, abs_tol=1e-12, rel_tol=0):
        raise ValueError("regime weights must sum to one")
    ends = _record(priors["frontier_end"], "frontier_end", REGIMES)
    for regime in REGIMES:
        _pair(ends[regime], f"{regime} frontier", reference["frontier_task_share"], 1)
    _number(priors["breakthrough_speed_years"], "breakthrough_speed_years", 0.01, 10)
    _number(priors["adoption_speed_median"], "adoption_speed_median", 0.001, 5)
    _number(priors["adoption_speed_log_sigma"], "adoption_speed_log_sigma", 0, 2)
    for key, (low, high) in PRIOR_RANGES.items():
        _pair(priors[key], key, low, high)
    if priors["adoption_ceiling"][0] < reference["adoption_share"]:
        raise ValueError("adoption ceiling cannot start below initial adoption")
    experiments = _record(
        config["experiments"],
        "experiments",
        {
            "breakthrough_dates",
            "adoption_feedback",
            "rollout_lag_years",
            "conservative_output_scale",
        },
    )
    dates = _record(experiments["breakthrough_dates"], "breakthrough_dates", {"early", "late"})
    if (
        not start
        < _quarter(dates["early"], "early breakthrough")
        < _quarter(dates["late"], "late breakthrough")
        < end
    ):
        raise ValueError("breakthrough dates must be ordered and lie inside the horizon")
    for key in ("adoption_feedback", "rollout_lag_years"):
        endpoints = _pair(experiments[key], f"experiments.{key}", *PRIOR_RANGES[key], ordered=False)
        if endpoints[0] == endpoints[1]:
            raise ValueError(f"experiments.{key} must contrast two distinct values")
    _number(experiments["conservative_output_scale"], "conservative_output_scale", 0.01, 0.999)
    stresses = _record(
        config["stress_tests"], "stress_tests", {"investment_bust", "systems_disruption"}
    )
    fields = {
        "investment_bust": {
            "peak_unemployment_pp": (0, 20),
            "ramp_years": (DT, 10),
            "half_life_years": (DT, 10),
            "activity_threshold_pp": (0, 20),
            "rehiring_multiplier": (0, 1),
            "adoption_multiplier": (0, 5),
            "gdp_loss_per_unemployment_point": (0, 10),
        },
        "systems_disruption": {
            "unemployment_pp": (0, 20),
            "unemployment_years": (DT, 10),
            "gdp_loss_pct": (0, 50),
            "gdp_loss_years": (DT, 10),
            "adoption_multiplier": (0, 1),
            "gdp_loss_per_unemployment_point": (0, 10),
        },
    }
    for name, definitions in fields.items():
        stress = _record(stresses[name], f"stress_tests.{name}", {"start", *definitions})
        if not start < _quarter(stress["start"], f"{name} start") < end:
            raise ValueError(f"{name} must start inside the horizon")
        for key, limits in definitions.items():
            _number(stress[key], f"{name}.{key}", *limits)


def load_config(path: str | Path) -> dict:
    """Read a bounded JSON file, reject unknown fields, and validate units and ranges."""
    config = read_json(path)
    _validate_config(config)
    return config


def competing_outflows(
    pool: np.ndarray, annual_rate: np.ndarray, exit_fraction: np.ndarray
) -> tuple:
    """Expected quarterly hires and exits from the opening pool, in the pool's units."""
    total_rate = annual_rate / (1 - exit_fraction)
    departure = pool * -np.expm1(-total_rate * DT)
    return departure * (1 - exit_fraction), departure * exit_fraction


def _workforce(
    automated: np.ndarray,
    assisted: np.ndarray,
    parameters: np.ndarray,
    reference: dict,
    *,
    exit_fraction: np.ndarray | float = 0,
    rehiring_multiplier: np.ndarray | float = 1,
    output_scale: float = 1,
) -> dict[str, np.ndarray]:
    loss, elasticity, rehire, growth_rate, capacity, curvature, output, output_elasticity = (
        parameters.T
    )
    gdp = output_scale * (
        output[:, None] * automated ** output_elasticity[:, None]
        + reference["assistance_output_coefficient"] * assisted
    )
    midpoint = (automated[:, 1:] + automated[:, :-1]) / 2
    displacement = (
        100
        * np.maximum(np.diff(automated), 0)
        * np.minimum(loss[:, None] * (midpoint / 0.1) ** elasticity[:, None], 1)
    )
    change = np.maximum(np.diff(gdp), 0) / DT
    rate = (
        rehire[:, None]
        * (1 + growth_rate[:, None] * change)
        / (1 + (displacement / DT / capacity[:, None]) ** curvature[:, None])
    )
    rate = rate * rehiring_multiplier
    waiting = np.zeros_like(automated)
    exits = np.zeros_like(automated)
    reemployed = np.zeros_like(automated)
    for step in range(1, automated.shape[1]):
        opening = waiting[:, step - 1]
        hired, departed = competing_outflows(opening, rate[:, step - 1], exit_fraction)
        waiting[:, step] = opening - hired - departed + displacement[:, step - 1]
        reemployed[:, step] = reemployed[:, step - 1] + hired
        exits[:, step] = exits[:, step - 1] + departed
    gross = np.column_stack((np.zeros(len(displacement)), np.cumsum(displacement, axis=1)))
    return {
        "gdp": gdp,
        "new_displacement": displacement,
        "gross": gross,
        "waiting": waiting,
        "exits": exits,
        "reemployed": reemployed,
    }


def _reference_cognitive_points(reference: dict) -> float:
    return reference["cognitive_employment_share"] * (
        100 - reference["calibration_unemployment_pct"]
    )


def _calibration(config: dict, horizon: np.ndarray) -> tuple[np.ndarray, dict]:
    reference = config["reference"]
    anchor_at = _quarter(config["time"]["calibration"], "calibration")
    target_rows = [config["anchors"][name] for name in ANCHORS]
    targets = np.array([[row[metric] for metric in ANCHOR_OUTCOMES] for row in target_rows])
    progress = (horizon[: anchor_at - int(horizon[0]) + 1] - horizon[0]) / (anchor_at - horizon[0])
    m0, d0 = reference["frontier_task_share"], reference["adoption_share"]
    m = m0 + (np.array([row["frontier"] for row in target_rows])[:, None] - m0) * progress
    end_adoption = np.array([row["adoption"] for row in target_rows])
    odds = (d0 / (1 - d0)) ** (1 - progress) * (
        end_adoption[:, None] / (1 - end_adoption[:, None])
    ) ** progress
    used = m * odds / (1 + odds)
    automated = used * np.array([row["automated_fraction"] for row in target_rows])[:, None]

    def fit(params: np.ndarray) -> np.ndarray:
        values = _workforce(
            automated,
            used - automated,
            np.broadcast_to(params, (len(targets), len(params))),
            reference,
        )
        return np.column_stack(
            (
                values["gdp"][:, -1],
                values["waiting"][:, -1],
                -100 * values["gross"][:, -1] / _reference_cognitive_points(reference),
            )
        )

    scales = np.maximum(np.abs(targets), [1, 0.5, 1])
    # Three unemployment anchors can constrain at most three absorption terms.
    fixed_name = "absorption_curvature"
    fixed_index = PARAMETERS.index(fixed_name)
    fixed_curvature = config["calibration_settings"]["fixed_absorption_curvature"]
    free = [index for index, name in enumerate(PARAMETERS) if name != fixed_name]
    solution = least_squares(
        lambda params: (
            (fit(np.insert(params, fixed_index, fixed_curvature)) - targets) / scales
        ).ravel(),
        np.asarray(CAL_INITIAL)[free],
        bounds=(np.asarray(CAL_LOWER)[free], np.asarray(CAL_UPPER)[free]),
        max_nfev=500,
        ftol=1e-12,
        xtol=1e-12,
        gtol=1e-12,
    )
    parameters = np.insert(solution.x, fixed_index, fixed_curvature)
    fitted = fit(parameters)
    if not solution.success or not np.isfinite(fitted).all():
        raise ValueError("calibration failed to converge with finite outputs")
    return parameters, {
        "anchor_quarter": _label(anchor_at),
        "targets": {name: config["anchors"][name] for name in ANCHORS},
        "fit": {
            name: dict(zip(ANCHOR_OUTCOMES, (_round(x) for x in row), strict=True))
            for name, row in zip(ANCHORS, fitted, strict=True)
        },
        "residuals": {
            name: dict(zip(ANCHOR_OUTCOMES, (_round(x) for x in row), strict=True))
            for name, row in zip(ANCHORS, fitted - targets, strict=True)
        },
        "diagnostics": {
            "converged": bool(solution.success),
            "parameters_at_bound": [
                PARAMETERS[index]
                for index in free
                if abs(parameters[index] - CAL_LOWER[index]) < 1e-3
                or abs(parameters[index] - CAL_UPPER[index]) < 1e-3
            ],
            "weighted_rmse": _round(np.sqrt(np.mean(((fitted - targets) / scales) ** 2))),
            "parameters": dict(zip(PARAMETERS, (_round(x) for x in parameters), strict=True)),
            "fixed_parameters": {fixed_name: fixed_curvature},
        },
    }


def _draw_bank(config: dict, count: int) -> dict[str, np.ndarray]:
    """One column per named latent input, drawn before assigning any scenario."""
    priors = config["priors"]
    columns = ("regime", "breakthrough_quarter", "speed", *REGIMES, *PRIOR_RANGES)
    rng = np.random.Generator(np.random.PCG64(config["seed"]))
    raw = dict(zip(columns, rng.random((count, len(columns))).T, strict=True))
    draws = {}
    for key in PRIOR_RANGES:
        low, high = priors[key]
        draws[key] = low + (high - low) * raw[key]
    for regime in REGIMES:
        low, high = priors["frontier_end"][regime]
        draws[regime] = low + (high - low) * raw[regime]
    weights = [priors["regime_weights"][regime] for regime in REGIMES]
    cumulative = np.array([*np.cumsum(weights)[:-1], 1.0])
    draws["regime"] = np.asarray(REGIMES)[np.searchsorted(cumulative, raw["regime"], side="right")]
    low, high = (
        _quarter(config["experiments"]["breakthrough_dates"][key], key) for key in ("early", "late")
    )
    draws["breakthrough_quarter"] = low + (high - low) * raw["breakthrough_quarter"]
    standard_normal = ndtri(np.maximum(raw["speed"], np.finfo(float).tiny))
    draws["speed"] = priors["adoption_speed_median"] * np.exp(
        priors["adoption_speed_log_sigma"] * standard_normal
    )
    return draws


def _stress(config: dict, horizon: np.ndarray, stress: str | None) -> tuple:
    points = len(horizon)
    cyclical = np.zeros(points)
    output = np.zeros(points)
    adoption = np.ones(points - 1)
    rehiring = np.ones(points - 1)
    if stress is not None:
        settings = config["stress_tests"][stress]
        elapsed = (horizon - _quarter(settings["start"], "stress start")) * DT
        if stress == "investment_bust":
            ramp = settings["ramp_years"]
            cyclical = settings["peak_unemployment_pp"] * np.clip(elapsed / ramp, 0, 1)
            cyclical *= np.exp2(-np.maximum(elapsed - ramp, 0) / settings["half_life_years"])
            active = cyclical[1:] > settings["activity_threshold_pp"]
            rehiring[active] = settings["rehiring_multiplier"]
            adoption[active] = settings["adoption_multiplier"]
        else:
            cyclical[(elapsed >= 0) & (elapsed < settings["unemployment_years"])] = settings[
                "unemployment_pp"
            ]
            output[(elapsed >= 0) & (elapsed < settings["gdp_loss_years"])] = -settings[
                "gdp_loss_pct"
            ]
            adoption[elapsed[1:] >= 0] = settings["adoption_multiplier"]
        output -= settings["gdp_loss_per_unemployment_point"] * cyclical
    return cyclical, output, adoption, rehiring


def _simulate(
    config: dict,
    horizon: np.ndarray,
    draws: dict[str, np.ndarray],
    fit: np.ndarray,
    *,
    timing: str | None = None,
    feedback: float | None = None,
    lag: float | None = None,
    output_scale: float = 1,
    stress: str | None = None,
) -> dict:
    reference = config["reference"]
    priors = config["priors"]
    m0 = reference["frontier_task_share"]
    d0 = reference["adoption_share"]
    progress = (horizon - horizon[0]) / (horizon[-1] - horizon[0])
    trend = m0 + (draws["trend"][:, None] - m0) * progress
    if timing is None:
        regimes = draws["regime"]
        date_quarter = draws["breakthrough_quarter"]
    else:
        regimes = np.full(len(trend), "trend" if timing == "none" else "breakthrough")
        date_quarter = draws["breakthrough_quarter"]
        if timing != "none":
            date_quarter = np.full(
                len(trend), _quarter(config["experiments"]["breakthrough_dates"][timing], timing)
            )
    frontier_at_date = m0 + (draws["trend"] - m0) * (
        (date_quarter - horizon[0]) / (horizon[-1] - horizon[0])
    )
    time_since = DT * np.maximum(horizon - date_quarter[:, None], 0)
    breakthrough = frontier_at_date[:, None] + (draws["breakthrough"] - frontier_at_date)[
        :, None
    ] * -np.expm1(-time_since / priors["breakthrough_speed_years"])
    plateau = m0 + (draws["plateau"][:, None] - m0) * progress
    frontier = np.where((regimes == "plateau")[:, None], plateau, trend)
    breakthrough_path = np.where(
        horizon >= date_quarter[:, None], np.maximum(trend, breakthrough), trend
    )
    frontier = np.where((regimes == "breakthrough")[:, None], breakthrough_path, frontier)
    feedback = draws["adoption_feedback"] if feedback is None else feedback
    lag = draws["rollout_lag_years"] if lag is None else lag
    cyclical, output_shock, adoption_shock, rehire_shock = _stress(config, horizon, stress)
    adoption = np.full_like(frontier, d0)
    integrated = np.full_like(frontier, m0)
    ceiling = draws["adoption_ceiling"]
    speed = draws["speed"] * draws["adoption_backlash_multiplier"]
    for step in range(1, len(horizon)):
        previous = adoption[:, step - 1]
        integrated[:, step] = integrated[:, step - 1] + np.minimum(DT / lag, 1) * (
            frontier[:, step] - integrated[:, step - 1]
        )
        rate = speed * (frontier[:, step] / m0) ** feedback * adoption_shock[step - 1]
        adoption[:, step] = np.minimum(
            previous + previous * rate * (1 - previous / ceiling) * DT, ceiling
        )
    mix = np.interp(
        integrated, reference["automation_frontier_knots"], reference["automation_shares"]
    )
    used = integrated * adoption
    automated = used * np.clip(mix + draws["automation_fraction_noise"][:, None], 0.3, 0.97)
    assisted = used - automated
    parameters = np.broadcast_to(fit, (len(trend), len(fit))).copy()
    parameters[:, 0] *= draws["displacement_multiplier"]
    parameters[:, 2] *= draws["adjustment_multiplier"]
    parameters[:, 4] *= draws["adjustment_multiplier"]
    flows = _workforce(
        automated,
        assisted,
        parameters,
        reference,
        exit_fraction=draws["exit_fraction"],
        rehiring_multiplier=rehire_shock,
        output_scale=output_scale,
    )
    ordinary_hires = (
        _reference_cognitive_points(reference)
        * draws["exposed_cognitive_share"]
        * draws["separations_per_quarter"]
    )
    forgone = np.minimum(
        flows["new_displacement"],
        (ordinary_hires * draws["foregone_hiring_capacity_share"])[:, None],
    )
    entry_hires = ordinary_hires * draws["entry_hiring_share"]
    entry_share_of_forgone = np.minimum(
        1, draws["entry_hiring_cut_weight"] * draws["entry_hiring_share"]
    )
    # The junior and non-junior portions must both fit their reference flows.
    entry_cut = np.clip(
        forgone * entry_share_of_forgone[:, None],
        np.maximum(forgone - (ordinary_hires - entry_hires)[:, None], 0),
        entry_hires[:, None],
    )
    hiring = 1 - np.column_stack((np.zeros(len(trend)), entry_cut)) / entry_hires[:, None]
    unemployed = reference["unemployment_pct"] + flows["waiting"] + cyclical
    gdp_uplift = flows["gdp"] + output_shock
    case = stress or timing or "baseline"
    if not np.all((0 <= unemployed) & (unemployed <= 100)):
        raise ValueError(f"{case} produced unemployment outside [0, 100] percent")
    if not np.all(np.isfinite(gdp_uplift) & (gdp_uplift > -100)):
        raise ValueError(f"{case} produced a nonfinite or nonpositive GDP level")
    terminal_gross = flows["gross"][:, -1]
    layoffs = np.maximum(terminal_gross - forgone.sum(axis=1), 0)
    return {
        "regime": regimes,
        "gdp_uplift_pct": gdp_uplift,
        "unemployment_pct": unemployed,
        "peak_unemployment_pct": unemployed.max(axis=1),
        "entry_hiring_index": hiring,
        "minimum_entry_hiring_index": hiring.min(axis=1),
        "automated_task_pct": 100 * automated,
        "assisted_task_pct": 100 * assisted,
        "frontier_task_pct": 100 * frontier,
        "integrated_task_pct": 100 * integrated,
        "frontier_unused_pct": 100 * (1 - used / frontier),
        "gross_cognitive_job_equivalents_m": flows["gross"] * reference["labor_force_m"] / 100,
        "cumulative_job_equivalents_as_cognitive_employment_pct": 100
        * flows["gross"]
        / _reference_cognitive_points(reference),
        "unemployment_increment_pp": flows["waiting"],
        "nonemployment_pressure_pp": flows["waiting"] + flows["exits"],
        "layoff_share_of_displacement": np.divide(
            layoffs, terminal_gross, out=np.zeros_like(layoffs), where=terminal_gross > 0
        ),
        "stock_residual_pp": flows["gross"]
        - flows["waiting"]
        - flows["exits"]
        - flows["reemployed"],
        "opening_pool_pp": flows["waiting"][:, :-1],
        "outflow_pp": np.diff(flows["reemployed"] + flows["exits"], axis=1),
    }


def _round(value: float) -> float:
    rounded = round(float(value), 6)
    return rounded if rounded != 0 else 0.0


def _quantiles(data: np.ndarray) -> dict:
    values = np.quantile(data, [0.1, 0.5, 0.9])
    return dict(zip(("p10", "median", "p90"), (_round(x) for x in values), strict=True))


def _latest(values: np.ndarray) -> np.ndarray:
    return values[:, -1] if values.ndim == 2 else values


def _summary(result: dict, mask: slice | np.ndarray = slice(None)) -> dict:
    values = {metric: _quantiles(_latest(result[metric])[mask]) for metric in METRICS}
    values["share_peak_unemployment_ge_6"] = _round(
        np.mean(result["peak_unemployment_pct"][mask] >= 6)
    )
    return values


def _frequencies(result: dict, reference: dict) -> dict:
    compressed = (result["peak_unemployment_pct"] >= reference["unemployment_pct"] + 2) | (
        _latest(result["cumulative_job_equivalents_as_cognitive_employment_pct"]) >= 15
    )
    quiet = ~compressed & (result["minimum_entry_hiring_index"] <= 0.8)
    gradual = ~compressed & ~quiet & (_latest(result["automated_task_pct"]) >= 5)
    groups = {
        "compressed_transition": compressed,
        "quiet_squeeze": quiet,
        "gradual_absorption": gradual,
        "slow_burn": ~(compressed | quiet | gradual),
    }
    return {
        name: {"count": int(mask.sum()), "share": _round(mask.mean())}
        for name, mask in groups.items()
    }


def run_study(config: dict, *, runs: int | None = None, grid_runs: int | None = None) -> dict:
    """Calibrate and report all scenario experiments with a common named draw bank."""
    _validate_config(config)
    config = copy.deepcopy(config)
    runs = _integer(config["runs"] if runs is None else runs, "runs", 1, MAX_RUNS)
    grid_runs = _integer(
        config["grid_runs"] if grid_runs is None else grid_runs, "grid_runs", 1, MAX_RUNS
    )
    first = _quarter(config["time"]["start"], "start")
    last = _quarter(config["time"]["end"], "end")
    horizon = np.arange(first, last + 1)
    if max(runs, grid_runs) * len(horizon) > MAX_PATH_QUARTERS:
        raise ValueError("requested runs times horizon exceeds the study resource budget")
    bank = _draw_bank(config, max(runs, grid_runs))
    main_draws = {key: value[:runs] for key, value in bank.items()}
    grid_draws = {key: value[:grid_runs] for key, value in bank.items()}
    fit, calibration = _calibration(config, horizon)
    baseline = _simulate(config, horizon, main_draws, fit)
    experiments = config["experiments"]
    conservative = _simulate(
        config, horizon, main_draws, fit, output_scale=experiments["conservative_output_scale"]
    )
    feedbacks = sorted(experiments["adoption_feedback"])
    lags = sorted(experiments["rollout_lag_years"], reverse=True)
    grid = []
    base_grid = {}
    for timing in ("none", "late", "early"):
        for feedback in feedbacks:
            for lag in lags:
                entry = _simulate(
                    config, horizon, grid_draws, fit, timing=timing, feedback=feedback, lag=lag
                )
                future = _latest(entry["gdp_uplift_pct"])
                if timing == "none":
                    base_grid[feedback, lag] = future
                if feedback == feedbacks[0] and lag == lags[0]:
                    same_timing_reference = future
                grid.append(
                    {
                        "breakthrough": timing,
                        "adoption_feedback": feedback,
                        "lag_years": lag,
                        "summary": _summary(entry),
                        "paired_gdp_delta_pp": _quantiles(future - same_timing_reference),
                        "paired_gdp_delta_vs_no_breakthrough_pp": _quantiles(
                            future - base_grid[feedback, lag]
                        ),
                    }
                )
    stress_tests = {}
    baseline_gdp = _latest(baseline["gdp_uplift_pct"])
    for stress in ("investment_bust", "systems_disruption"):
        path = _simulate(config, horizon, main_draws, fit, stress=stress)
        stress_tests[stress] = {
            "summary": _summary(path),
            "paired_gdp_delta_pp": _quantiles(_latest(path["gdp_uplift_pct"]) - baseline_gdp),
        }
    by_regime = {}
    for regime in REGIMES:
        mask = baseline["regime"] == regime
        by_regime[regime] = {
            "runs": int(mask.sum()),
            "summary": _summary(baseline, mask) if mask.any() else None,
        }
    annual = [
        {
            "quarter": _label(int(horizon[index])),
            **{
                key: _quantiles(baseline[key][:, index])
                for key in (
                    "gdp_uplift_pct",
                    "unemployment_pct",
                    "entry_hiring_index",
                    "automated_task_pct",
                    "assisted_task_pct",
                    "frontier_task_pct",
                )
            },
        }
        for index in range(len(horizon))
        if horizon[index] % 4 == 3 or index in (0, len(horizon) - 1)
    ]
    return {
        "schema_version": 1,
        "model_version": config["model_version"],
        "vintage": config["vintage"],
        "evidence_as_of": config["evidence_as_of"],
        "config_sha256": json_digest(config),
        "seed": config["seed"],
        "runs": runs,
        "grid_runs": grid_runs,
        "horizon": [_label(first), _label(last)],
        "calibration": calibration,
        "baseline": _summary(baseline),
        "baseline_by_regime": by_regime,
        "scenario_frequencies": _frequencies(baseline, config["reference"]),
        "annual": annual,
        "conservative_output": {
            "output_scale": experiments["conservative_output_scale"],
            "summary": _summary(conservative),
            "paired_gdp_delta_pp": _quantiles(
                _latest(conservative["gdp_uplift_pct"]) - baseline_gdp
            ),
        },
        "factorial": grid,
        "stress_tests": stress_tests,
        "accounting": {
            "max_worker_stock_residual_pp": float(np.max(np.abs(baseline["stock_residual_pp"]))),
            "max_opening_pool_excess_pp": float(
                np.max(np.maximum(baseline["outflow_pp"] - baseline["opening_pool_pp"], 0))
            ),
        },
    }
