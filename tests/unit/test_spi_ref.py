"""Unit tests for tests/models/spi_ref.py (bit-order helpers)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.spi_ref import bits_msb_to_int, int_to_bits_msb  # noqa: E402


def test_msb_first_order():
    assert int_to_bits_msb(0xA5, 8) == [1, 0, 1, 0, 0, 1, 0, 1]


def test_round_trip_all_8bit_values():
    for v in range(256):
        assert bits_msb_to_int(int_to_bits_msb(v, 8)) == v


def test_16bit_value():
    assert int_to_bits_msb(0x8001, 16) == [1] + [0] * 14 + [1]


def test_value_too_big_rejected():
    with pytest.raises(ValueError):
        int_to_bits_msb(256, 8)


def test_bad_bit_rejected():
    with pytest.raises(ValueError):
        bits_msb_to_int([1, 2])
