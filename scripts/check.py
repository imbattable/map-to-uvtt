"""Repo verification runner used by scripts/check.ps1 and scripts/check.sh."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DETECT_TESTS = (
    "tests/test_detect.py",
    "tests/test_curved_walls.py",
    "tests/test_pixel_floor.py",
    "tests/test_grid.py",
    "tests/test_lights.py",
    "tests/test_portals.py",
    "tests/test_painted_portals.py",
    "tests/test_wall_cleanup.py",
    "tests/test_benchmark.py",
    "tests/test_benchmark_enclosure.py",
    "tests/test_benchmark_exceptions.py",
    "tests/test_benchmark_probes.py",
    "tests/test_benchmark_portals.py",
    "tests/test_benchmark_visibility.py",
)

FULL_STEPS: tuple[tuple[str, ...], ...] = (
    ("ruff", "check", "src", "tests", "scripts"),
    ("ruff", "format", "--check", "src", "tests", "scripts"),
    ("pyright",),
    ("deno", "check", "src/enrich_uvtt/static/", "tests/js/"),
    ("deno", "test", "tests/js/"),
    (sys.executable, "scripts/check_glossary.py"),
    (sys.executable, "-m", "pytest"),
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run repository checks.")
    parser.add_argument(
        "--detect",
        action="store_true",
        help="Run only the fast detection, grid, light, portal, cleanup, and benchmark suites.",
    )
    args = parser.parse_args(argv)
    steps: tuple[tuple[str, ...], ...] = (
        ((sys.executable, "-m", "pytest", *DETECT_TESTS),) if args.detect else FULL_STEPS
    )
    for step in steps:
        code = subprocess.run(step, cwd=ROOT).returncode
        if code:
            return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
