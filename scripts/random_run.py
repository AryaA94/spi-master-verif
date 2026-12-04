#!/usr/bin/env python3
"""Run the constrained-random SPI test for one seed (or several).

The seed decides everything: DATA_WIDTH (8 or 16), CLK_DIV (1..8), and,
inside the test, every mode, data word and gap. So any failure can be
replayed exactly with the command this script prints.

Usage:
  scripts/random_run.py SEED [SEED ...] [--sim verilator|icarus] [--transfers N]
                        [--width 8|16] [--clk-div 1..8]
--width / --clk-div override what the seed would pick (used to close
coverage holes on purpose). Each run also writes a coverage YAML file to
tests/results/coverage/ (merged by scripts/coverage_report.py).
"""

import argparse
import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_results import count_results  # noqa: E402

WIDTHS = (8, 16)
CLK_DIV_RANGE = (1, 8)


def params_for_seed(seed):
    """Build parameters picked from the seed (separate stream from the test's)."""
    rng = random.Random(f"params-{seed}")
    return rng.choice(WIDTHS), rng.randint(*CLK_DIV_RANGE)


def run_seed(seed, sim, transfers, width=None, clk_div=None):
    seed_width, seed_div = params_for_seed(seed)
    width = width or seed_width
    clk_div = clk_div or seed_div
    results_dir = ROOT / "tests" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    name = f"spi_random_{sim}_w{width}_d{clk_div}_s{seed}"
    cov_dir = results_dir / "coverage"
    cov_dir.mkdir(exist_ok=True)
    env = dict(os.environ, RANDOM_LOG=str(results_dir / f"{name}.log"),
               COVERAGE_FILE=str(cov_dir / f"{name}.yml"))
    cmd = ["make", "-C", str(ROOT / "tests"), "TOP=spi_random", f"SIM={sim}",
           f"DATA_WIDTH={width}", f"CLK_DIV={clk_div}", f"RANDOM_SEED={seed}",
           f"NUM_TRANSFERS={transfers}"]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    xml = results_dir / f"{name}.xml"
    if proc.returncode != 0 or not xml.exists():
        print(proc.stdout[-3000:], proc.stderr[-3000:])
        return width, clk_div, False
    total, failed = count_results(xml)
    return width, clk_div, total > 0 and failed == 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("seeds", nargs="+", type=int)
    ap.add_argument("--sim", default="verilator", choices=["verilator", "icarus"])
    ap.add_argument("--transfers", type=int, default=200)
    ap.add_argument("--width", type=int, choices=[8, 16])
    ap.add_argument("--clk-div", type=int, choices=range(1, 9), metavar="1..8")
    args = ap.parse_args(argv)

    failed = []
    for seed in args.seeds:
        width, clk_div, ok = run_seed(seed, args.sim, args.transfers,
                                      args.width, args.clk_div)
        status = "PASS" if ok else "FAIL"
        print(f"seed={seed:<8} DATA_WIDTH={width:<3} CLK_DIV={clk_div}  "
              f"transfers={args.transfers}  {status}")
        if not ok:
            failed.append(seed)
            print(f"  replay: python3 scripts/random_run.py {seed} --sim {args.sim} "
                  f"--transfers {args.transfers} --width {width} --clk-div {clk_div}")
    print(f"random: {len(args.seeds) - len(failed)}/{len(args.seeds)} seeds passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
