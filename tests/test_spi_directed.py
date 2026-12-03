"""M1 directed tests: SPI master in mode 0 (CPOL=0, CPHA=0).

Checks are taken from docs/spec.md, cited by rule number. The slave on the
other end is the reference model in tests/models/spi_slave.py.
DATA_WIDTH and CLK_DIV come from the Makefile (env vars), so the same test
runs for any parameter set the RTL was built with.
"""

import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

from models.spi_slave import SpiSlave

N = int(os.environ.get("DATA_WIDTH", "8"))
CLK_DIV = int(os.environ.get("CLK_DIV", "4"))
CLK_PERIOD_NS = 10
EXPECTED_CYCLES = (2 * N + 1) * CLK_DIV  # spec R8: accepted edge -> done


async def setup(dut, responses):
    """Clock, idle inputs, mode 0, reset, and a started slave model."""
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_NS, units="ns").start())
    dut.start.value = 0
    dut.tx_data.value = 0
    dut.cpol.value = 0
    dut.cpha.value = 0
    slave = SpiSlave(dut, N, cpol=0, cpha=0, responses=responses)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    slave.start()
    return slave


async def do_transfer(dut, tx_word):
    """Pulse start with tx_word; return (rx_data, cycles from accept to done).

    Inputs change on falling edges, outputs are read after ReadOnly() on
    rising edges (same pattern as the smoke test).
    """
    await FallingEdge(dut.clk)
    dut.tx_data.value = tx_word
    dut.start.value = 1
    await RisingEdge(dut.clk)  # accepted edge E0 (busy was 0)
    await ReadOnly()
    assert dut.busy.value == 1, "R1: start was not accepted"
    assert dut.cs_n.value == 0, "R3: cs_n must go low at the accepted edge"
    await FallingEdge(dut.clk)
    dut.start.value = 0

    cycles = 0
    while True:
        await RisingEdge(dut.clk)
        await ReadOnly()
        cycles += 1
        if dut.done.value == 1:
            break
        assert dut.busy.value == 1 and dut.cs_n.value == 0, (
            f"R3: transfer ended early at cycle {cycles} without done"
        )
        assert cycles <= EXPECTED_CYCLES, f"R8: no done after {cycles} cycles"

    rx = int(dut.rx_data.value)
    assert dut.cs_n.value == 1, "R8: cs_n must rise with done"
    assert dut.busy.value == 0, "R8: busy must fall with done"
    await RisingEdge(dut.clk)
    await ReadOnly()
    assert dut.done.value == 0, "R8: done must be high for exactly one clock"
    return rx, cycles


async def check_one(dut, slave, tx_word, miso_word):
    """One transfer: check data both ways, sample count and timing."""
    rx, cycles = await do_transfer(dut, tx_word)
    await ClockCycles(dut.clk, 1)  # let the slave model record the transfer
    t = slave.transfers[-1]

    assert t.mosi_word == tx_word, (
        f"R6/R7: slave received {t.mosi_word:#x} on MOSI, master sent {tx_word:#x}"
    )
    assert rx == miso_word, f"R8: rx_data={rx:#x}, slave sent {miso_word:#x}"
    assert t.sample_edges == N, f"R6: {t.sample_edges} sampling edges, expected {N}"
    assert cycles == EXPECTED_CYCLES, (
        f"R5/R8: done after {cycles} cycles, expected (2N+1)*CLK_DIV = {EXPECTED_CYCLES}"
    )


# (tx_data, word the slave sends back). Every word is NOT a bit-palindrome,
# so a bit-order bug changes its value. (First version used 0xA5/0x3C/...,
# which read the same reversed, and an LSB-first bug passed. See guard below.)
PAIRS = [(0xB4, 0x4D), (0x13, 0x29), (0xE6, 0xF2)]


def bit_reverse(word, width):
    return int(format(word, f"0{width}b")[::-1], 2)


def fit(word):
    """Keep test words legal for any DATA_WIDTH (repeat the byte for 16 bits)."""
    while word.bit_length() < N - 7:
        word = (word << 8) | (word & 0xFF)
    return word & ((1 << N) - 1)


# Guard: fail loudly if someone adds a word that a bit-order bug can't change.
for _a, _b in PAIRS:
    for _w in (fit(_a), fit(_b)):
        assert bit_reverse(_w, N) != _w, f"test word {_w:#x} is a bit-palindrome"


@cocotb.test()
async def test_single_transfer(dut):
    """One mode-0 transfer: MOSI carries tx_data, rx_data gets the slave's word."""
    tx, rx = fit(PAIRS[0][0]), fit(PAIRS[0][1])
    slave = await setup(dut, [rx])
    await check_one(dut, slave, tx, rx)


@cocotb.test()
async def test_three_transfers(dut):
    """Three transfers in a row, each with different data both ways."""
    pairs = [(fit(a), fit(b)) for a, b in PAIRS]
    slave = await setup(dut, [b for _, b in pairs])
    for tx, rx in pairs:
        await check_one(dut, slave, tx, rx)
    assert len(slave.transfers) == len(pairs), "one slave transfer per start"


@cocotb.test()
async def test_idle_levels_after_reset(dut):
    """After reset, before any start: cs_n=1, sclk=0 (CPOL=0), mosi=0, busy=0."""
    await setup(dut, [])
    for _ in range(5):
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert dut.cs_n.value == 1, "R3/R11: cs_n high when idle"
        assert dut.sclk.value == 0, "R4: sclk idles at cpol=0"
        assert dut.mosi.value == 0, "R10: mosi 0 when idle"
        assert dut.busy.value == 0 and dut.done.value == 0, "R11: idle after reset"
