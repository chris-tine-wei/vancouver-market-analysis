#!/usr/bin/env python3
"""
Fixture suite: runs the REAL pipeline (../build.py) against the miniature
source files in raw/, then checks every output against values worked out by
hand from those files. There is no second copy of the pipeline here, so the
fixtures test exactly the code that builds the published data.

    cd fixtures && python3 build.py

What the fixtures contain, and what must come out:
  3 tracts of 2 km2 each, west (9330001.00) to east (9330003.00)
  storefront survey: 3 units per tract. West has 1 "Vacant", middle has 1
      "Vacant UC" (under construction, counted as vacant), east has none.
  licences: west has 2 food + 1 health (health is excluded from biz).
      Middle has one gas station holding two licences (gas station and food
      retail), which count as two licences, plus 1 beauty. East has 1 bank and
      1 gym. One licence sits outside every tract and must be dropped.
"""
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
run = subprocess.run([sys.executable, str(HERE.parent / "build.py"),
                      "--raw", str(HERE / "raw"), "--out", str(HERE / "out")],
                     capture_output=True, text=True)
print(run.stdout)
if run.returncode != 0:
    print(run.stderr)
    sys.exit("pipeline failed on the fixtures")

t = pd.read_csv(HERE / "out" / "tracts.csv", dtype={"CTUID": str}).set_index("CTUID")
EXPECT = {
    #             units vacant shop_units biz food retail personal financial health
    "9330001.00": (3, 1, 2, 2, 2, 0, 0, 0, 1),
    "9330002.00": (3, 1, 2, 3, 0, 2, 1, 0, 0),
    "9330003.00": (3, 0, 3, 2, 0, 0, 1, 1, 0),
}
COLS = ["units", "vacant", "shop_units", "biz", "food", "retail", "personal",
        "financial", "health"]
fails = []
for ct, want in EXPECT.items():
    got = tuple(int(t.loc[ct, c]) for c in COLS)
    if got != want:
        fails.append(f"{ct}: expected {dict(zip(COLS, want))}, got {dict(zip(COLS, got))}")
if fails:
    sys.exit("FIXTURE FAILURES:\n  " + "\n  ".join(fails))
print(f"fixtures: all {len(EXPECT)} tracts match the hand-worked values "
      f"({len(COLS)} columns each)")
