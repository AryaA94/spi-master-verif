"""Constrained-random test for the SPI master (M3).

Every transfer gets a random SPI mode, random data both ways (zero / ones /
alternating / random) and a random idle gap (0 = back-to-back). On top:
  * POKE_PROB of transfers get a stray start pulse with junk tx_data at a
    random clock while busy (must be ignored: R1, R2)
  * ABORT_PROB of transfers get a reset at a random clock (R11): no done,
    and the next transfer must work normally.
(The first version had neither, and two injected bugs slipped through.)
A scoreboard
checks every transfer against two independent observers: the slave model on
the bus side and a monitor on the host side.

Seed: cocotb seeds from RANDOM_SEED (it prints "Seeding Python random module
with N"). This test uses its own random.Random(RANDOM_SEED), so the same seed
always gives the same transfers. Replay: scripts/random_run.py SEED.

Constraint: a back-to-back transfer (gap 0) keeps the previous mode, so a mode
change always has at least one idle clock before the next start, so SCLK can settle to the new idle level (R4) while cs_n is
still high. Without it SCLK would move in the same clock that cs_n falls,
which a slave could read as a clock edge.
"""

import os
import random
from collections import Counter

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

from models import coverage_model
from models.protocol_monitor import ProtocolMonitor
from models.scoreboard import Scoreboard
from models.spi_slave import SpiSlave
from models.stimulus import random_gap, random_word

N = int(os.environ.get("DATA_WIDTH", "8"))
CLK_DIV = int(os.environ.get("CLK_DIV", "4"))
NUM_TRANSFERS = int(os.environ.get("NUM_TRANSFERS", "200"))
CLK_PERIOD_NS = 10
EXPECTED_CYCLES = (2 * N + 1) * CLK_DIV
POKE_PROB = 0.2
ABORT_PROB = 0.05


async def host_monitor(dut, scoreboard):
    """Watch the host side only: report rx_data on every done pulse."""
    while True:
        await RisingEdge(dut.clk)
        await ReadOnly()
        if dut.done.value == 1:
            scoreboard.observe_host(int(dut.rx_data.value))


def plan_transfers(rng):
    """Draw the whole random plan up front, so it depends only on the seed."""
    plan = []
    prev_mode = None
    for _ in range(NUM_TRANSFERS):
        mode = rng.randrange(4)
        tx_kind, tx = random_word(rng, N)
        miso_kind, miso = random_word(rng, N)
        gap = random_gap(rng)
        if prev_mode is not None and gap == 0:
            mode = prev_mode  # constraint: back-to-back keeps the mode (docstring)
        # Cycles are counted from the accepted edge E0: an event at cycle c is
        # seen by the DUT at edge E0+c. EXPECTED_CYCLES is the done edge, where
        # busy is still 1 before the edge, so a poke there must be ignored too.
        abort_at = rng.randint(1, EXPECTED_CYCLES) if rng.random() < ABORT_PROB else None
        poke_at = None
        if abort_at is None and rng.random() < POKE_PROB:
            poke_at = rng.randint(1, EXPECTED_CYCLES)
        junk = rng.getrandbits(N)
        plan.append(dict(mode=mode, tx=tx, miso=miso, gap=gap, tx_kind=tx_kind,
                         miso_kind=miso_kind, abort_at=abort_at, poke_at=poke_at,
                         junk=junk, reset_len=rng.randint(1, 3)))
        prev_mode = mode
    return plan


