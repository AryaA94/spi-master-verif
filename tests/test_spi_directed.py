"""Directed tests for the SPI master, all four modes (M2).

Every check comes from docs/spec.md and cites the rule it tests (R1..R11).
The other end of the bus is the reference slave in tests/models/spi_slave.py.
DATA_WIDTH and CLK_DIV come from the Makefile as environment variables, so
the same tests run for every parameter set the RTL is built with.
Each test is generated once per SPI mode (0-3) with cocotb's TestFactory,
so result names end in _001.._004 = mode 0..3.
Every test also runs the protocol monitor (tests/models/protocol_monitor.py),
which checks the pin rules on every clock and fails the test on any violation.
"""

import functools
import os

import cocotb
from cocotb.clock import Clock
from cocotb.regression import TestFactory
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

from models.protocol_monitor import ProtocolMonitor
from models.spi_slave import SpiSlave

N = int(os.environ.get("DATA_WIDTH", "8"))
CLK_DIV = int(os.environ.get("CLK_DIV", "4"))
CLK_PERIOD_NS = 10
EXPECTED_CYCLES = (2 * N + 1) * CLK_DIV  # spec R8: accepted edge -> done
MODES = [0, 1, 2, 3]  # mode = 2*CPOL + CPHA


def mode_bits(mode):
    """Return (cpol, cpha) for SPI mode 0..3."""
    return mode >> 1, mode & 1


def fit(byte):
    """Make an 8-bit test word fill DATA_WIDTH (repeat the byte for 16 bits)."""
    word = 0
    for _ in range(max(1, N // 8)):
        word = (word << 8) | (byte & 0xFF)
    return word & ((1 << N) - 1)


def bit_reverse(word, width):
    return int(format(word, f"0{width}b")[::-1], 2)


# (tx_data, word the slave sends back). None of these is a bit-palindrome,
# so a bit-order bug always changes the value. (M1 lesson: 0xA5 etc. are
# palindromes and let an LSB-first bug pass.)
PAIRS = [(0xB4, 0x4D), (0x13, 0x29), (0xE6, 0xF2)]
for _a, _b in PAIRS:
    for _w in (fit(_a), fit(_b)):
        assert bit_reverse(_w, N) != _w, f"test word {_w:#x} is a bit-palindrome"

# Data patterns from the M2 plan, each sent while the slave returns another.
PATTERNS = [(0x00, 0xFF), (0xFF, 0x00), (0xAA, 0x55), (0x55, 0xAA)]


# ---- helpers ----------------------------------------------------------------


async def setup(dut, mode, responses):
    """Clock, idle inputs, given mode, reset, and a running slave model."""
    cpol, cpha = mode_bits(mode)
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_NS, units="ns").start())
    dut.start.value = 0
    dut.tx_data.value = 0
    dut.cpol.value = cpol
    dut.cpha.value = cpha
    slave = SpiSlave(dut, N, cpol=cpol, cpha=cpha, responses=responses)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    slave.start()
    monitor = ProtocolMonitor(dut, N, CLK_DIV)
    monitor.start()
    _monitors.append(monitor)
    return slave


_monitors = []  # monitor started by setup() for the running test


def with_monitor(test):
    """Wrap a test: after it ends, the protocol monitor must have no violations."""
    @functools.wraps(test)
    async def wrapper(dut, mode):
        _monitors.clear()
        try:
            await test(dut, mode)
            await ClockCycles(dut.clk, 2)
        finally:  # record even if the test's own checks failed first
            for monitor in _monitors:
                dut._log.info(monitor.summary())
                monitor.record(f"{test.__name__}_mode{mode}")
        for monitor in _monitors:
            monitor.assert_clean()
    return wrapper


async def start_transfer(dut, tx_word):
    """Drive start for one clock; check it is accepted at the next edge (R1, R3).

    Returns with start still high: the caller decides when to drop it.
    """
    await FallingEdge(dut.clk)
    dut.tx_data.value = tx_word
    dut.start.value = 1
    await RisingEdge(dut.clk)  # accepted edge E0 (busy was 0)
    await ReadOnly()
    assert dut.busy.value == 1, "R1: start was not accepted while idle"
    assert dut.cs_n.value == 0, "R3: cs_n must go low at the accepted edge"
    assert dut.done.value == 0, "R8: done must last only one clock"


