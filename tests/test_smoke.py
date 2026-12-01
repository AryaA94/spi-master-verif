"""M0 smoke test: proves cocotb can drive and check a design under Verilator.

Spec of rtl/smoke.sv (what the tests check, written from the spec, not the RTL):
  * While rst_n is low at a rising clk edge, q becomes 0.
  * Otherwise, at each rising clk edge, q takes the value of d.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, ReadOnly

CLK_PERIOD_NS = 10


async def start_clock(dut):
    """Start a free-running 100 MHz clock on dut.clk (runs in the background)."""
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_NS, units="ns").start())


async def reset(dut, cycles=2):
    """Hold rst_n low for `cycles` rising edges, then release it.

    Inputs are changed on the falling edge so they are stable well before
    the rising edge where the design samples them (no race with the DUT).
    """
    dut.d.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, cycles)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1


@cocotb.test()
async def test_reset_clears_output(dut):
    """After reset, q must be 0 even if d was non-zero going in."""
    await start_clock(dut)
    dut.d.value = 0xA5
    dut.rst_n.value = 0
    await RisingEdge(dut.clk)
    await ReadOnly()  # let the edge's updates settle before reading
    assert dut.q.value == 0, f"q={dut.q.value} after reset, expected 0"


@cocotb.test()
async def test_output_follows_input(dut):
    """q must equal the d value present at the previous rising edge."""
    await start_clock(dut)
    await reset(dut)

    for value in (0x00, 0xFF, 0x5A, 0xA5):
        await FallingEdge(dut.clk)  # change inputs away from the sampling edge
        dut.d.value = value
        await RisingEdge(dut.clk)  # DUT captures d here
        await ReadOnly()  # wait for q to settle before reading it
        assert dut.q.value == value, (
            f"q={int(dut.q.value):#04x}, expected {value:#04x} one cycle after d was driven"
        )
