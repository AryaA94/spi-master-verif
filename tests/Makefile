# cocotb makefile for the smoke test. Run from repo root via `make test`.
SIM          ?= verilator
TOPLEVEL_LANG = verilog
RTL_DIR       = $(abspath ../rtl)

VERILOG_SOURCES = $(RTL_DIR)/smoke.sv
TOPLEVEL        = smoke
MODULE          = test_smoke

# WAVES=1 -> Verilator writes dump.vcd (Icarus uses cocotb's WAVES support).
ifeq ($(WAVES),1)
  VERILATOR_TRACE = 1
endif

include $(shell cocotb-config --makefiles)/Makefile.sim