async def wait_done(dut, on_falling=None):
    """Clock until done; return (rx_data, cycles from E0 to done).

    Checks R3 (no early end) and R8 (cs_n/busy/done change together, on time).
    `on_falling(cycle)` is called at each falling edge while busy, so a test
    can poke inputs mid-transfer. By default it drops start after E0.
    """
    cycles = 0
    while True:
        await FallingEdge(dut.clk)
        if on_falling is None:
            dut.start.value = 0
        else:
            on_falling(cycles)
        await RisingEdge(dut.clk)
        await ReadOnly()
        cycles += 1
        if dut.done.value == 1:
            break
        assert dut.busy.value == 1 and dut.cs_n.value == 0, (
            f"R3: transfer ended at cycle {cycles} without done"
        )
        assert cycles < EXPECTED_CYCLES, f"R8: no done after {cycles} cycles"
    assert dut.cs_n.value == 1, "R8: cs_n must rise with done"
    assert dut.busy.value == 0, "R8: busy must fall with done"
    assert cycles == EXPECTED_CYCLES, (
        f"R5/R8: done after {cycles} cycles, expected (2N+1)*CLK_DIV = {EXPECTED_CYCLES}"
    )
    return int(dut.rx_data.value), cycles


async def check_transfer(dut, slave, tx_word, miso_word, mode, on_falling=None):
    """Full transfer: data both ways, sampling-edge count, timing, done width."""
    await start_transfer(dut, tx_word)
    rx, _ = await wait_done(dut, on_falling)
    await FallingEdge(dut.clk)
    dut.start.value = 0
    await RisingEdge(dut.clk)
    await ReadOnly()
    assert dut.done.value == 0, "R8: done must be high for exactly one clock"
    check_slave_saw(slave, tx_word, miso_word, rx, mode)


def check_slave_saw(slave, tx_word, miso_word, rx, mode, index=-1):
    t = slave.transfers[index]
    assert t.mosi_word == tx_word, (
        f"mode {mode}, R6/R7: slave got {t.mosi_word:#x} on MOSI, master sent {tx_word:#x}"
    )
    assert rx == miso_word, f"mode {mode}, R6/R7/R8: rx_data={rx:#x}, slave sent {miso_word:#x}"
    assert t.sample_edges == N, (
        f"mode {mode}, R6: {t.sample_edges} sampling edges, expected {N}"
    )


# ---- tests (each run in all 4 modes) ----------------------------------------


async def single_transfer(dut, mode):
    """One transfer each way (R6, R7, R8)."""
    tx, rx = fit(PAIRS[0][0]), fit(PAIRS[0][1])
    slave = await setup(dut, mode, [rx])
    await check_transfer(dut, slave, tx, rx, mode)
    assert len(slave.transfers) == 1


async def several_transfers(dut, mode):
    """Three transfers with different, non-palindromic data (R7)."""
    pairs = [(fit(a), fit(b)) for a, b in PAIRS]
    slave = await setup(dut, mode, [b for _, b in pairs])
    for tx, rx in pairs:
        await check_transfer(dut, slave, tx, rx, mode)
    assert len(slave.transfers) == len(pairs)


async def data_patterns(dut, mode):
    """All-zeros, all-ones and alternating bits, both directions."""
    pairs = [(fit(a), fit(b)) for a, b in PATTERNS]
    slave = await setup(dut, mode, [b for _, b in pairs])
    for tx, rx in pairs:
        await check_transfer(dut, slave, tx, rx, mode)


async def back_to_back(dut, mode):
    """Next start on the clock right after done; cs_n high exactly 1 clock (R9)."""
    pairs = [(fit(a), fit(b)) for a, b in PAIRS]
    slave = await setup(dut, mode, [b for _, b in pairs])
    got = []
    for i, (tx, _) in enumerate(pairs):
        # wait_done returned at the done edge, so this start is driven on the
        # very next falling edge and accepted one clock after done:
        # cs_n was high for exactly one clock (checked inside both helpers).
        await start_transfer(dut, tx)
        assert len(slave.transfers) == i, "slave should have seen every earlier transfer"
        rx, _ = await wait_done(dut)
        got.append(rx)
    await FallingEdge(dut.clk)
    dut.start.value = 0
    await RisingEdge(dut.clk)
    await ReadOnly()
    assert dut.done.value == 0 and dut.busy.value == 0
    assert len(slave.transfers) == len(pairs)
    for i, ((tx, rx_expected), rx) in enumerate(zip(pairs, got)):
        check_slave_saw(slave, tx, rx_expected, rx, mode, index=i)


