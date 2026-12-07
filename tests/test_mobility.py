import json
from pathlib import Path

import pytest

from ai_econ.mobility import COHORTS, MAX_CONFIG_BYTES, load_mobility_config, run_mobility

INPUT = Path(__file__).resolve().parents[1] / "configs" / "teller-to-accounting.json"
WITH_CREDENTIAL, WITHOUT_CREDENTIAL = COHORTS


def edited_config(tmp_path, **changes):
    inputs = json.loads(INPUT.read_text(encoding="utf-8"))
    inputs.update(changes)
    destination = tmp_path / "mobility.json"
    destination.write_text(json.dumps(inputs), encoding="utf-8")
    return load_mobility_config(destination)


def test_same_cohort_and_openings_with_different_eligibility():
    config = load_mobility_config(INPUT)
    results = run_mobility(config)
    assert results["evidence_status"] == "illustrative_counterfactual"
    baseline = results["scenarios"]["existing_requirements"]
    alternative = results["scenarios"]["skills_based_entry"]

    assert baseline["initial_workers"] == alternative["initial_workers"] == 100
    assert baseline["cohorts"][WITHOUT_CREDENTIAL]["accounting_placements"] == 0
    assert alternative["cohorts"][WITHOUT_CREDENTIAL]["accounting_placements"] > 0
    assert (
        alternative["cohorts"][WITH_CREDENTIAL]["accounting_placements"]
        < (baseline["cohorts"][WITH_CREDENTIAL]["accounting_placements"])
    )
    assert results["comparison"]["reemployed_share_delta"] == pytest.approx(0.2394093048)
    assert results["comparison"]["restricted_mean_quarters_out_delta"] == pytest.approx(
        -0.3321266688
    )


@pytest.mark.parametrize("other_rate,accounting_rate", [(0.12, 0.30), (0.35, 1), (0, 0), (1, 1)])
def test_conservation_and_shared_capacity_every_quarter(tmp_path, other_rate, accounting_rate):
    config = edited_config(
        tmp_path,
        quarterly_other_placement_probability=other_rate,
        quarterly_accounting_placement_probability_if_eligible=accounting_rate,
    )
    for scenario in run_mobility(config)["scenarios"].values():
        waiting_before = scenario["initial_workers"]
        total_worker_quarters_out = 0.0
        for quarter in scenario["quarterly"]:
            total_worker_quarters_out += waiting_before
            assert (
                0 <= quarter["entered_accounting"] <= config.accounting_openings_per_quarter + 1e-10
            )
            assert quarter["waiting"] >= 0
            assert waiting_before == pytest.approx(
                quarter["waiting"] + quarter["entered_accounting"] + quarter["entered_other_work"]
            )
            waiting_before = quarter["waiting"]
        assert scenario["restricted_mean_quarters_out"] == pytest.approx(
            total_worker_quarters_out / scenario["initial_workers"]
        )
        assert scenario["initial_workers"] == pytest.approx(
            scenario["out_of_work"]
            + scenario["accounting_placements"]
            + scenario["other_placements"]
        )
        for cohort in scenario["cohorts"].values():
            assert cohort["initial_workers"] == pytest.approx(
                cohort["out_of_work"] + cohort["accounting_placements"] + cohort["other_placements"]
            )


def test_expanding_eligibility_without_openings_changes_no_outcome(tmp_path):
    result = run_mobility(edited_config(tmp_path, accounting_openings_per_quarter=0))
    baseline, alternative = result["scenarios"].values()
    assert baseline == alternative
    assert result["comparison"]["reemployed_share_delta"] == 0


def test_no_placements_time_out_and_undefined_wages(tmp_path):
    config = edited_config(
        tmp_path,
        accounting_openings_per_quarter=0,
        quarterly_other_placement_probability=0,
    )
    result = run_mobility(config)
    for scenario in result["scenarios"].values():
        assert scenario["reemployed_share"] == 0
        assert scenario["restricted_mean_quarters_out"] == 4
        assert scenario["mean_annual_wage_at_placement_usd"] is None
    assert result["comparison"]["mean_annual_wage_at_placement_usd_delta"] is None


@pytest.mark.parametrize(
    "changes",
    [
        {"quarters": False},
        {"quarters": 121},
        {"accounting_openings_per_quarter": -1},
        {"quarterly_other_placement_probability": 1.1},
        {"quarterly_other_placement_probability": float("nan")},
        {"starting_cohort": {WITH_CREDENTIAL: 0, WITHOUT_CREDENTIAL: 0}},
        {
            "eligible_cohorts": {
                "existing_requirements": [WITH_CREDENTIAL],
                "skills_based_entry": [],
            }
        },
        {"schema_version": 2},
        {"surprise": 42},
    ],
)
def test_malformed_inputs_fail_with_value_error(tmp_path, changes):
    with pytest.raises(ValueError):
        edited_config(tmp_path, **changes)


def test_duplicate_fields_and_oversized_input_rejected(tmp_path):
    destination = tmp_path / "mobility.json"
    destination.write_text('{"schema_version": 1, "schema_version": 2}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_mobility_config(destination)
    destination.write_bytes(b" " * (MAX_CONFIG_BYTES + 1))
    with pytest.raises(ValueError, match="exceeds"):
        load_mobility_config(destination)
