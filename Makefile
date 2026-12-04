# Top-level entry points. Activate the venv first (see README quickstart).
SIM ?= verilator
RESULTS = tests/results

.PHONY: test random lint unit waves clean

# Parameter sets every test runs at, as DATA_WIDTH:CLK_DIV.
PARAMS ?= 8:1 8:2 8:4 8:7 16:1 16:3

test:            ## run all cocotb tests at every PARAMS set; fail if any test fails
	rm -rf $(RESULTS)
	$(MAKE) -C tests SIM=$(SIM) TOP=smoke
	@set -e; for p in $(PARAMS); do \
	  $(MAKE) -C tests SIM=$(SIM) TOP=spi DATA_WIDTH=$${p%%:*} CLK_DIV=$${p##*:}; \
	done
	python3 scripts/check_results.py $(RESULTS)/*.xml

SEED ?= 1
SEEDS ?= 1 2 3

random:          ## constrained-random test for SEED (or SEEDS="1 2 3"); prints replay cmd
	python3 scripts/random_run.py $(if $(filter command line,$(origin SEEDS)),$(SEEDS),$(SEED)) --sim $(SIM)

lint:            ## Verilator lint with all warnings on, at every PARAMS set
	verilator --lint-only -Wall rtl/smoke.sv
	@set -e; for p in $(PARAMS); do \
	  echo "lint spi_master DATA_WIDTH=$${p%%:*} CLK_DIV=$${p##*:}"; \
	  verilator --lint-only -Wall -GDATA_WIDTH=$${p%%:*} -GCLK_DIV=$${p##*:} rtl/spi_master.sv; \
	done

unit:            ## pytest unit tests for the Python helpers (no simulator)
	python3 -m pytest -q tests/unit

waves:           ## SPI tests on Verilator with VCD dump, then open GTKWave
	$(MAKE) -C tests SIM=verilator TOP=spi WAVES=1
	gtkwave tests/dump.vcd &

clean:
	rm -rf tests/sim_build $(RESULTS) tests/results.xml tests/dump.vcd tests/dump.fst
