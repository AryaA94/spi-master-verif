#!/usr/bin/env python3
"""Merge coverage YAML files from many random runs and report (M5).

Usage: scripts/coverage_report.py [YAML ...]
Default input: tests/results/coverage/*.yml. Writes the merged database to
tests/results/coverage_merged.yml and prints, for each coverpoint and for the
main cross, covered bins / total bins, then every uncovered cross bin (hole).

Percentages are bins covered / bins total, as computed by cocotb-coverage's
merge (nothing is rounded up: 100% is printed only if every bin was hit).
"""

import sys
from pathlib import Path

import yaml
from cocotb_coverage.coverage import merge_coverage

ROOT = Path(__file__).resolve().parents[1]
CROSS = "spi.cross.mode_div_data_gap"
POINTS = ["spi.mode", "spi.clk_div", "spi.tx_data", "spi.gap",
          "spi.miso_data", "spi.data_width", "spi.event"]


def load_merged(files, out):
    # merge_coverage calls `logger(message)`, so it wants a function.
    merge_coverage(lambda _msg: None, str(out), *[str(f) for f in files])
    with open(out) as f:
        return yaml.load(f, Loader=yaml.Loader)


def main(argv):
    files = [Path(a) for a in argv] or sorted((ROOT / "tests/results/coverage").glob("*.yml"))
    if not files:
        print("coverage_report: no coverage files (run scripts/random_run.py first)")
        return 2
    out = ROOT / "tests/results/coverage_merged.yml"
    db = load_merged(files, out)

    print(f"coverage_report: merged {len(files)} run(s) -> {out.relative_to(ROOT)}")
    print(f"{'item':<34}{'covered':>9}{'bins':>6}{'percent':>9}")
    for name in POINTS + [CROSS]:
        item = db[name]
        print(f"{name:<34}{item['coverage']:>9}{item['size']:>6}{item['cover_percentage']:>8.2f}%")

    holes = [b for b, hits in db[CROSS]["bins:_hits"].items() if hits == 0]
    print(f"\ncross holes (mode, CLK_DIV bin, tx data, gap): {len(holes)}")
    for b in holes:
        print(f"  {b}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
