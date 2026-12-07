# Monthly refresh and quarterly publication

## Monthly evidence check

1. Check for releases from the existing series and papers in the [evidence ledger](evidence.md). Record a new data vintage using the observation period, publisher's release date, source link and original definitions. Preserve old snapshots.
2. Check comparability before drawing a trend. Keep questionnaire changes, sample coverage, seasonal adjustments, revisions and newly identified gaps in the interpretation. For macroeconomic series with available vintages, use the release data available at the cutoff. [ALFRED real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)
3. Record the evidence even when it leaves model settings alone. A new posting share, for example, can be relevant without quantifying actual hires or changing a scenario probability.

## Quarterly public note

1. Freeze the new `as_of` date. Record the evidence file, config, code version and seed together. Follow the [README quickstart](../README.md) to regenerate the JSON output and Markdown report.
2. Summarize new findings and revisions to older data. Explain each changed assumption, its source, which competing interpretation still fits, and what would reverse the change. Keep those edits distinct from changes to equations or metric definitions.
3. Compare the new release with the previous vintage under the same definitions where practical. If a metric definition changed, document it and preserve the original results. Publish the report, its inputs and a short note together.

Release model changes when their checks pass. Publish material corrections promptly with the affected vintage, prior claim, corrected claim, rationale and regenerated output. Each publication should remain reproducible from a fresh checkout of the matching tag.
