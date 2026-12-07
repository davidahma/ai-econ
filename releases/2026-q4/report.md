# 2026-q4 scenario study

Evidence through **2026-11-28**. Package **0.1.0**.
Seed **20261128**. Baseline **20,000** paths. Grid **8,000** paths per cell.

All figures below are conditional on the recorded assumptions. They describe simulated paths.

## Adoption pace and rollout lag

| Median 2031-Q4 GDP uplift | 24.0-month lag | 13.5-month lag |
| --- | --- | --- |
| Adoption feedback 0.00 | 15.8% | 19.8% |
| Adoption feedback 0.50 | 24.7% | 30.9% |

The table holds the late breakthrough date and all non-intervened draws fixed.
Feedback links frontier capability to adoption growth. A longer lag closes less of the deployment gap in each quarter.

### Matched scenarios

| Capability path | Feedback | Lag (years) | Median GDP uplift | Median within-draw GDP difference (pp) | Share touching 6% |
| --- | --- | --- | --- | --- | --- |
| Trend, without a breakthrough | 0.00 | 2.000 | 6.6% | 0.0 | 1.2% |
| Trend, without a breakthrough | 0.00 | 1.125 | 8.0% | 1.4 | 2.9% |
| Trend, without a breakthrough | 0.50 | 2.000 | 8.6% | 1.6 | 3.6% |
| Trend, without a breakthrough | 0.50 | 1.125 | 10.4% | 3.6 | 7.6% |
| Late breakthrough | 0.00 | 2.000 | 15.8% | 0.0 | 40.0% |
| Late breakthrough | 0.00 | 1.125 | 19.8% | 3.9 | 48.1% |
| Late breakthrough | 0.50 | 2.000 | 24.7% | 7.4 | 74.3% |
| Late breakthrough | 0.50 | 1.125 | 30.9% | 13.6 | 82.5% |
| Early breakthrough | 0.00 | 2.000 | 19.1% | 0.0 | 36.5% |
| Early breakthrough | 0.00 | 1.125 | 21.6% | 2.5 | 36.0% |
| Early breakthrough | 0.50 | 2.000 | 32.7% | 11.7 | 77.8% |
| Early breakthrough | 0.50 | 1.125 | 37.0% | 15.7 | 79.0% |

Within-draw differences use the lower-feedback, longer-lag case for the same capability path.

## Blended baseline

**26.3%** of simulated paths touch a 6% rate by the horizon.

| Metric | P10 | Median | P90 |
| --- | --- | --- | --- |
| GDP relative to no AI (%) | 3.74 | 11.40 | 38.64 |
| Unemployment pressure plus starting rate (%) | 4.33 | 4.92 | 8.30 |
| Peak unemployment pressure plus starting rate (%) | 4.34 | 4.94 | 10.64 |
| Final junior hiring index (1 = baseline) | 0.00 | 0.54 | 0.90 |
| Minimum junior hiring index (1 = baseline) | 0.00 | 0.48 | 0.90 |
| Task instances automated (%) | 4.23 | 11.39 | 31.06 |
| Task instances assisted (%) | 1.97 | 3.68 | 5.83 |
| Task instances within frontier reach (%) | 20.96 | 33.88 | 57.63 |
| Task instances within integrated reach (%) | 19.73 | 30.39 | 54.60 |
| Share of frontier reach unused (%) | 31.21 | 53.07 | 72.94 |
| Cumulative cognitive job-equivalent displacement (millions) | 1.26 | 5.45 | 22.37 |

## Alternative output response and stress tests

| Assumption | Median 2031-Q4 GDP vs. unshocked no AI | Share touching 6% |
| --- | --- | --- |
| Base | 11.4% | 26.3% |
| Conservative output | 5.7% | 32.8% |
| Investment bust | 12.2% | 42.1% |
| Systems disruption | 10.2% | 35.6% |

Investment-bust output includes the effect of the configured adoption multiplier as well as the initial shock.
The published case has weaker near-term output and faster adoption, which can raise the terminal level.

## Case study: access to supervised accounting entry

A fictional fixed cohort compares two eligibility assumptions over the same horizon.
Wages are assumed annual pay rates among placed workers. Fractional counts are expected values.

| Access policy | Reemployed | Mean quarters out (full cohort) | Mean placement pay rate |
| --- | --- | --- | --- |
| Existing requirements | 53.7% | 3.00 | $49,931 |
| Skills-based entry | 77.6% | 2.67 | $53,806 |

See [the mobility case](../../docs/mobility.md) for cohort effects and assumptions.

## Calibration at 2030-Q1

These targets are scenario assumptions. Residuals show how closely the equations reproduce them.

| Anchor | Measure | Target | Fitted | Residual |
| --- | --- | --- | --- | --- |
| Modest | GDP level difference (%) | 1.60 | 1.59 | -0.01 |
| Modest | Unemployment pressure (pp) | 0.10 | 0.10 | 0.00 |
| Modest | Cognitive employment loss proxy (%) | -0.50 | -0.40 | 0.10 |
| Substantial | GDP level difference (%) | 8.30 | 8.37 | 0.07 |
| Substantial | Unemployment pressure (pp) | 0.80 | 0.80 | 0.00 |
| Substantial | Cognitive employment loss proxy (%) | -3.90 | -4.22 | -0.32 |
| Extreme | GDP level difference (%) | 32.40 | 32.25 | -0.15 |
| Extreme | Unemployment pressure (pp) | 8.10 | 8.10 | 0.00 |
| Extreme | Cognitive employment loss proxy (%) | -21.50 | -20.36 | 1.14 |

## Provenance

- `evidence_sha256` = `f9c70263bbf458ee6f5fc48e4cafbfe9becc56646a146a48c14cda13dfeed5c0`
- `mobility_sha256` = `965553cfeb0b9b9eb339f484c8586e0b9aa51bb70ae448a7843de37275749865`
- `model_sha256` = `5fb67e8d78272c03bc13ecdb44395e89c49fe8d6e970327c5445662d1a512a4d`

The study JSON carries the numeric calibration targets, fitted values, and diagnostics.
See [methods](../../docs/methods.md) and the [evidence ledger](../../docs/evidence.md).
