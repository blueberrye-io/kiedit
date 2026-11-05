#!/usr/bin/env python3
"""Generate all JL demo circuit SVGs."""

import importlib.util
import sys
from pathlib import Path

DEMO_DIR = Path(__file__).parent

demos = sorted(DEMO_DIR.glob("[0-9][0-9]_*.py"))
print(f"Found {len(demos)} demo circuits:\n")

ok, fail = 0, 0
for path in demos:
    name = path.stem
    print(f"{'─' * 50}")
    print(f"  {name}")
    print(f"{'─' * 50}")
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ok += 1
    except Exception as e:
        print(f"  FAILED: {e}")
        fail += 1
    print()

print(f"{'=' * 50}")
print(f"  {ok} OK, {fail} failed")
