"""A fixed-cohort, illustrative comparison of access to junior accounting jobs."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_econ.io import read_json

COHORTS = ("with_qualifying_credential", "without_qualifying_credential")
SCENARIOS = ("existing_requirements", "skills_based_entry")
MAX_CONFIG_BYTES = 64 * 1024


@dataclass(frozen=True)
class MobilityConfig:
    case_id: str
    quarters: int
    starting_cohort: dict[str, int]
    accounting_openings_per_quarter: int
    quarterly_other_placement_probability: float
    quarterly_accounting_placement_probability_if_eligible: float
    accounting_annual_wage_usd: int
    other_annual_wage_usd: int
    eligible_cohorts: dict[str, frozenset[str]]


def _exact_keys(value: object, allowed: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != allowed:
        raise ValueError(f"{label} requires exactly these keys: {', '.join(sorted(allowed))}")
    return value


def _count(value: object, name: str, *, minimum: int = 0, maximum: int = 10**9) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer from {minimum} through {maximum}")
    return value


def _probability(value: object, name: str) -> float:
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be a probability from 0 to 1")
    return float(value)


def load_mobility_config(path: str | Path) -> MobilityConfig:
    """Read and validate a versioned JSON mobility input."""
    return parse_mobility_config(read_mobility_input(path))


def read_mobility_input(path: str | Path) -> dict:
    """Read the input that is also used to compute the study digest."""
    return read_json(path, limit=MAX_CONFIG_BYTES)


def parse_mobility_config(data: object) -> MobilityConfig:
    data = _exact_keys(
        data, set(MobilityConfig.__annotations__) | {"schema_version"}, "mobility config"
    )
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError("unsupported mobility schema_version")
    if data["case_id"] != "teller-to-accounting":
        raise ValueError("case_id must be teller-to-accounting")
    starting = _exact_keys(data["starting_cohort"], set(COHORTS), "starting_cohort")
    counts = {group: _count(starting[group], group) for group in COHORTS}
    if not sum(counts.values()):
        raise ValueError("starting cohort must contain at least one worker")
    eligible = _exact_keys(data["eligible_cohorts"], set(SCENARIOS), "eligible_cohorts")
    groups = {}
    for name in SCENARIOS:
        listed = eligible[name]
        if not isinstance(listed, list) or any(group not in COHORTS for group in listed):
            raise ValueError(f"{name} must list recognized cohort names")
        groups[name] = frozenset(listed)
        if len(groups[name]) != len(listed):
            raise ValueError(f"{name} contains a duplicate cohort")
    if not groups["existing_requirements"] <= groups["skills_based_entry"]:
        raise ValueError("skills-based entry must retain existing eligibility")
    return MobilityConfig(
        case_id=data["case_id"],
        quarters=_count(data["quarters"], "quarters", minimum=1, maximum=120),
        starting_cohort=counts,
        accounting_openings_per_quarter=_count(
            data["accounting_openings_per_quarter"], "accounting_openings_per_quarter"
        ),
        quarterly_other_placement_probability=_probability(
            data["quarterly_other_placement_probability"], "quarterly_other_placement_probability"
        ),
        quarterly_accounting_placement_probability_if_eligible=_probability(
            data["quarterly_accounting_placement_probability_if_eligible"],
            "quarterly_accounting_placement_probability_if_eligible",
        ),
        accounting_annual_wage_usd=_count(
            data["accounting_annual_wage_usd"], "accounting_annual_wage_usd"
        ),
        other_annual_wage_usd=_count(data["other_annual_wage_usd"], "other_annual_wage_usd"),
        eligible_cohorts=groups,
    )


def _cohort_summary(
    config: MobilityConfig,
    initial: int,
    waiting: float,
    accounting: float,
    other: float,
    area: float,
) -> dict[str, int | float | None]:
    reemployed = accounting + other
    wage = (
        (accounting * config.accounting_annual_wage_usd + other * config.other_annual_wage_usd)
        / reemployed
        if reemployed
        else None
    )
    return {
        "initial_workers": initial,
        "accounting_placements": accounting,
        "other_placements": other,
        "out_of_work": waiting,
        "reemployed_share": reemployed / initial if initial else None,
        "out_of_work_share": waiting / initial if initial else None,
        "restricted_mean_quarters_out": area / initial if initial else None,
        "mean_annual_wage_at_placement_usd": wage,
    }


def _run_scenario(config: MobilityConfig, eligible: frozenset[str]) -> dict[str, Any]:
    waiting = {group: float(config.starting_cohort[group]) for group in COHORTS}
    placed_accounting = {group: 0.0 for group in COHORTS}
    placed_other = {group: 0.0 for group in COHORTS}
    worker_quarters_out = {group: 0.0 for group in COHORTS}
    history = []
    for quarter in range(1, config.quarters + 1):
        for group in COHORTS:
            worker_quarters_out[group] += waiting[group]
        entered_other = {
            group: waiting[group] * config.quarterly_other_placement_probability
            for group in COHORTS
        }
        remaining = {group: waiting[group] - entered_other[group] for group in COHORTS}
        accounting_candidates = {
            group: remaining[group] * config.quarterly_accounting_placement_probability_if_eligible
            if group in eligible
            else 0.0
            for group in COHORTS
        }
        candidates = math.fsum(accounting_candidates.values())
        seat_fraction = (
            min(1.0, config.accounting_openings_per_quarter / candidates) if candidates else 0.0
        )
        entered_accounting = {
            group: accounting_candidates[group] * seat_fraction for group in COHORTS
        }
        for group in COHORTS:
            waiting[group] = remaining[group] - entered_accounting[group]
            placed_accounting[group] += entered_accounting[group]
            placed_other[group] += entered_other[group]
        history.append(
            {
                "quarter": quarter,
                "waiting": math.fsum(waiting.values()),
                "entered_accounting": math.fsum(entered_accounting.values()),
                "entered_other_work": math.fsum(entered_other.values()),
            }
        )
    return {
        **_cohort_summary(
            config,
            sum(config.starting_cohort.values()),
            math.fsum(waiting.values()),
            math.fsum(placed_accounting.values()),
            math.fsum(placed_other.values()),
            math.fsum(worker_quarters_out.values()),
        ),
        "quarterly": history,
        "cohorts": {
            group: _cohort_summary(
                config,
                config.starting_cohort[group],
                waiting[group],
                placed_accounting[group],
                placed_other[group],
                worker_quarters_out[group],
            )
            for group in COHORTS
        },
    }


def run_mobility(config: MobilityConfig) -> dict[str, Any]:
    """Compare expected placements for the fixed cohort under two access rules."""
    scenarios = {name: _run_scenario(config, config.eligible_cohorts[name]) for name in SCENARIOS}
    existing = scenarios["existing_requirements"]
    expanded = scenarios["skills_based_entry"]
    comparison = {}
    for measure in (
        "reemployed_share",
        "restricted_mean_quarters_out",
        "mean_annual_wage_at_placement_usd",
    ):
        comparison[f"{measure}_delta"] = (
            expanded[measure] - existing[measure]
            if expanded[measure] is not None and existing[measure] is not None
            else None
        )
    return {
        "case_id": config.case_id,
        "quarters": config.quarters,
        "evidence_status": "illustrative_counterfactual",
        "assumptions": {
            "starting_cohort": dict(config.starting_cohort),
            "accounting_openings_per_quarter": config.accounting_openings_per_quarter,
            "quarterly_other_placement_probability": config.quarterly_other_placement_probability,
            "quarterly_accounting_placement_probability_if_eligible": (
                config.quarterly_accounting_placement_probability_if_eligible
            ),
            "accounting_annual_wage_usd": config.accounting_annual_wage_usd,
            "other_annual_wage_usd": config.other_annual_wage_usd,
            "eligible_cohorts": {
                key: sorted(value) for key, value in config.eligible_cohorts.items()
            },
        },
        "scenarios": scenarios,
        "comparison": comparison,
    }
