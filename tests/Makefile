# cocotb makefile. Usually run from the repo root via `make test`.
#   make TOP=smoke            # smoke test (M0 toolchain check)
#   make TOP=spi              # SPI master tests, default DATA_WIDTH=8 CLK_DIV=4
#   make TOP=spi DATA_WIDTH=16 CLK_DIV=1
SIM          ?= verilator
TOP          ?= spi
TOPLEVEL_LANG = verilog
RTL_DIR       = $(abspath ../rtl)
RESULTS_DIR  ?= $(abspath results)
# DEFINES=MUT_X turns on a deliberate bug (mutation testing); TAG names the run.
DEFINES      ?=
TAG          ?=
COMPILE_ARGS += $(addprefix -D,$(DEFINES))

ifeq ($(TOP),smoke)
  VERILOG_SOURCES = $(RTL_DIR)/smoke.sv
  TOPLEVEL        = smoke
  MODULE          = test_smoke
  RUN_NAME        = smoke_$(SIM)
else ifeq ($(TOP),spi)
  DATA_WIDTH     ?= 8
  CLK_DIV        ?= 4
  export DATA_WIDTH CLK_DIV
  VERILOG_SOURCES = $(RTL_DIR)/spi_master.sv
  TOPLEVEL        = spi_master
  MODULE          = test_spi_directed
  RUN_NAME        = spi_$(SIM)_w$(DATA_WIDTH)_d$(CLK_DIV)$(TAG)
  ifeq ($(SIM),verilator)
    COMPILE_ARGS += -GDATA_WIDTH=$(DATA_WIDTH) -GCLK_DIV=$(CLK_DIV)
  else ifeq ($(SIM),icarus)
    COMPILE_ARGS += -Pspi_master.DATA_WIDTH=$(DATA_WIDTH) -Pspi_master.CLK_DIV=$(CLK_DIV)
  endif
else ifeq ($(TOP),spi_random)
  DATA_WIDTH     ?= 8
  CLK_DIV        ?= 4
  RANDOM_SEED    ?= 1
  NUM_TRANSFERS  ?= 200
  export DATA_WIDTH CLK_DIV RANDOM_SEED NUM_TRANSFERS RANDOM_LOG COVERAGE_FILE
  VERILOG_SOURCES = $(RTL_DIR)/spi_master.sv
  TOPLEVEL        = spi_master
  MODULE          = test_spi_random
  RUN_NAME        = spi_random_$(SIM)_w$(DATA_WIDTH)_d$(CLK_DIV)_s$(RANDOM_SEED)$(TAG)
  # Same compiled model as TOP=spi: only the Python test differs.
  BUILD_NAME      = spi_$(SIM)_w$(DATA_WIDTH)_d$(CLK_DIV)$(TAG)
  ifeq ($(SIM),verilator)
    COMPILE_ARGS += -GDATA_WIDTH=$(DATA_WIDTH) -GCLK_DIV=$(CLK_DIV)
  else ifeq ($(SIM),icarus)
    COMPILE_ARGS += -Pspi_master.DATA_WIDTH=$(DATA_WIDTH) -Pspi_master.CLK_DIV=$(CLK_DIV)
  endif
else
  $(error unknown TOP=$(TOP), use smoke, spi or spi_random)
endif

BUILD_NAME ?= $(RUN_NAME)

# One build dir and one results file per (design, simulator, parameters),
# so different runs never reuse each other's compiled model.
SIM_BUILD = sim_build/$(BUILD_NAME)
export COCOTB_RESULTS_FILE = $(RESULTS_DIR)/$(RUN_NAME).xml
$(shell mkdir -p $(RESULTS_DIR))

# WAVES=1 -> Verilator writes dump.vcd (Icarus uses cocotb's WAVES support).
ifeq ($(WAVES),1)
  VERILATOR_TRACE = 1
endif

include $(shell cocotb-config --makefiles)/Makefile.sim
