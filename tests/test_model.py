import json
from pathlib import Path

import numpy as np
import pytest

from ai_econ.model import (
    METRICS,
    _calibration,
    _draw_bank,
    _quarter,
    _reference_cognitive_points,
    _simulate,
    _workforce,
    competing_outflows,
    load_config,
    run_study,
)

INPUT = Path(__file__).resolve().parents[1] / "configs" / "2026-q4.json"


@pytest.fixture
def config():
    return load_config(INPUT)


@pytest.fixture
def study(config):
    return run_study(config, runs=128, grid_runs=64)


def test_study_is_reproducible(config, study):
    assert study == run_study(config, runs=128, grid_runs=64)
    assert json.loads(json.dumps(study, allow_nan=False)) == study
    assert study["horizon"] == ["2026-Q4", "2031-Q4"]
    assert [row["quarter"] for row in study["annual"]] == [
        f"{year}-Q4" for year in range(2026, 2032)
    ]
    assert sum(row["runs"] for row in study["baseline_by_regime"].values()) == 128
    assert sum(row["count"] for row in study["scenario_frequencies"].values()) == 128
    assert study["accounting"]["max_worker_stock_residual_pp"] < 1e-10
    assert study["accounting"]["max_opening_pool_excess_pp"] < 1e-10
    for metric in METRICS:
        quantiles = study["baseline"][metric]
        assert quantiles["p10"] <= quantiles["median"] <= quantiles["p90"]


def test_anchors_report_fit_error_and_fixed_curvature(study):
    calibration = study["calibration"]
    diagnostics = calibration["diagnostics"]
    assert calibration["anchor_quarter"] == "2030-Q1"
    assert diagnostics["converged"]
    assert diagnostics["fixed_parameters"] == {"absorption_curvature": 3.2}
    assert diagnostics["parameters"]["absorption_curvature"] == 3.2
    for row in calibration["residuals"].values():
        assert abs(row["gdp_uplift_pct"]) < 0.2
        assert abs(row["unemployment_increment_pp"]) < 0.01
        assert abs(row["cognitive_employment_change_pct"]) < 1.2


def test_grid_uses_shared_draws_and_reports_paired_effects(config, study):
    short = _draw_bank(config, 64)
    long = _draw_bank(config, 128)
    for key in short:
        np.testing.assert_array_equal(short[key], long[key][:64])

    cells = {
        (row["breakthrough"], row["adoption_feedback"], row["lag_years"]): row
        for row in study["factorial"]
    }
    feedbacks = config["experiments"]["adoption_feedback"]
    lags = config["experiments"]["rollout_lag_years"]
    zero = {"p10": 0.0, "median": 0.0, "p90": 0.0}
    assert len(cells) == 12
    for timing in ("none", "late", "early"):
        cell = cells[timing, feedbacks[0], lags[0]]
        assert cell["paired_gdp_delta_pp"] == zero
        assert cells[timing, feedbacks[1], lags[1]]["paired_gdp_delta_pp"]["p10"] > 0
    for feedback in feedbacks:
        for lag in lags:
            assert cells["none", feedback, lag]["paired_gdp_delta_vs_no_breakthrough_pp"] == zero
            assert (
                cells["early", feedback, lag]["paired_gdp_delta_vs_no_breakthrough_pp"]["median"]
                > 0
            )


def test_factorial_reference_does_not_depend_on_config_order(config, study):
    for key in ("adoption_feedback", "rollout_lag_years"):
        config["experiments"][key].reverse()
    assert run_study(config, runs=128, grid_runs=64)["factorial"] == study["factorial"]


def test_junior_hiring_cuts_cannot_exceed_all_forgone_hiring(config):
    time = config["time"]
    horizon = np.arange(_quarter(time["start"], "start"), _quarter(time["end"], "end") + 1)
    parameters, _ = _calibration(config, horizon)
    draws = _draw_bank(config, 128)
    draws["entry_hiring_share"][:] = 0.4
    draws["entry_hiring_cut_weight"][:] = 3
    path = _simulate(config, horizon, draws, parameters)
    entry_hires = (
        _reference_cognitive_points(config["reference"])
        * draws["exposed_cognitive_share"]
        * draws["separations_per_quarter"]
        * draws["entry_hiring_share"]
    )
    junior_cuts = (1 - path["entry_hiring_index"]).sum(axis=1) * entry_hires
    gross = (
        path["gross_cognitive_job_equivalents_m"][:, -1]
        * 100
        / config["reference"]["labor_force_m"]
    )
    forgone = gross * (1 - path["layoff_share_of_displacement"])
    assert np.any(junior_cuts > 0)
    assert np.all(junior_cuts <= forgone + 1e-12)


def test_output_stress_and_conservative_cases_have_distinct_mechanisms(config, study):
    baseline = study["baseline"]
    conservative = study["conservative_output"]
    assert conservative["summary"]["automated_task_pct"] == baseline["automated_task_pct"]
    assert conservative["summary"]["entry_hiring_index"] == baseline["entry_hiring_index"]
    assert conservative["summary"]["gdp_uplift_pct"]["median"] == pytest.approx(
        baseline["gdp_uplift_pct"]["median"] * config["experiments"]["conservative_output_scale"],
        abs=1e-6,
    )
    assert conservative["paired_gdp_delta_pp"]["p90"] < 0
    disruption = study["stress_tests"]["systems_disruption"]
    assert disruption["summary"]["frontier_task_pct"] == baseline["frontier_task_pct"]
    assert disruption["paired_gdp_delta_pp"]["p90"] < 0
    assert set(study["stress_tests"]) == {"investment_bust", "systems_disruption"}


