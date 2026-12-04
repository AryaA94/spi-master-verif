"""Coverage bin classifiers (pure Python, unit-tested). Used by coverage_model."""

CLK_DIV_BINS = ("1", "2", "3-4", "5-8")
DATA_BINS = ("zero", "ones", "alternating", "other")
GAP_BINS = ("back_to_back", "gapped")


def clk_div_bin(clk_div):
    if clk_div == 1:
        return "1"
    if clk_div == 2:
        return "2"
    if 3 <= clk_div <= 4:
        return "3-4"
    if 5 <= clk_div <= 8:
        return "5-8"
    raise ValueError(f"CLK_DIV {clk_div} outside the coverage plan (1..8)")


def data_bin(value, width):
    """Classify a data word by its value (not by how it was generated)."""
    ones = (1 << width) - 1
    alt = int("10" * (width // 2), 2)
    if value == 0:
        return "zero"
    if value == ones:
        return "ones"
    if value in (alt, alt >> 1):
        return "alternating"
    return "other"
