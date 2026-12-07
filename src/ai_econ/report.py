"""Render compact, source-controlled evidence exhibits from a frozen study."""

import math
import re
from html import escape

METRICS = {
    "gdp_uplift_pct": "GDP relative to no AI (%)",
    "unemployment_pct": "Unemployment pressure plus starting rate (%)",
    "peak_unemployment_pct": "Peak unemployment pressure plus starting rate (%)",
    "entry_hiring_index": "Final junior hiring index (1 = baseline)",
    "minimum_entry_hiring_index": "Minimum junior hiring index (1 = baseline)",
    "automated_task_pct": "Task instances automated (%)",
    "assisted_task_pct": "Task instances assisted (%)",
    "frontier_task_pct": "Task instances within frontier reach (%)",
    "integrated_task_pct": "Task instances within integrated reach (%)",
    "frontier_unused_pct": "Share of frontier reach unused (%)",
    "gross_cognitive_job_equivalents_m": "Cumulative cognitive job-equivalent displacement (millions)",
}
ANCHOR_METRICS = {
    "gdp_uplift_pct": "GDP level difference (%)",
    "unemployment_increment_pp": "Unemployment pressure (pp)",
    "cognitive_employment_change_pct": "Cognitive employment loss proxy (%)",
}
BREAKTHROUGHS = {
    "none": "Trend, without a breakthrough",
    "late": "Late breakthrough",
    "early": "Early breakthrough",
}
STRESS_CASES = {
    "investment_bust": "Investment bust",
    "systems_disruption": "Systems disruption",
}
MOBILITY_SCENARIOS = {
    "existing_requirements": "Existing requirements",
    "skills_based_entry": "Skills-based entry",
}
INPUT_DIGESTS = ("evidence_sha256", "mobility_sha256", "model_sha256")


def _token(value, pattern, label):
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise ValueError(f"invalid {label} in study")
    return value


def _quarter(value):
    return _token(value, r"[2-9][0-9]{3}-Q[1-4]", "quarter")


def _whole_number(value, label, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"invalid {label} in study")
    return value


def _text(value):
    return escape(str(value)).replace("|", "&#124;").replace("\n", " ")


def _num(value, places=1, *, group=False):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("report metric must be a finite number")
    return format(value, f",.{places}f" if group else f".{places}f")


def _percent(value):
    return _num(100 * value) + "%"


def _table(headers, rows):
    return [
        "| " + " | ".join(_text(cell) for cell in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(_text(cell) for cell in row) + " |" for row in rows),
    ]


def integration_exhibit(model):
    """Return the late-breakthrough two-by-two as a Markdown table."""
    cells = {
        (row["adoption_feedback"], row["lag_years"]): row["summary"]["gdp_uplift_pct"]["median"]
        for row in model["factorial"]
        if row["breakthrough"] == "late"
    }
    feedback = sorted({key[0] for key in cells})
    lags = sorted({key[1] for key in cells}, reverse=True)
    if len(feedback) != 2 or len(lags) != 2 or len(cells) != 4:
        raise ValueError("late-breakthrough exhibit requires a complete 2 × 2 grid")
    return _table(
        [
            f"Median {_quarter(model['horizon'][1])} GDP uplift",
            *(f"{_num(12 * lag)}-month lag" for lag in lags),
        ],
        [
            [
                f"Adoption feedback {_num(setting, 2)}",
                *(_num(cells[setting, lag]) + "%" for lag in lags),
            ]
            for setting in feedback
        ],
    )


