# Top-level entry points. Activate the venv first (see README quickstart).
SIM ?= verilator

.PHONY: test unit waves clean

test:            ## run all cocotb tests; non-zero exit if any test fails
	$(MAKE) -C tests SIM=$(SIM)
	python3 scripts/check_results.py tests/results.xml

unit:            ## pytest unit tests for the Python helpers (no simulator)
	python3 -m pytest -q tests/unit

waves:           ## Verilator run with VCD dump, then open GTKWave
	$(MAKE) -C tests SIM=$(SIM) WAVES=1
	gtkwave tests/dump.vcd &

clean:
	$(MAKE) -C tests clean
	rm -f tests/results.xml tests/dump.vcd tests/dump.fst
