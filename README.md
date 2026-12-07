# AI and the U.S. economy

**How much does the economic impact of AI depend on how fast companies put it to work?** This project runs U.S. scenarios through 2031, separating what AI can do, which firms use it, and how quickly new capabilities reach those firms. Every release includes the assumptions, source ledger, code, and results needed to replay it.

## The 2026 Q4 study

Hold a late-2028 capability breakthrough and the random draws fixed. Change how strongly better AI speeds adoption, then change how quickly adopters can use new capabilities.

<!-- integration-exhibit:start -->
| Median 2031-Q4 GDP uplift | 24.0-month lag | 13.5-month lag |
| --- | --- | --- |
| Adoption feedback 0.00 | 15.8% | 19.8% |
| Adoption feedback 0.50 | 24.7% | 30.9% |
<!-- integration-exhibit:end -->

The figures show GDP relative to a modeled no-AI path. The top row gives better capability no direct effect on how fast firms adopt. The second links the two. A 24-month adjustment lag closes one-eighth of the gap between deployed and frontier capability each quarter. These are deliberately wide conditional scenarios. In the blended study, halving the assumed mapping from AI use to output lowers the median GDP difference from 11.4% to 5.7%. [2026 Q4 results](releases/2026-q4/report.md)

The labor analysis asks two separate questions. The national scenarios track pressure on entry-level hiring, reemployment, and unemployment. A fictional bank teller cohort tests how access to supervised accounting roles might change placements and time out of work when openings are scarce. [Mobility case](docs/mobility.md)

## Reproduce the study

From the repository root, use Python 3.12 and [uv 0.13.13](https://docs.astral.sh/uv/getting-started/installation/). Setup installs locked dependencies using the build backend bundled in that version of uv. The study and checks then run offline.

```sh
uv sync --locked
uv run --offline --no-sync ai-econ verify \
  --config configs/2026-q4.json \
  --mobility-config configs/teller-to-accounting.json \
  --evidence data/evidence-2026-q4.json \
  --study releases/2026-q4/study.json \
  --report releases/2026-q4/report.md
```

To try your own assumptions, copy the model configuration and edit it. Run the same inputs with `ai-econ run` in place of `ai-econ verify`, omit `--study` and `--report`, and redirect standard output to a new JSON file. Pass that file to `ai-econ render` to get Markdown. For a replay with `verify`, store the seed and draw counts in the config rather than supplying command-line draw-count overrides.

## Evidence and updates

The first snapshot uses sources available through November 28, 2026. The most useful new evidence would measure how long comparable workflows take to enter routine use and whether junior hiring moves with postings and employment. The maintenance policy calls for a monthly evidence check, a quarterly public note, and prompt material corrections. [Evidence ledger](docs/evidence.md) · [Q4 note](docs/2026-q4.md) · [Maintenance](docs/maintenance.md)

The working paper scenarios used for calibration are conditional reference points. The reported percentiles and shares come from assumed distributions and the equations in this repo. See the exact model definitions and how they differ from the original analysis. [Methods and limitations](docs/methods.md)

MIT license. [License](LICENSE) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)
