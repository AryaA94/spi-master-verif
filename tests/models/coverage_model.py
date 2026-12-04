"""Functional coverage model (M5), built with cocotb-coverage.

Main goal (from the project plan): the cross
    mode (4) x CLK_DIV bin (4) x tx data pattern (4) x back-to-back/gapped (2)
= 128 bins. A bin counts as covered after 1 hit. Extra coverpoints (not in
the cross) record the slave's data patterns, DATA_WIDTH, and the
start-while-busy / reset-abort events.

Sampled once per transfer by the random test. Each run exports a YAML file;
scripts/coverage_report.py merges the files from many runs and reports.
"""

from cocotb_coverage.coverage import CoverCross, CoverPoint, coverage_db

from .bins import CLK_DIV_BINS, DATA_BINS, GAP_BINS, clk_div_bin, data_bin

CROSS = "spi.cross.mode_div_data_gap"


@CoverPoint("spi.mode", xf=lambda t: t["mode"], bins=[0, 1, 2, 3])
@CoverPoint("spi.clk_div", xf=lambda t: clk_div_bin(t["clk_div"]), bins=list(CLK_DIV_BINS))
@CoverPoint("spi.tx_data", xf=lambda t: data_bin(t["tx"], t["width"]), bins=list(DATA_BINS))
@CoverPoint("spi.gap", xf=lambda t: t["gap_bin"], bins=list(GAP_BINS))
@CoverCross(CROSS, items=["spi.mode", "spi.clk_div", "spi.tx_data", "spi.gap"])
@CoverPoint("spi.miso_data", xf=lambda t: data_bin(t["miso"], t["width"]), bins=list(DATA_BINS))
@CoverPoint("spi.data_width", xf=lambda t: t["width"], bins=[8, 16])
def sample_transfer(t):
    """t: dict with mode, clk_div, width, tx, miso, gap_bin (one completed transfer)."""


@CoverPoint("spi.event", xf=lambda e: e, bins=["start_while_busy", "reset_mid_transfer"])
def sample_event(event):
    """Called once per stray start pulse / per reset during a transfer."""


def export(path):
    coverage_db.export_to_yaml(filename=path)
