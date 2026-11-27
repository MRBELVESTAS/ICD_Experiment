#!/usr/bin/env python3
"""Entry point: python tools/icd.py <command>   (needs ckdl and jinja2, e.g. the SWIM virtualenv)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from icdlib.cli import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
