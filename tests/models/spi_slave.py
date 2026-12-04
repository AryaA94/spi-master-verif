"""Reference SPI slave model (cocotb), written from docs/spec.md.

It watches cs_n / sclk / mosi and drives miso the way a spec-following
slave would, for any of the 4 modes:
  * leading edge  = SCLK leaves its idle level (cpol); trailing = returns to it
  * CPHA=0: first bit is driven when cs_n falls, sample on leading edges,
            drive the next bit on trailing edges
  * CPHA=1: drive bits on leading edges, sample on trailing edges
Each finished transfer (cs_n rises) is appended to `self.transfers`, and
passed to `on_transfer(transfer)` if a callback was given (e.g. a scoreboard).
The mode can be changed between transfers with set_mode(); it is captured
when cs_n falls, like the master captures it at start (spec R1).
"""

from dataclasses import dataclass

import cocotb
from cocotb.triggers import Edge, FallingEdge, First, RisingEdge

from .spi_ref import bits_msb_to_int, int_to_bits_msb


@dataclass
class SpiTransfer:
    """What the slave saw during one cs_n-low window."""

    mosi_bits: list  # bits sampled from MOSI, in order
    miso_word: int   # the word the slave sent back
    sample_edges: int  # number of sampling edges seen (spec R6: must equal N)
    mode: int = 0    # 2*cpol + cpha the slave used for this transfer

    @property
    def mosi_word(self):
        return bits_msb_to_int(self.mosi_bits) if self.mosi_bits else None


class SpiSlave:
    """Spec-level SPI slave.

    Args:
        dut: cocotb handle with cs_n, sclk, mosi, miso.
        width: DATA_WIDTH (N).
        cpol, cpha: the mode this slave expects.
        responses: list of words to send back, one per transfer (used in order;
            when it runs out, the slave sends 0).
    """

    def __init__(self, dut, width, cpol=0, cpha=0, responses=None, on_transfer=None):
        self.dut = dut
        self.width = width
        self.cpol = cpol
        self.cpha = cpha
        self.responses = list(responses or [])
        self.transfers = []
        self.on_transfer = on_transfer
        dut.miso.value = 0
        self._task = None

    def set_mode(self, cpol, cpha):
        """Change mode for the next transfer (call while cs_n is high)."""
        self.cpol = cpol
        self.cpha = cpha

    def start(self):
        """Launch the background coroutine; call once per test."""
        self._task = cocotb.start_soon(self._run())

    def _next_response(self):
        return self.responses.pop(0) if self.responses else 0

    async def _run(self):
        dut = self.dut
        while True:
            if int(dut.cs_n.value) == 1:
                await FallingEdge(dut.cs_n)
            cpol, cpha = self.cpol, self.cpha  # fixed for this transfer
            word = self._next_response()
            out_bits = int_to_bits_msb(word, self.width)
            out_idx = 0
            if cpha == 0:
                dut.miso.value = out_bits[0]  # CPHA=0: MSB valid from cs_n fall
                out_idx = 1
            mosi_bits = []
            samples = 0

            while True:
                await First(Edge(dut.sclk), RisingEdge(dut.cs_n))
                if int(dut.cs_n.value) == 1:
                    break  # transfer over (or aborted by reset)
                leading = int(dut.sclk.value) != cpol
                sample_edge = leading if cpha == 0 else not leading
                if sample_edge:
                    mosi_bits.append(int(dut.mosi.value))
                    samples += 1
                elif out_idx < self.width:
                    dut.miso.value = out_bits[out_idx]
                    out_idx += 1

            transfer = SpiTransfer(mosi_bits, word, samples, 2 * cpol + cpha)
            self.transfers.append(transfer)
            if self.on_transfer is not None:
                self.on_transfer(transfer)
            dut.miso.value = 0