def render_study(study):
    if type(study["schema_version"]) is not int or study["schema_version"] != 1:
        raise ValueError("unsupported study schema version")
    model = study["model"]
    baseline = model["baseline"]
    mobility = study["mobility"]
    calibration = model["calibration"]
    vintage = _token(model["vintage"], r"[2-9][0-9]{3}-q[1-4]", "vintage")
    cutoff = _token(study["evidence_as_of"], r"[0-9]{4}-[0-9]{2}-[0-9]{2}", "evidence cutoff")
    version = _token(study["package_version"], r"[0-9]+\.[0-9]+\.[0-9]+", "package version")
    seed = _whole_number(model["seed"], "seed")
    runs = _whole_number(model["runs"], "run count", minimum=1)
    grid_runs = _whole_number(model["grid_runs"], "grid run count", minimum=1)
    start_quarter, end_quarter = model["horizon"]
    _quarter(start_quarter)
    end_quarter = _quarter(end_quarter)
    digests = {
        key: _token(study["inputs"][key], r"[0-9a-f]{64}", "input digest") for key in INPUT_DIGESTS
    }
    lines = [
        f"# {vintage} scenario study",
        "",
        f"Evidence through **{cutoff}**. Package **{version}**.",
        f"Seed **{seed}**. Baseline **{runs:,}** paths. Grid **{grid_runs:,}** paths per cell.",
        "",
        "All figures below are conditional on the recorded assumptions. They describe simulated paths.",
        "",
        "## Adoption pace and rollout lag",
        "",
        *integration_exhibit(model),
        "",
        "The table holds the late breakthrough date and all non-intervened draws fixed.",
        "Feedback links frontier capability to adoption growth. A longer lag closes less of the deployment gap in each quarter.",
        "",
        "### Matched scenarios",
        "",
        *_table(
            [
                "Capability path",
                "Feedback",
                "Lag (years)",
                "Median GDP uplift",
                "Median within-draw GDP difference (pp)",
                "Share touching 6%",
            ],
            [
                [
                    BREAKTHROUGHS[row["breakthrough"]],
                    _num(row["adoption_feedback"], 2),
                    _num(row["lag_years"], 3),
                    _num(row["summary"]["gdp_uplift_pct"]["median"]) + "%",
                    _num(row["paired_gdp_delta_pp"]["median"]),
                    _percent(row["summary"]["share_peak_unemployment_ge_6"]),
                ]
                for row in model["factorial"]
            ],
        ),
        "",
        "Within-draw differences use the lower-feedback, longer-lag case for the same capability path.",
        "",
        "## Blended baseline",
        "",
        f"**{_percent(baseline['share_peak_unemployment_ge_6'])}** of simulated paths touch a 6% rate by the horizon.",
        "",
        *_table(
            ["Metric", "P10", "Median", "P90"],
            [
                [label, *(_num(baseline[key][q], 2) for q in ("p10", "median", "p90"))]
                for key, label in METRICS.items()
            ],
        ),
        "",
        "## Alternative output response and stress tests",
        "",
        *_table(
            ["Assumption", f"Median {end_quarter} GDP vs. unshocked no AI", "Share touching 6%"],
            [
                [
                    name,
                    _num(summary["gdp_uplift_pct"]["median"]) + "%",
                    _percent(summary["share_peak_unemployment_ge_6"]),
                ]
                for name, summary in [
                    ("Base", baseline),
                    ("Conservative output", model["conservative_output"]["summary"]),
                    *(
                        (label, model["stress_tests"][name]["summary"])
                        for name, label in STRESS_CASES.items()
                    ),
                ]
            ],
        ),
        "",
        "Investment-bust output includes the effect of the configured adoption multiplier as well as the initial shock.",
        "The published case has weaker near-term output and faster adoption, which can raise the terminal level.",
        "",
        "## Case study: access to supervised accounting entry",
        "",
        "A fictional fixed cohort compares two eligibility assumptions over the same horizon.",
        "Wages are assumed annual pay rates among placed workers. Fractional counts are expected values.",
        "",
        *_table(
            [
                "Access policy",
                "Reemployed",
                "Mean quarters out (full cohort)",
                "Mean placement pay rate",
            ],
            [
                [
                    label,
                    _percent(result["reemployed_share"]),
                    _num(result["restricted_mean_quarters_out"], 2),
                    (
                        "Unavailable"
                        if result["mean_annual_wage_at_placement_usd"] is None
                        else "$" + _num(result["mean_annual_wage_at_placement_usd"], 0, group=True)
                    ),
                ]
                for name, label in MOBILITY_SCENARIOS.items()
                for result in (mobility["scenarios"][name],)
            ],
        ),
        "",
        "See [the mobility case](../../docs/mobility.md) for cohort effects and assumptions.",
        "",
        f"## Calibration at {_quarter(calibration['anchor_quarter'])}",
        "",
        "These targets are scenario assumptions. Residuals show how closely the equations reproduce them.",
        "",
        *_table(
            ["Anchor", "Measure", "Target", "Fitted", "Residual"],
            [
                [
                    name.capitalize(),
                    label,
                    *(
                        _num(calibration[section][name][key], 2)
                        for section in ("targets", "fit", "residuals")
                    ),
                ]
                for name in ("modest", "substantial", "extreme")
                for key, label in ANCHOR_METRICS.items()
            ],
        ),
        "",
        "## Provenance",
        "",
        *[f"- `{key}` = `{digest}`" for key, digest in digests.items()],
        "",
        "The study JSON carries the numeric calibration targets, fitted values, and diagnostics.",
        "See [methods](../../docs/methods.md) and the [evidence ledger](../../docs/evidence.md).",
    ]
    return "\n".join(lines) + "\n"
