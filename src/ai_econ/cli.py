"""Offline command-line entry point."""

import argparse
import sys
from pathlib import Path

from ai_econ import __version__
from ai_econ.evidence import load_evidence
from ai_econ.io import MAX_JSON_BYTES, display_json, json_digest, read_json, read_regular_bytes
from ai_econ.study import run_study, verify_study


def _study_arguments(parser):
    parser.add_argument("--config", required=True, type=Path, help="US scenario input JSON")
    parser.add_argument("--mobility-config", required=True, type=Path, help="Mobility input JSON")
    parser.add_argument("--evidence", required=True, type=Path, help="Dated evidence snapshot JSON")


def _parser():
    parser = argparse.ArgumentParser(
        prog="ai-econ", description="Reproduce US AI diffusion and labor-market scenarios offline."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="write a reproducible study as JSON to stdout")
    _study_arguments(run)
    run.add_argument("--runs", type=int, help="override baseline draw count")
    run.add_argument("--grid-runs", type=int, help="override draw count per sensitivity cell")

    render = commands.add_parser("render", help="render study JSON as Markdown to stdout")
    render.add_argument("study", type=Path)

    verify = commands.add_parser("verify", help="replay a frozen release and check its report")
    _study_arguments(verify)
    verify.add_argument("--study", required=True, type=Path)
    verify.add_argument("--report", required=True, type=Path)

    mobility = commands.add_parser("mobility", help="run the illustrative career access experiment")
    mobility.add_argument("config", type=Path)
    evidence = commands.add_parser("evidence", help="validate a dated evidence snapshot")
    evidence.add_argument("snapshot", type=Path)
    return parser


def _read_inputs(args):
    from ai_econ.mobility import read_mobility_input
    from ai_econ.model import load_config

    return (
        load_config(args.config),
        read_mobility_input(args.mobility_config),
        load_evidence(args.evidence),
    )


def _run(args):
    if args.command == "evidence":
        snapshot = load_evidence(args.snapshot)
        return f"{snapshot['as_of']}: {len(snapshot['observations'])} evidence rows ({json_digest(snapshot)})\n"
    if args.command == "mobility":
        from ai_econ.mobility import load_mobility_config, run_mobility

        return display_json(run_mobility(load_mobility_config(args.config)))
    if args.command == "run":
        return display_json(
            run_study(*_read_inputs(args), runs=args.runs, grid_runs=args.grid_runs)
        )

    from ai_econ.report import render_study

    stored = read_json(args.study)
    rendered = render_study(stored)
    if args.command == "render":
        return rendered
    model_inputs = _read_inputs(args)
    if read_regular_bytes(args.report, limit=MAX_JSON_BYTES) != rendered.encode("utf-8"):
        raise ValueError("rendered report differs from the frozen study")
    verify_study(stored, run_study(*model_inputs))
    return f"Verified {stored['model']['vintage']} release study and generated report.\n"


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        result = _run(args)
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        OverflowError,
        RuntimeError,
        RecursionError,
    ) as error:
        print(f"ai-econ: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(result)
    return 0
