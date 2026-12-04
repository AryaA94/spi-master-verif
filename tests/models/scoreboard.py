"""Scoreboard: compares what each transfer should do with what it did.

For every accepted start, the test calls add_expected(tx, miso, mode).
Two independent observers then report what actually happened:
  * observe_bus(transfer)  - from the slave model: bits seen on MOSI
  * observe_host(rx)       - from a monitor on the host side: rx_data at done
Observations are matched to expectations in order (transfer 0, 1, 2, ...).
A transfer marked `aborted` (reset during it, spec R11) must show up on the
bus (cs_n rises) but must NOT produce a done, and its data is not checked.
The scoreboard never raises during the run; it collects mismatches and
the test asserts on them at the end, so one run reports every failure.
"""

from dataclasses import dataclass


@dataclass
class Expected:
    tx: int    # word the master should put on MOSI
    miso: int  # word the slave sends, so rx_data should equal it
    mode: int  # 2*cpol + cpha used for this transfer
    aborted: bool = False  # reset during this transfer: no done expected (R11)


class Scoreboard:
    def __init__(self, width):
        self.width = width
        self.expected = []
        self.bus = []
        self.host = []
        self.mismatches = []
        self.checks_passed = 0
        self._host_next = 0  # index of the next expected that should end in done

    def add_expected(self, tx, miso, mode, aborted=False):
        self.expected.append(Expected(tx, miso, mode, aborted))

    def observe_bus(self, transfer):
        """transfer: object with mosi_word, sample_edges, mode (SpiTransfer)."""
        i = len(self.bus)
        self.bus.append(transfer)
        if i >= len(self.expected):
            self._fail(i, "bus", "transfer seen on the bus with no start expected")
            return
        exp = self.expected[i]
        if exp.aborted:
            return  # partial transfer: only its existence (cs_n rose) matters
        self._check(i, "MOSI word (R6/R7)", transfer.mosi_word, exp.tx)
        self._check(i, "sampling edges (R6)", transfer.sample_edges, self.width)
        self._check(i, "slave mode", transfer.mode, exp.mode)

    def observe_host(self, rx):
        self.host.append(rx)
        i = self._host_next
        while i < len(self.expected) and self.expected[i].aborted:
            i += 1  # aborted transfers never produce done
        if i >= len(self.expected):
            self._fail(i, "host", "done seen with no completed transfer expected")
            return
        self._host_next = i + 1
        self._check(i, "rx_data (R8)", rx, self.expected[i].miso)

    def _check(self, i, what, got, want):
        if got == want:
            self.checks_passed += 1
        else:
            got_s = f"{got:#x}" if isinstance(got, int) else repr(got)
            self._fail(i, what, f"got {got_s}, expected {want:#x}")

    def _fail(self, i, what, msg):
        mode = self.expected[i].mode if i < len(self.expected) else "?"
        self.mismatches.append(f"transfer {i} (mode {mode}) {what}: {msg}")

    def finish(self):
        """Call at the end: flags transfers that never completed on either side."""
        n = len(self.expected)
        n_done = sum(1 for e in self.expected if not e.aborted)
        if len(self.bus) != n:
            self.mismatches.append(f"bus saw {len(self.bus)} transfers, expected {n}")
        if len(self.host) != n_done:
            self.mismatches.append(f"host saw {len(self.host)} done pulses, expected {n_done}")
        return not self.mismatches

    def summary(self):
        aborted = sum(1 for e in self.expected if e.aborted)
        return (
            f"scoreboard: {len(self.expected)} transfers ({aborted} aborted by reset), "
            f"{self.checks_passed} checks passed, "
            f"{len(self.mismatches)} mismatches"
        )