async def start_while_busy(dut, mode):
    """start held high with other tx_data for the whole transfer is ignored (R1, R2).

    This includes the last busy cycle, where done rises on the same edge.
    """
    tx, rx = fit(PAIRS[1][0]), fit(PAIRS[1][1])
    intruder = fit(PAIRS[2][0])
    slave = await setup(dut, mode, [rx])

    def hammer(_cycle):
        dut.start.value = 1
        dut.tx_data.value = intruder

    await check_transfer(dut, slave, tx, rx, mode, on_falling=hammer)
    assert len(slave.transfers) == 1, "R2: start while busy must not queue a transfer"


async def reset_mid_transfer(dut, mode):
    """Reset during a transfer: idle at once, no done, next transfer works (R11)."""
    cpol, _ = mode_bits(mode)
    tx, rx = fit(PAIRS[0][0]), fit(PAIRS[0][1])
    # Reset at the first busy clock, the middle, the last busy clock, and the
    # very edge where done would rise (reset must win: no done).
    reset_points = [1, EXPECTED_CYCLES // 2, EXPECTED_CYCLES - 1, EXPECTED_CYCLES]
    slave = await setup(dut, mode, [0] * len(reset_points) + [rx])

    for k, point in enumerate(reset_points):
        await start_transfer(dut, tx)
        await FallingEdge(dut.clk)
        dut.start.value = 0
        for _ in range(point - 1):
            await RisingEdge(dut.clk)
            await FallingEdge(dut.clk)
        dut.rst_n.value = 0
        for _ in range(2):
            await RisingEdge(dut.clk)
            await ReadOnly()
            assert dut.cs_n.value == 1, f"R11: cs_n high in reset (point {point})"
            assert dut.busy.value == 0, "R11: busy low in reset"
            assert dut.done.value == 0, "R11: no done pulse for an aborted transfer"
            assert dut.mosi.value == 0, "R11: mosi low in reset"
            assert int(dut.rx_data.value) == 0, "R11: rx_data cleared by reset"
            assert dut.sclk.value == cpol, "R11/R4: sclk at idle level in reset"
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        for _ in range(3):  # no late done after reset
            await RisingEdge(dut.clk)
            await ReadOnly()
            assert dut.done.value == 0, "R11: no done after an aborted transfer"
        assert len(slave.transfers) == k + 1, "slave saw cs_n rise for the aborted transfer"

    await check_transfer(dut, slave, tx, rx, mode)


async def mode_change(dut, mode):
    """Idle sclk follows cpol (R4); mode changes mid-transfer are ignored (R1)."""
    cpol, cpha = mode_bits(mode)
    tx, rx = fit(PAIRS[2][0]), fit(PAIRS[2][1])
    slave = await setup(dut, mode, [rx])

    # R4 while idle: sclk takes the new cpol one clock later.
    for level in (1 - cpol, cpol):
        await FallingEdge(dut.clk)
        dut.cpol.value = level
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert dut.sclk.value == level, f"R4: idle sclk={dut.sclk.value}, cpol={level}"

    # R1: flip cpol/cpha right after start; the transfer must stay in `mode`.
    def flip(cycle):
        if cycle == 0:
            dut.start.value = 0
            dut.cpol.value = 1 - cpol
            dut.cpha.value = 1 - cpha

    await check_transfer(dut, slave, tx, rx, mode, on_falling=flip)
    # Now idle with the flipped cpol (R4).
    assert dut.sclk.value == 1 - cpol, "R4: idle sclk follows the new cpol"


async def idle_after_reset(dut, mode):
    """After reset, before any start: cs_n=1, sclk=cpol, mosi=0 (R3, R4, R10, R11)."""
    cpol, _ = mode_bits(mode)
    await setup(dut, mode, [])
    for _ in range(5):
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert dut.cs_n.value == 1, "R3/R11: cs_n high when idle"
        assert dut.sclk.value == cpol, f"R4: sclk idles at cpol={cpol}"
        assert dut.mosi.value == 0, "R10: mosi 0 when idle"
        assert dut.busy.value == 0 and dut.done.value == 0, "R11: idle after reset"


for _test in (
    single_transfer,
    several_transfers,
    data_patterns,
    back_to_back,
    start_while_busy,
    reset_mid_transfer,
    mode_change,
    idle_after_reset,
):
    _tf = TestFactory(with_monitor(_test))
    _tf.add_option("mode", MODES)
    _tf.generate_tests()