def test_forgone_hiring_fits_available_senior_capacity(config):
    config["priors"]["entry_hiring_share"] = [1, 1]
    config["priors"]["entry_hiring_cut_weight"] = [0, 0]
    config["priors"]["foregone_hiring_capacity_share"] = [1, 1]
    baseline = run_study(config, runs=8, grid_runs=8)["baseline"]
    assert baseline["gross_cognitive_job_equivalents_m"]["median"] > 0
    assert baseline["layoff_share_of_displacement"]["median"] == 0
    assert baseline["entry_hiring_index"]["median"] < 1


def test_infeasible_combined_unemployment_is_rejected(config):
    config["reference"]["unemployment_pct"] = 99
    config["stress_tests"]["systems_disruption"]["unemployment_pp"] = 20
    with pytest.raises(ValueError, match="unemployment outside"):
        run_study(config, runs=8, grid_runs=8)


def test_infeasible_combined_gdp_is_rejected(config):
    config["stress_tests"]["systems_disruption"].update(
        unemployment_pp=20, gdp_loss_pct=50, gdp_loss_per_unemployment_point=10
    )
    with pytest.raises(ValueError, match="nonpositive GDP level"):
        run_study(config, runs=8, grid_runs=8)


def test_worker_flows_and_capability_ordering_every_quarter(config):
    time = config["time"]
    horizon = np.arange(_quarter(time["start"], "start"), _quarter(time["end"], "end") + 1)
    parameters, _ = _calibration(config, horizon)
    path = _simulate(config, horizon, _draw_bank(config, 128), parameters)
    assert np.all(
        path["automated_task_pct"] + path["assisted_task_pct"] <= path["integrated_task_pct"]
    )
    assert np.all(path["integrated_task_pct"] <= path["frontier_task_pct"] + 1e-12)
    assert np.all(path["nonemployment_pressure_pp"] >= path["unemployment_increment_pp"])
    assert np.all(path["opening_pool_pp"] >= 0)
    assert np.all(path["outflow_pp"] <= path["opening_pool_pp"] + 1e-12)
    assert np.all(np.abs(path["stock_residual_pp"]) <= 1e-12)
    assert np.all((0 <= path["entry_hiring_index"]) & (path["entry_hiring_index"] <= 1))


def test_competing_outflows_saturate_at_opening_pool():
    pool = np.array([0, 0.2, 9.0])
    rates = np.array([0, 0, 50_000.0])
    exit_fractions = np.array([0, 0.2, 0.95])
    hires, exits = competing_outflows(pool, rates, exit_fractions)
    np.testing.assert_allclose(hires, [0, 0, 0.45])
    np.testing.assert_allclose(exits, [0, 0, 8.55])
    assert np.all(hires + exits <= pool)


def test_no_rehiring_of_new_displacement_in_same_quarter(config):
    automated = np.array([[0.02, 0.05, 0.06]])
    parameters = np.array([[0.4, 0.4, 5e5, 0.58, 2.2, 3.2, 170, 1.3]])
    flows = _workforce(
        automated,
        automated / 2,
        parameters,
        config["reference"],
        exit_fraction=0.9,
    )
    first, second = flows["new_displacement"][0]
    np.testing.assert_allclose(flows["waiting"][0], [0, first, second])
    np.testing.assert_allclose(flows["exits"][0], [0, 0, 0.9 * first])
    np.testing.assert_allclose(flows["reemployed"][0], [0, 0, 0.1 * first])


@pytest.mark.parametrize("changes", [{"runs": True}, {"seed": -1}, {"extra": 1}])
def test_config_rejects_unknown_keys_and_invalid_scalars(config, changes):
    config.update(changes)
    with pytest.raises(ValueError):
        run_study(config, runs=8, grid_runs=8)


def test_config_rejects_invalid_experiment_date_and_nonfinite_range(config):
    dates = config["experiments"]["breakthrough_dates"]
    dates["early"], dates["late"] = dates["late"], dates["early"]
    with pytest.raises(ValueError, match="breakthrough dates must be ordered"):
        run_study(config)
    config["experiments"]["breakthrough_dates"] = load_config(INPUT)["experiments"][
        "breakthrough_dates"
    ]
    config["priors"]["adoption_feedback"][0] = float("nan")
    with pytest.raises(ValueError, match="adoption_feedback.*finite"):
        run_study(config)


@pytest.mark.parametrize("payload", ['{"seed": 3, "seed": 4}', '{"seed": 1e999}', '{"seed": NaN}'])
def test_invalid_json_rejected(tmp_path, payload):
    path = tmp_path / "invalid.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def test_caps_path_quarters_before_allocating(config):
    config["time"]["end"] = "2046-Q4"
    with pytest.raises(ValueError, match="resource budget"):
        run_study(config, runs=100_000)