@cocotb.test()
async def random_transfers(dut):
    """NUM_TRANSFERS random transfers, all checked by the scoreboard."""
    seed = cocotb.RANDOM_SEED
    rng = random.Random(seed)
    plan = plan_transfers(rng)
    dut._log.info(f"seed={seed} DATA_WIDTH={N} CLK_DIV={CLK_DIV} transfers={NUM_TRANSFERS}")

    sb = Scoreboard(N)
    first = plan[0]
    slave = SpiSlave(dut, N, cpol=first["mode"] >> 1, cpha=first["mode"] & 1,
                     responses=[t["miso"] for t in plan], on_transfer=sb.observe_bus)

    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_NS, units="ns").start())
    dut.start.value = 0
    dut.tx_data.value = 0
    dut.cpol.value = first["mode"] >> 1
    dut.cpha.value = first["mode"] & 1
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    slave.start()
    cocotb.start_soon(host_monitor(dut, sb))
    monitor = ProtocolMonitor(dut, N, CLK_DIV)
    monitor.start()
    await RisingEdge(dut.clk)
    await ReadOnly()

    for i, t in enumerate(plan):
        cpol, cpha = t["mode"] >> 1, t["mode"] & 1
        # Idle gap. The mode is applied on the first idle falling edge, or on
        # the start edge itself when the gap is 0 (mode unchanged, by plan).
        for g in range(t["gap"]):
            await FallingEdge(dut.clk)
            dut.start.value = 0  # a poke on the done edge must not linger
            if g == 0:
                dut.cpol.value = cpol
                dut.cpha.value = cpha
                slave.set_mode(cpol, cpha)
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        dut.cpol.value = cpol
        dut.cpha.value = cpha
        slave.set_mode(cpol, cpha)
        dut.tx_data.value = t["tx"]
        dut.start.value = 1
        sb.add_expected(t["tx"], t["miso"], t["mode"], aborted=t["abort_at"] is not None)

        # Run the transfer clock by clock (bounded, so a hang is a clear failure).
        # Cycle c's inputs are driven on the falling edge before edge E0+c.
        await RisingEdge(dut.clk)  # E0: start accepted here
        finished = False
        for c in range(1, EXPECTED_CYCLES + 3):
            await FallingEdge(dut.clk)
            dut.start.value = 1 if c == t["poke_at"] else 0
            if c == t["poke_at"]:
                dut.tx_data.value = t["junk"]
            if c == t["abort_at"]:
                dut.rst_n.value = 0
                for _ in range(t["reset_len"]):
                    await RisingEdge(dut.clk)
                await FallingEdge(dut.clk)
                dut.rst_n.value = 1
                await RisingEdge(dut.clk)
                await ReadOnly()
                finished = True
                break
            await RisingEdge(dut.clk)
            await ReadOnly()
            if dut.done.value == 1:
                finished = True
                break
        if not finished:
            monitor.record(f"random_seed{seed}")
        assert finished, f"seed={seed}: transfer {i} never finished (no done)"

        # Functional coverage, one sample per transfer (M5).
        if t["poke_at"] is not None:
            coverage_model.sample_event("start_while_busy")
        if t["abort_at"] is not None:
            coverage_model.sample_event("reset_mid_transfer")
        else:
            b2b = t["gap"] == 0 and i > 0 and plan[i - 1]["abort_at"] is None
            coverage_model.sample_transfer(dict(
                mode=t["mode"], clk_div=CLK_DIV, width=N, tx=t["tx"], miso=t["miso"],
                gap_bin="back_to_back" if b2b else "gapped"))

    await ClockCycles(dut.clk, 2)
    ok = sb.finish()

    # Summary: what this seed actually exercised.
    modes = Counter(t["mode"] for t in plan)
    kinds = Counter(t["tx_kind"] for t in plan) + Counter(t["miso_kind"] for t in plan)
    b2b = sum(1 for t in plan[1:] if t["gap"] == 0)
    pokes = sum(1 for t in plan if t["poke_at"] is not None)
    aborts = sum(1 for t in plan if t["abort_at"] is not None)
    dut._log.info(f"modes {dict(sorted(modes.items()))}, data kinds {dict(kinds)}, "
                  f"back-to-back {b2b}, start-while-busy pokes {pokes}, resets {aborts}")
    dut._log.info(sb.summary())
    dut._log.info(monitor.summary())

    cov_path = os.environ.get("COVERAGE_FILE")
    if cov_path:
        coverage_model.export(cov_path)

    log_path = os.environ.get("RANDOM_LOG")
    if log_path:  # transaction log, used to prove a seed replays exactly
        with open(log_path, "w") as f:
            f.write(f"seed={seed} N={N} CLK_DIV={CLK_DIV}\n")
            host = iter(sb.host)
            for i, t in enumerate(plan):
                rx = "aborted" if t["abort_at"] is not None else f"{next(host, -1):#x}"
                f.write(f"{i} mode={t['mode']} gap={t['gap']} tx={t['tx']:#x} "
                        f"miso={t['miso']:#x} poke={t['poke_at']} abort={t['abort_at']} "
                        f"rx={rx}\n")

    monitor.record(f"random_seed{seed}")
    for m in sb.mismatches[:10] + monitor.violations[:10]:
        dut._log.error(m)
    monitor.assert_clean()
    assert ok, f"seed={seed}: {len(sb.mismatches)} scoreboard mismatches (first: {sb.mismatches[0]})"
