"""Random stimulus helpers for the constrained-random test (pure Python).

All randomness comes from a `random.Random(seed)` object passed in, never
from the global `random` module, so a run is fully defined by its seed.
"""

# Data kinds and their weights: "random" is picked half the time, and each
# corner pattern (all zeros, all ones, alternating bits) a sixth of the time.
DATA_KINDS = ("zero", "ones", "alternating", "random")
DATA_WEIGHTS = (1, 1, 1, 3)


def alternating(width, start_bit):
    """width bits of 1010... (start_bit=1) or 0101... (start_bit=0), MSB first."""
    word = 0
    bit = start_bit
    for _ in range(width):
        word = (word << 1) | bit
        bit ^= 1
    return word


def random_word(rng, width):
    """Pick a data kind (weighted), then a word of that kind.

    Returns (kind, value) with 0 <= value < 2**width.
    """
    kind = rng.choices(DATA_KINDS, weights=DATA_WEIGHTS)[0]
    if kind == "zero":
        value = 0
    elif kind == "ones":
        value = (1 << width) - 1
    elif kind == "alternating":
        value = alternating(width, rng.randrange(2))
    else:
        value = rng.getrandbits(width)
    return kind, value


def random_gap(rng, max_gap=20, back_to_back_weight=0.3):
    """Idle clocks between done and the next accepted start.

    0 means back-to-back (start accepted one clock after done, spec R9).
    """
    if rng.random() < back_to_back_weight:
        return 0
    return rng.randint(1, max_gap)
