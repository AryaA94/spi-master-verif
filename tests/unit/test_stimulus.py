"""Unit tests for tests/models/stimulus.py."""

import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.stimulus import DATA_KINDS, alternating, random_gap, random_word  # noqa: E402


def test_alternating_patterns():
    assert alternating(8, 1) == 0xAA
    assert alternating(8, 0) == 0x55
    assert alternating(16, 1) == 0xAAAA


def test_each_kind_gives_the_right_value():
    rng = random.Random(0)
    seen = {}
    for _ in range(2000):
        kind, value = random_word(rng, 8)
        assert 0 <= value < 256
        if kind == "zero":
            assert value == 0
        elif kind == "ones":
            assert value == 0xFF
        elif kind == "alternating":
            assert value in (0xAA, 0x55)
        seen.setdefault(kind, set()).add(value)
    assert set(seen) == set(DATA_KINDS), "every kind should appear in 2000 draws"
    assert len(seen["random"]) > 100, "random kind should cover many values"


def test_weights_roughly_respected():
    rng = random.Random(1)
    counts = Counter(random_word(rng, 16)[0] for _ in range(6000))
    # weights 1:1:1:3 -> expect ~1000, 1000, 1000, 3000
    assert 2500 < counts["random"] < 3500
    for kind in ("zero", "ones", "alternating"):
        assert 750 < counts[kind] < 1250


def test_same_seed_same_sequence():
    a = random.Random(42)
    b = random.Random(42)
    assert [random_word(a, 8) for _ in range(50)] == [random_word(b, 8) for _ in range(50)]


def test_gap_range_and_back_to_back():
    rng = random.Random(3)
    gaps = [random_gap(rng) for _ in range(2000)]
    assert min(gaps) == 0 and max(gaps) == 20
    assert 400 < gaps.count(0) < 800  # ~30% back-to-back
