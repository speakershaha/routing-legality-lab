"""Validate a candidate against a separate grid before emitting any bytes."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from legality import LIMIT, Invalid, inspect, load, validate_grid

SOLVER = Path(__file__).with_name("_solver.py")


def read_document(path):
    with path.open("rb") as stream:
        return load(stream.read(LIMIT + 1))


def run_producer(grid):
    return subprocess.run([sys.executable, "-I", "-B", str(SOLVER)],
                          input=json.dumps(grid).encode(), capture_output=True, timeout=10)


def diagnostic(**fields):
    print(json.dumps(fields, sort_keys=True, separators=(",", ":")), file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("grid", type=Path)
    parser.add_argument("--candidate", type=Path, help="read a proposal instead of running the toy solver")
    args = parser.parse_args()
    producer_exit = None
    try:
        grid = read_document(args.grid)
        validate_grid(grid)
        if args.candidate:
            candidate = read_document(args.candidate)
        else:
            child = run_producer(grid)
            producer_exit = child.returncode
            if producer_exit:
                diagnostic(accepted=False, error="producer_failed", producer_exit=producer_exit)
                return 4
            candidate = load(child.stdout)
        verdict = inspect(grid, candidate)
    except Invalid as exc:
        diagnostic(accepted=False, error=str(exc), producer_exit=producer_exit)
        return 3
    except (ValueError, RecursionError):
        diagnostic(accepted=False, error="invalid_json", producer_exit=producer_exit)
        return 3
    except (OSError, subprocess.SubprocessError):
        diagnostic(accepted=False, error="io_or_process_failure", producer_exit=producer_exit)
        return 4

    diagnostic(producer_exit=producer_exit, **verdict)
    if not verdict["accepted"]:
        return 2
    # One output boundary. The only forwarded data are the verified edges.
    result = {"grid": grid, "routes": candidate["routes"]}
    payload = json.dumps(result, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    try:
        sys.stdout.buffer.write(payload)
        sys.stdout.buffer.flush()
    except OSError:
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())

