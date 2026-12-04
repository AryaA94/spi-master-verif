# Top-level entry points. Activate the venv first (see README quickstart).
SIM ?= verilator
RESULTS = tests/results

.PHONY: test random regress coverage mutation lint unit waves wave-png clean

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
SEEDS_N ?= 20
JOBS ?= 4

random:          ## constrained-random test for SEED (or SEEDS="1 2 3"); prints replay cmd
	python3 scripts/random_run.py $(if $(filter command line,$(origin SEEDS)),$(SEEDS),$(SEED)) --sim $(SIM)

regress:         ## directed + random seeds 1..SEEDS_N + closure runs + coverage table
	python3 scripts/regress.py --seeds $(SEEDS_N) --sim $(SIM)

coverage:        ## merge coverage from the random runs already in tests/results
	python3 scripts/coverage_report.py

mutation:        ## inject each MUT_* bug and check the testbench catches it
	python3 scripts/mutation_run.py --jobs $(JOBS) --sim $(SIM)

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

wave-png:        ## redraw docs/img/waves_modes.png from a fresh Verilator VCD (needs requirements-docs.txt)
	rm -f tests/dump.vcd
	$(MAKE) -C tests TOP=spi SIM=verilator DATA_WIDTH=8 CLK_DIV=2 TAG=_waves WAVES=1 \
	  TESTCASE=single_transfer_001,single_transfer_002,single_transfer_003,single_transfer_004
	python3 scripts/plot_waves.py tests/dump.vcd docs/img/waves_modes.png

clean:
	rm -rf tests/sim_build $(RESULTS) tests/results_mutation tests/results.xml tests/dump.vcd tests/dump.fst
