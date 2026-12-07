# Evidence ledger

The [November 28, 2026 snapshot](../data/evidence-2026-q4.json) records the evidence available to the initial US baseline. It keeps benchmark results, published economic measures, research estimates and known gaps visible alongside the simulation. The model reads its assumptions from a separate config. Review changes to those assumptions explicitly.

## What each signal can tell you

| Question | Measure to track | Interpretation |
| --- | --- | --- |
| What can models do? | METR task time horizons with the suite and success threshold stated | A benchmark-based capability signal. Keep the same task suite and success threshold when comparing vintages. |
| How widely and deeply are firms using AI? | Census share of firms reporting AI use and functions covered among adopters | The denominators differ. A firm-level use share cannot estimate the share of tasks firms deploy AI on without additional evidence. |
| Is the hiring mix changing? | Entry-level posting share with total posting volume, and actual hires and layoffs where comparable | Openings, hires, separations and current employment describe different stages. Changes in total posting volume can move junior opportunities even when their share is flat. |
| Which workers are finding work? | Employment by age and occupation exposure, with explicit peer comparison | A cohort-specific estimate. Examine hiring, separations and participation separately when possible. |
| Is output per hour moving? | BLS nonfarm business productivity relative to the same quarter a year earlier | A measured outcome that includes all contributing causes. The modeled GDP result is a level difference relative to a scenario counterfactual. |
| How long does new capability take to reach production? | Months between technical availability and a measurable level of routine use in the same workflow | An evidence gap at launch. Seek deployment cohorts with documented start dates, adoption thresholds, review demand and workflow scope. |

## Definitions that matter

- The BGI rows use the November 24, 2026 version 16 PDF linked by the publisher. The entry-level posting figures use the same information-sector denominator, including postings that omit an experience requirement. The 26.1% mean covers July 2025 through June 2026. The 27.3% mean covers January 2021 through June 2026 and includes that more recent period. Cite the report's own unrounded estimates if quoting its relative change. [BGI and RAISE US, Figure 5 and methodology](https://www.burningglassinstitute.org/research/fewer-rungs-new-bridges)
- BGI estimates that AI could help a newcomer address 31% of the skills gap across 2,741 selected step-up moves, weighted by gap size. This is a measure of estimated assistance with missing posted skills. Reemployment, wages and retention require separate measures. [BGI and RAISE US, Figure 7 and methodology](https://www.burningglassinstitute.org/research/fewer-rungs-new-bridges)
- The Stanford gap compares employment of workers aged 22–25 in the two most AI-exposed occupation quintiles with a path tracking peers of the same age in the three least exposed quintiles. Keep it separate from the model's index of entry-level hires. [Stanford Digital Economy Lab, section 2.2](https://digitaleconomy.stanford.edu/app/uploads/2026/08/Canaries_August2026.pdf)

## Row format

Each snapshot has an `as_of` date and an `observations` list. Each row records a stable ID, measure, geography, population, observation period, publisher's release date, unit, value, status, primary link and interpretation. Preserve the publisher's date precision. A `gap` row records a question with a null date, source and value. For a released observation, `observed` means a published survey or statistical reading, `research_estimate` means a study-specific result, and `benchmark` means performance on a defined test. These labels describe how the evidence was produced. Use the interpretation field for sample limits, revision status, comparability and attribution.

[How to refresh a vintage](maintenance.md)
