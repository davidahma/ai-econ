import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ai_econ.cli import main
from ai_econ.io import MAX_JSON_BYTES
from ai_econ.report import integration_exhibit, render_study

ROOT = Path(__file__).resolve().parents[1]
INPUTS = [
    "--config",
    str(ROOT / "configs/2026-q4.json"),
    "--mobility-config",
    str(ROOT / "configs/teller-to-accounting.json"),
    "--evidence",
    str(ROOT / "data/evidence-2026-q4.json"),
]
FROZEN = ROOT / "releases/2026-q4"


def test_cli_runs_and_renders_in_an_unrelated_directory(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    args = ["run", *INPUTS, "--runs", "32", "--grid-runs", "16"]
    assert main(args) == 0
    output = capsys.readouterr().out
    assert main(args) == 0
    assert capsys.readouterr().out == output
    path = tmp_path / "study.json"
    path.write_text(output, encoding="utf-8")
    study = json.loads(output)
    assert study["model"]["runs"] == 32
    assert study["model"]["grid_runs"] == 16
    assert study["model"]["config_sha256"] == study["inputs"]["model_sha256"]
    assert main(["render", str(path)]) == 0
    assert "Calibration at 2030-Q1" in capsys.readouterr().out


def test_verification_detects_a_changed_release_report(tmp_path, capsys):
    report = tmp_path / "report.md"
    report.write_bytes((FROZEN / "report.md").read_bytes() + b"changed\n")
    assert (
        main(["verify", *INPUTS, "--study", str(FROZEN / "study.json"), "--report", str(report)])
        == 2
    )
    result = capsys.readouterr()
    assert result.out == ""
    assert "report differs" in result.err


def test_model_and_evidence_cutoff_dates_must_match(tmp_path, capsys):
    config = json.loads(Path(INPUTS[1]).read_text(encoding="utf-8"))
    config["evidence_as_of"] = "2026-11-27"
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assert main(["run", "--config", str(path), *INPUTS[2:], "--runs", "1"]) == 2
    assert "cutoff dates must match" in capsys.readouterr().err


def test_readme_exhibit_matches_the_published_study():
    model = json.loads((FROZEN / "study.json").read_text(encoding="utf-8"))["model"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    start = "<!-- integration-exhibit:start -->\n"
    stop = "\n<!-- integration-exhibit:end -->"
    assert readme.split(start, 1)[1].split(stop, 1)[0] == "\n".join(integration_exhibit(model))


@pytest.mark.parametrize("kind", ["oversized file", "fifo"])
def test_verification_rejects_invalid_report_files(tmp_path, kind):
    report = tmp_path / "report.md"
    if kind == "fifo":
        if not hasattr(os, "mkfifo"):
            pytest.skip("named pipes require POSIX")
        os.mkfifo(report)
    else:
        with report.open("wb") as stream:
            stream.truncate(MAX_JSON_BYTES + 1)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ai_econ",
            "verify",
            *INPUTS,
            "--study",
            str(FROZEN / "study.json"),
            "--report",
            str(report),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert result.returncode == 2
    assert ("regular file" if kind == "fifo" else "exceeds") in result.stderr


def test_renderer_validates_metadata_and_does_not_point_to_a_stale_vintage(tmp_path, capsys):
    study = json.loads((FROZEN / "study.json").read_text(encoding="utf-8"))
    study["model"]["vintage"] = "2027-q1"
    rendered = render_study(study)
    assert "2027-q1 scenario study" in rendered
    assert "docs/evidence.md" in rendered
    assert "docs/2026-q4.md" not in rendered

    study["model"]["seed"] = "not a numeric seed\n"
    path = tmp_path / "study.json"
    path.write_text(json.dumps(study), encoding="utf-8")
    assert main(["render", str(path)]) == 2
    result = capsys.readouterr()
    assert result.out == ""
    assert "invalid seed" in result.err


def test_verification_detects_numeric_drift_even_when_a_report_matches(tmp_path, capsys):
    study = json.loads((FROZEN / "study.json").read_text(encoding="utf-8"))
    study["model"]["baseline"]["gdp_uplift_pct"]["median"] += 0.1
    frozen = tmp_path / "study.json"
    frozen.write_text(json.dumps(study), encoding="utf-8")
    report = tmp_path / "report.md"
    report.write_text(render_study(study), encoding="utf-8")
    assert main(["verify", *INPUTS, "--study", str(frozen), "--report", str(report)]) == 2
    assert "different numeric result" in capsys.readouterr().err
