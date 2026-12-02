# Top-level entry points. Activate the venv first (see README quickstart).
SIM ?= verilator
RESULTS = tests/results

.PHONY: test lint unit waves clean

test:            ## run all cocotb tests; non-zero exit if any test fails
	rm -rf $(RESULTS)
	$(MAKE) -C tests SIM=$(SIM) TOP=smoke
	$(MAKE) -C tests SIM=$(SIM) TOP=spi
	python3 scripts/check_results.py $(RESULTS)/*.xml

lint:            ## Verilator lint with all warnings on
	verilator --lint-only -Wall rtl/smoke.sv
	verilator --lint-only -Wall rtl/spi_master.sv

unit:            ## pytest unit tests for the Python helpers (no simulator)
	python3 -m pytest -q tests/unit

waves:           ## SPI tests on Verilator with VCD dump, then open GTKWave
	$(MAKE) -C tests SIM=verilator TOP=spi WAVES=1
	gtkwave tests/dump.vcd &

clean:
	rm -rf tests/sim_build $(RESULTS) tests/results.xml tests/dump.vcd tests/dump.fst
