import json
from pathlib import Path

import pytest

from ai_econ.evidence import load_evidence
from ai_econ.io import json_digest, read_json

ROOT = Path(__file__).resolve().parents[1]


def test_release_snapshot_identifies_distinct_bgi_signals():
    release = load_evidence(ROOT / "data/evidence-2026-q4.json")
    assert release["as_of"] == "2026-11-28"
    bgi_rows = [
        row
        for row in release["observations"]
        if row["source"] and "burningglassinstitute" in row["source"]
    ]
    assert {26.1, 27.3, 31.0} <= {row["value"] for row in bgi_rows}


@pytest.mark.parametrize("body", ['{"a":1,"a":2}', '{"x":NaN}', '{"x":1e999}', "[]"])
def test_strict_json_rejects_invalid_inputs(tmp_path, body):
    path = tmp_path / "invalid.json"
    path.write_text(body)
    with pytest.raises((ValueError, TypeError)):
        read_json(path)


@pytest.mark.parametrize(
    "changes",
    [
        {"released_on": "2026-11-29"},
        {"released_on": "2026-12"},
        {"value": True},
        {"status": "gap", "value": 0},
        {"source": "http://example.com/x"},
        {"source": "https://name:password@example.com/x"},
    ],
)
def test_ledger_rejects_misdated_or_invalid_sources(tmp_path, changes):
    row = {
        "id": "example-data",
        "measure": "test",
        "geography": "US",
        "population": "test",
        "period": "2026 Q3",
        "released_on": "2026-10",
        "unit": "percent",
        "value": 2.5,
        "status": "observed",
        "source": "https://example.com/source",
        "interpretation": "Test.",
    }
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps({"as_of": "2026-11-28", "observations": [row | changes]}))
    with pytest.raises((ValueError, TypeError)):
        load_evidence(path)


def test_provenance_hash_is_order_independent():
    assert json_digest({"a": "US", "b": 2}) == json_digest({"b": 2, "a": "US"})
