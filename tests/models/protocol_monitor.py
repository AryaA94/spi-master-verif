"""Protocol monitor: checks the SPI pin rules on every clock edge (M4).

Why Python and not SystemVerilog assertions: Verilator 5.020 accepts
concurrent SVA, but Icarus Verilog 12 rejects it (syntax error on
`assert property`, checked in M4). Writing the checks as a cocotb monitor
lets the same checks run on both simulators.

The monitor samples every signal after each rising clk edge (ReadOnly),
so "edge k" below means the values just after rising edge k.
It never raises during a run: it collects violations, and the test calls
`assert_clean()` at the end, so one run reports every problem.

Checks (spec rule in brackets):
  P1 cs_n_iff_busy      cs_n is low exactly when busy is high          [R3]
  P2 sclk_idle_cpol     while cs_n is high, sclk equals cpol           [R4]
  P3 edge_count         2N SCLK edges per transfer, N of them sampling  [R6]
  P4 mosi_stable        while cs_n is low, MOSI changes only together
                        with a launch edge (so it is stable around
                        every sampling edge)                            [R6]
  P5 done_one_cycle     done is high for exactly one clock, and only on
                        the edge where cs_n rises                       [R8]
  P6 timing             SCLK edge k comes k*CLK_DIV clocks after cs_n
                        falls; cs_n rises after (2N+1)*CLK_DIV          [R5, R8]
Transfers cut short by reset are not checked by P3/P6 (R11 allows it).
"""

import json
import os
from collections import Counter

import cocotb
from cocotb.triggers import ReadOnly, RisingEdge
from cocotb.utils import get_sim_time

CHECK_NAMES = (
    "cs_n_iff_busy",
    "sclk_idle_cpol",
    "edge_count",
    "mosi_stable",
    "done_one_cycle",
    "timing",
)


class ProtocolMonitor:
    def __init__(self, dut, width, clk_div, max_reports=20):
        self.dut = dut
        self.n = width
        self.clk_div = clk_div
        self.max_reports = max_reports
        self.violations = []          # first few messages, for the log
        self.fail_counts = Counter()  # violations per check name
        self.pass_counts = Counter()  # passed evaluations per check name
        self.transfers_checked = 0
        self._task = None
        self._t = "0ns"

    def start(self):
        """Start checking. Call after the first reset has been released."""
        self._task = cocotb.start_soon(self._run())

    # -- bookkeeping ---------------------------------------------------------

    def _check(self, name, ok, msg):
        if ok:
            self.pass_counts[name] += 1
        else:
            self.fail_counts[name] += 1
            if len(self.violations) < self.max_reports:
                self.violations.append(f"[{name}] t={self._t}: {msg}")

    def summary(self):
        total_pass = sum(self.pass_counts.values())
        total_fail = sum(self.fail_counts.values())
        per = ", ".join(f"{n}={self.fail_counts[n]}" for n in CHECK_NAMES if self.fail_counts[n])
        return (f"protocol monitor: {self.transfers_checked} transfers, "
                f"{total_pass} check evaluations passed, {total_fail} failed"
                + (f" ({per})" if per else ""))

    def record(self, test_name):
        """Append this test's per-check fail counts to $MONITOR_LOG (JSON lines).

        Used by scripts/mutation_run.py to report which checks caught a bug.
        """
        path = os.environ.get("MONITOR_LOG")
        if path:
            with open(path, "a") as f:
                f.write(json.dumps({"test": test_name, "fails": dict(self.fail_counts),
                                    "passes": dict(self.pass_counts)}) + "\n")

    def assert_clean(self):
        assert not self.fail_counts, (
            f"{self.summary()}; first: {self.violations[0] if self.violations else ''}"
        )

    # -- the checker ---------------------------------------------------------

    async def _run(self):
        dut = self.dut
        n, div = self.n, self.clk_div
        cycle = 0
        prev = None       # values after the previous edge
        in_xfer = False
        aborted = False
        start_cycle = 0
        cpol_x = cpha_x = 0   # mode captured when cs_n fell
        edges = []            # cycle numbers of SCLK edges in this transfer

        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            cycle += 1
            self._t = f"{get_sim_time('ns')}ns"
            cur = dict(
                rst_n=int(dut.rst_n.value), cs_n=int(dut.cs_n.value),
                busy=int(dut.busy.value), done=int(dut.done.value),
                sclk=int(dut.sclk.value), mosi=int(dut.mosi.value),
                cpol=int(dut.cpol.value), cpha=int(dut.cpha.value),
            )
            in_reset = cur["rst_n"] == 0

            # P1: cs_n low <=> busy high.
            self._check("cs_n_iff_busy", cur["cs_n"] == 1 - cur["busy"],
                        f"cs_n={cur['cs_n']} busy={cur['busy']}")

            # P2: idle SCLK level follows cpol (sampled at this same edge).
            if cur["cs_n"] == 1:
                self._check("sclk_idle_cpol", cur["sclk"] == cur["cpol"],
                            f"cs_n high but sclk={cur['sclk']}, cpol={cur['cpol']}")

            # P5: done lasts one clock and only comes with cs_n rising.
            if prev is not None:
                if prev["done"] == 1:
                    self._check("done_one_cycle", cur["done"] == 0, "done high for 2+ clocks")
                if cur["done"] == 1:
                    self._check("done_one_cycle", prev["cs_n"] == 0 and cur["cs_n"] == 1,
                                "done without cs_n rising on the same edge")

            if in_reset and in_xfer:
                aborted = True

            # Transfer tracking.
            if prev is not None and prev["cs_n"] == 1 and cur["cs_n"] == 0:
                in_xfer, aborted = True, in_reset
                start_cycle = cycle
                cpol_x, cpha_x = cur["cpol"], cur["cpha"]
                edges = []
            elif in_xfer and cur["cs_n"] == 0 and prev is not None:
                sclk_edge = cur["sclk"] != prev["sclk"]
                mosi_changed = cur["mosi"] != prev["mosi"]
                if sclk_edge:
                    edges.append(cycle)
                    leading = cur["sclk"] != cpol_x
                    sample = leading if cpha_x == 0 else not leading
                    if mosi_changed:
                        self._check("mosi_stable", not sample,
                                    f"MOSI changed on sampling edge {len(edges)}")
                    else:
                        self._check("mosi_stable", True, "")
                elif mosi_changed:
                    self._check("mosi_stable", False,
                                f"MOSI changed between SCLK edges (after edge {len(edges)})")
            elif in_xfer and cur["cs_n"] == 1:
                # Transfer ended at this edge. An SCLK change on this same edge
                # (cpol changed mid-transfer) is the return to idle, not an edge.
                in_xfer = False
                if not aborted:
                    self.transfers_checked += 1
                    n_sample = 0
                    lvl = cpol_x
                    for _ in edges:
                        lvl ^= 1
                        leading = lvl != cpol_x
                        n_sample += leading if cpha_x == 0 else (not leading)
                    self._check("edge_count", len(edges) == 2 * n and n_sample == n,
                                f"{len(edges)} SCLK edges, {n_sample} sampling (want {2*n}, {n})")
                    want = [start_cycle + k * div for k in range(1, 2 * n + 1)]
                    self._check("timing", edges == want,
                                f"SCLK edges at {[e - start_cycle for e in edges][:6]}..., "
                                f"want multiples of CLK_DIV={div}")
                    self._check("timing", cycle - start_cycle == (2 * n + 1) * div,
                                f"cs_n low for {cycle - start_cycle} clocks, "
                                f"want {(2 * n + 1) * div}")

            prev = cur
