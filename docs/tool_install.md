# Tool install notes

Verified on **Ubuntu 24.04.5 LTS** (Linux container) and on the GitHub Actions
`ubuntu-24.04` runner. Other systems are not tested.

| Tool | Version used | Source |
|---|---|---|
| Python | 3.13 (local), 3.12 (CI runner) | system `/usr/bin/python3` in a venv |
| Verilator | 5.020 | `apt install verilator` |
| Icarus Verilog | 12.0 | `apt install iverilog` |
| cocotb | 1.9.2 | `pip install -r requirements.txt` |
| pytest | 8.3.4 | `pip install -r requirements.txt` |
| cocotb-coverage | 1.2.0 | `pip install -r requirements.txt` |
| matplotlib | 3.9.2 (only to redraw the README waveform) | `pip install -r requirements-docs.txt` |
| GNU Make | 4.3 | system |
| GTKWave | 3.3.116 (apt candidate; optional, not used in CI or for the README image) | `apt install gtkwave` |

## Install

```bash
sudo apt-get update && sudo apt-get install -y verilator iverilog gtkwave
/usr/bin/python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Why cocotb 1.9.2 and not 2.x

cocotb 2.1.0's `Makefile.verilator` sets `VLT_MIN := 5.036` and errors out on
older Verilator. Ubuntu 24.04 apt provides Verilator 5.020, so cocotb 2.x would
need Verilator built from source (slow in CI). cocotb 1.9.2's minimum is 4.106.

## Gotcha found in M0

With cocotb 1.9.2, `make` exits 0 even when a test fails. `make test` therefore
runs `scripts/check_results.py`, which reads `tests/results.xml` and exits
non-zero on any failure, so CI goes red when it should.

## Gotcha: use the system Python

apt's Verilator calls `/usr/bin/python3` while building the simulator, and
cocotb sets `PYTHONHOME` to the Python it is installed in. If those differ
(e.g. `actions/setup-python` 3.13 vs runner system 3.12) the build dies with
`No module named 'encodings'`. So the venv must be made from `/usr/bin/python3`.

## Assertions: why Python monitors

Checked in M4: Verilator 5.020 accepts concurrent SVA (`assert property`),
Icarus Verilog 12 rejects it with a syntax error. The protocol checks are
therefore written as a cocotb monitor so they run on both simulators.

## Waveforms

- Verilator: `make waves` writes `tests/dump.vcd` and opens GTKWave.
- Icarus: `make -C tests TOP=spi SIM=icarus WAVES=1` writes an FST file in the run's `tests/sim_build/` folder.
- `make wave-png` redraws `docs/img/waves_modes.png` from a fresh Verilator VCD.
