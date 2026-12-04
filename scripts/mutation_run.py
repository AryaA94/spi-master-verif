#!/usr/bin/env python3
"""Mutation testing: does the testbench catch deliberate RTL bugs? (M6)

Each mutation is an `ifdef MUT_* block in rtl/spi_master.sv (off by default).
For every mutation, this script builds the RTL with that one define and runs:
  * the directed suite at DIRECTED_PARAMS (8 tests x 4 modes each)
  * the constrained-random test for RANDOM_SEEDS (params picked by the seed)
It reports how many tests failed, which protocol-monitor checks fired, and
whether the bug was caught (at least one failing test). A "control" run with
no mutation must pass, or the table means nothing.

Usage: scripts/mutation_run.py [--jobs 4] [--sim verilator] [--only MUT_X ...]
Writes tests/results_mutation/summary.md (the table that goes in the README).
"""

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_results import count_results  # noqa: E402
from random_run import params_for_seed  # noqa: E402

# name -> what the bug does (must match the `ifdef blocks in the RTL)
MUTATIONS = {
    "MUT_CPHA_EDGE": "wrong sampling edge for CPHA=1 (CPHA ignored)",
    "MUT_CPHA_LIVE": "uses live cpha input instead of the value captured at start",
    "MUT_BIT_COUNT": "off-by-one bit count (N-1 bits per transfer)",
    "MUT_CS_EARLY": "cs_n releases one clock early",
    "MUT_LSB_FIRST": "bit order swapped (LSB first, tx and rx)",
    "MUT_DONE_STUCK": "done stuck high after the first transfer",
    "MUT_DIV_OFF": "clock divider off by one (half-period CLK_DIV+1)",
    "MUT_SCLK_IDLE": "SCLK idles low regardless of cpol",
    "MUT_START_BUSY": "start while busy reloads tx data",
    "MUT_RESET_CS": "reset does not release cs_n",
    "MUT_MOSI_ON_SAMPLE": "MOSI also changes on sampling edges",
}
DIRECTED_PARAMS = [(8, 1), (8, 4), (16, 3)]
RANDOM_SEEDS = [1, 2, 3]


def make(args, results_dir, env_extra):
    env = dict(os.environ, **env_extra)
    cmd = ["make", "-C", str(ROOT / "tests"), f"RESULTS_DIR={results_dir}", *args]
    return subprocess.run(cmd, env=env, capture_output=True, text=True)


def run_mutation(mut, sim):
    """Run all suites for one mutation (mut=None: control). Return a result dict."""
    tag = f"_{mut}" if mut else "_control"
    out = ROOT / "tests" / "results_mutation" / tag.lstrip("_")
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*"):
        old.unlink()
    mon_log = out / "monitor.jsonl"
    env = {"MONITOR_LOG": str(mon_log)}
    defines = [f"DEFINES={mut}"] if mut else []
    common = [f"SIM={sim}", f"TAG={tag}", *defines]
    errors = []

    for width, div in DIRECTED_PARAMS:
        p = make(["TOP=spi", f"DATA_WIDTH={width}", f"CLK_DIV={div}", *common], out, env)
        if p.returncode != 0:
            errors.append(f"directed {width}:{div} make exit {p.returncode}")
    for seed in RANDOM_SEEDS:
        width, div = params_for_seed(seed)
        p = make(["TOP=spi_random", f"DATA_WIDTH={width}", f"CLK_DIV={div}",
                  f"RANDOM_SEED={seed}", *common], out, env)
        if p.returncode != 0:
            errors.append(f"random seed {seed} make exit {p.returncode}")

    res = {"mut": mut or "control", "directed": [0, 0], "random": [0, 0],
           "monitor": Counter(), "errors": errors}
    for xml in out.glob("*.xml"):
        total, failed = count_results(xml)
        key = "random" if xml.name.startswith("spi_random") else "directed"
        res[key][0] += total
        res[key][1] += failed
    if mon_log.exists():
        for line in mon_log.read_text().splitlines():
            for check, n in json.loads(line)["fails"].items():
                res["monitor"][check] += 1  # number of tests where this check fired
    res["caught"] = res["directed"][1] + res["random"][1] > 0 or bool(errors)
    return res


def fmt(res):
    d_tot, d_fail = res["directed"]
    r_tot, r_fail = res["random"]
    mon = ", ".join(f"{k} ({v})" for k, v in sorted(res["monitor"].items())) or "none"
    caught = "**caught**" if res["caught"] else "**MISSED**"
    if res["mut"] == "control":
        caught = "pass (expected)" if not res["caught"] else "**CONTROL FAILED**"
    return (f"| `{res['mut']}` | {MUTATIONS.get(res['mut'], 'no bug (baseline)')} | "
            f"{d_fail}/{d_tot} | {r_fail}/{r_tot} | {mon} | {caught} |")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--sim", default="verilator", choices=["verilator", "icarus"])
    ap.add_argument("--only", nargs="*", help="run only these mutations")
    args = ap.parse_args(argv)

    muts = args.only or list(MUTATIONS)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(lambda m: run_mutation(m, args.sim), [None, *muts]))

    header = ("| Mutation | Bug | Directed tests failed | Random seeds failed | "
              "Monitor checks that fired (tests) | Result |\n|---|---|---|---|---|---|")
    lines = [header] + [fmt(r) for r in results]
    caught = sum(1 for r in results[1:] if r["caught"])
    control_ok = not results[0]["caught"]
    summary = (f"\n{caught} of {len(muts)} injected bugs caught "
               f"(simulator: {args.sim}; directed params {DIRECTED_PARAMS}; "
               f"random seeds {RANDOM_SEEDS}). Control run: "
               f"{'passed' if control_ok else 'FAILED'}.")
    text = "\n".join(lines) + "\n" + summary + "\n"
    print(text)
    for r in results:
        for e in r["errors"]:
            print(f"note: {r['mut']}: {e}")
    out = ROOT / "tests" / "results_mutation" / "summary.md"
    out.write_text(text)
    return 0 if control_ok and caught == len(muts) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
