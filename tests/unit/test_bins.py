"""Unit tests for coverage bin classifiers."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.bins import clk_div_bin, data_bin  # noqa: E402


def test_clk_div_bins():
    assert [clk_div_bin(d) for d in range(1, 9)] == ["1", "2", "3-4", "3-4",
                                                     "5-8", "5-8", "5-8", "5-8"]
    with pytest.raises(ValueError):
        clk_div_bin(9)


def test_data_bins_8bit():
    assert data_bin(0x00, 8) == "zero"
    assert data_bin(0xFF, 8) == "ones"
    assert data_bin(0xAA, 8) == "alternating"
    assert data_bin(0x55, 8) == "alternating"
    assert data_bin(0xB4, 8) == "other"


def test_data_bins_16bit():
    assert data_bin(0xFFFF, 16) == "ones"
    assert data_bin(0xAAAA, 16) == "alternating"
    assert data_bin(0x5555, 16) == "alternating"
    assert data_bin(0x00FF, 16) == "other"
