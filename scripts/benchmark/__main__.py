"""CLI entry point for `python -m scripts.benchmark`."""

import sys

from scripts.benchmark.runner import main

if __name__ == "__main__":
    sys.exit(main())
