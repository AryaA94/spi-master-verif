#!/usr/bin/env python3
"""Regression: directed suite + N random seeds + coverage, with a summary table (M7).

Stages:
  1. directed  - `make test` (8 tests x 4 modes at every PARAMS set, + smoke)
  2. random    - seeds 1..N, each picks DATA_WIDTH and CLK_DIV from the seed
  3. closure   - CLOSURE_RUNS: extra random runs with CLK_DIV pinned, added in
                 M5 because seeds 1..20 never picked CLK_DIV=1 (coverage hole)
  4. coverage  - merge every random run's coverage file and report the cross

Usage: scripts/regress.py [--seeds N] [--sim verilator|icarus] [--no-closure]
Writes the table to tests/results/regression_summary.md as well.
"""

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_results import count_results  # noqa: E402
from random_run import run_seed  # noqa: E402

# (seed, DATA_WIDTH, CLK_DIV): random runs with the divider pinned (see M5).
CLOSURE_RUNS = [(21, 8, 1), (22, 16, 1), (23, 8, 2)]
RESULTS = ROOT / "tests" / "results"


def directed(sim):
    t0 = time.time()
    proc = subprocess.run(["make", "-C", str(ROOT), "test", f"SIM={sim}"],
                          capture_output=True, text=True)
    total = failed = 0
    for xml in RESULTS.glob("*.xml"):
        t, f = count_results(xml)
        total += t
        failed += f
    if proc.returncode != 0 and failed == 0:
        failed = max(failed, 1)  # build error etc.: never report a silent pass
        print(proc.stdout[-2000:], proc.stderr[-2000:])
    return dict(stage="directed (+smoke), 6 param sets", runs=total, passed=total - failed,
                failed=failed, secs=time.time() - t0, note="tests")


def random_stage(name, runs, sim):
    t0 = time.time()
    failed_seeds = []
    for seed, width, div in runs:
        _, _, ok = run_seed(seed, sim, 200, width, div)
        if not ok:
            failed_seeds.append(seed)
    note = "seeds, 200 transfers each"
    if failed_seeds:
        note += f"; FAILED seeds {failed_seeds}"
    return dict(stage=name, runs=len(runs), passed=len(runs) - len(failed_seeds),
                failed=len(failed_seeds), secs=time.time() - t0, note=note)


def coverage():
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "coverage_report.py")],
                          capture_output=True, text=True)
    print(proc.stdout)
    line = next((l for l in proc.stdout.splitlines()
                 if l.startswith("spi.cross.mode_div_data_gap")), "")
    parts = line.split()
    if len(parts) < 4:
        return "coverage report failed"
    return f"cross mode x div x data x gap: {parts[1]}/{parts[2]} bins ({parts[3]})"


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--sim", default="verilator", choices=["verilator", "icarus"])
    ap.add_argument("--no-closure", action="store_true")
    args = ap.parse_args(argv)

    rows = [directed(args.sim)]  # `make test` clears tests/results first
    shutil.rmtree(RESULTS / "coverage", ignore_errors=True)
    rows.append(random_stage(f"random, seeds 1-{args.seeds}",
                             [(s, None, None) for s in range(1, args.seeds + 1)], args.sim))
    if not args.no_closure:
        rows.append(random_stage("random, coverage-closure runs", CLOSURE_RUNS, args.sim))
    cov = coverage()

    lines = [f"Regression on {args.sim}\n",
             "| Stage | Runs | Passed | Failed | Time (s) | Unit |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['stage']} | {r['runs']} | {r['passed']} | {r['failed']} | "
                     f"{r['secs']:.0f} | {r['note']} |")
    lines.append(f"\nFunctional coverage: {cov}")
    ok = all(r["failed"] == 0 for r in rows)
    lines.append(f"Overall: {'PASS' if ok else 'FAIL'}")
    text = "\n".join(lines) + "\n"
    print(text)
    (RESULTS / "regression_summary.md").write_text(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
