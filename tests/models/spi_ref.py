"""Pure-Python helpers for SPI bit order (spec R7: MSB first). No simulator."""


def int_to_bits_msb(value, width):
    """Return `value` as a list of `width` bits, most significant bit first.

    >>> int_to_bits_msb(0b1010, 4)
    [1, 0, 1, 0]
    """
    if width < 1:
        raise ValueError(f"width must be >= 1, got {width}")
    if not 0 <= value < (1 << width):
        raise ValueError(f"value {value} does not fit in {width} bits")
    return [(value >> i) & 1 for i in range(width - 1, -1, -1)]


def bits_msb_to_int(bits):
    """Inverse of int_to_bits_msb: [1, 0, 1, 0] -> 10."""
    value = 0
    for bit in bits:
        if bit not in (0, 1):
            raise ValueError(f"bits must be 0 or 1, got {bit!r}")
        value = (value << 1) | bit
    return value
