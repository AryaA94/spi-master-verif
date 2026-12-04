"""Unit tests for tests/models/scoreboard.py (no simulator)."""

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.scoreboard import Scoreboard  # noqa: E402


@dataclass
class FakeTransfer:
    mosi_word: int
    sample_edges: int
    mode: int


def test_all_match():
    sb = Scoreboard(8)
    sb.add_expected(0xB4, 0x4D, 1)
    sb.observe_bus(FakeTransfer(0xB4, 8, 1))
    sb.observe_host(0x4D)
    assert sb.finish()
    assert sb.checks_passed == 4


def test_wrong_mosi_is_reported():
    sb = Scoreboard(8)
    sb.add_expected(0xB4, 0x4D, 0)
    sb.observe_bus(FakeTransfer(0x2D, 8, 0))
    sb.observe_host(0x4D)
    assert not sb.finish()
    assert "MOSI" in sb.mismatches[0] and "0x2d" in sb.mismatches[0]


def test_wrong_rx_and_edge_count_both_reported():
    sb = Scoreboard(8)
    sb.add_expected(0x13, 0x29, 2)
    sb.observe_bus(FakeTransfer(0x13, 7, 2))
    sb.observe_host(0x28)
    assert not sb.finish()
    assert len(sb.mismatches) == 2


def test_missing_done_is_reported():
    sb = Scoreboard(8)
    sb.add_expected(0x13, 0x29, 0)
    sb.observe_bus(FakeTransfer(0x13, 8, 0))
    assert not sb.finish()
    assert any("done" in m for m in sb.mismatches)


def test_extra_transfer_is_reported():
    sb = Scoreboard(8)
    sb.observe_bus(FakeTransfer(0x13, 8, 0))
    assert not sb.finish()


def test_order_matters():
    sb = Scoreboard(8)
    sb.add_expected(0x01, 0x10, 0)
    sb.add_expected(0x02, 0x20, 0)
    sb.observe_host(0x20)
    sb.observe_host(0x10)
    assert len(sb.mismatches) == 2


def test_aborted_transfer_needs_no_done():
    sb = Scoreboard(8)
    sb.add_expected(0x01, 0x10, 0, aborted=True)
    sb.add_expected(0x02, 0x20, 0)
    sb.observe_bus(FakeTransfer(0x00, 3, 0))  # partial, not checked
    sb.observe_bus(FakeTransfer(0x02, 8, 0))
    sb.observe_host(0x20)  # matches transfer 1, skipping the aborted one
    assert sb.finish(), sb.mismatches


def test_done_after_aborted_transfer_is_flagged():
    sb = Scoreboard(8)
    sb.add_expected(0x01, 0x10, 0, aborted=True)
    sb.observe_bus(FakeTransfer(0x01, 8, 0))
    sb.observe_host(0x10)  # reset should have suppressed this done
    assert not sb.finish()
