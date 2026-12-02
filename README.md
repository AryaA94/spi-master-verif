# spi-master-verif

A parameterized SPI master in SystemVerilog, verified with a Python (cocotb)
testbench on Verilator. Student portfolio project; simulation only, no hardware.

> **Status: M1 of 7.** `rtl/spi_master.sv` works in **mode 0 only**
> (CPOL=0, CPHA=0), checked by 3 directed tests against a Python slave model.
> Modes 1-3 come in M2. Behavior is defined in [docs/spec.md](docs/spec.md).

## Quickstart

Needs Ubuntu 24.04 (or similar) with `verilator` and `iverilog` installed
(see [docs/tool_install.md](docs/tool_install.md)).

```bash
git clone https://github.com/AryaA94/spi-master-verif.git && cd spi-master-verif
/usr/bin/python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make test            # all cocotb tests on Verilator (SIM=icarus for Icarus)
make unit            # pytest for the Python helper scripts
```

## Repo layout

```
rtl/spi_master.sv        the design (SPI master)
rtl/smoke.sv             M0 toolchain check, not part of the design
docs/spec.md             the spec the tests are written from (rules R1-R11)
tests/test_spi_mode0.py  directed tests (cite spec rules in every assert)
tests/models/            Python reference slave model + bit-order helpers
tests/unit/              plain pytest tests for the Python helpers
scripts/check_results.py turns cocotb results into a pass/fail exit code
```

Other commands: `make lint` (verilator -Wall), `make waves` (VCD + GTKWave),
`make -C tests TOP=spi DATA_WIDTH=16 CLK_DIV=1` (other parameters).

## Tools and versions

See [docs/tool_install.md](docs/tool_install.md). Short version: Verilator 5.020,
Icarus Verilog 12.0, cocotb 1.9.2, Python 3.13 locally / 3.12 in CI (system Python), Ubuntu 24.04.

## Results

None yet. Every number added here will come with the command that produces it.

## Limitations

- Simulation only. Nothing has been run on an FPGA or real SPI device.
- Only mode 0 is implemented so far; `cpol`/`cpha` inputs are ignored (M1).
- The slave model and the RTL were both written for this project, from the
  same spec, so a misreading of the spec could be shared by both.
- Only tested on Ubuntu 24.04 (local container and GitHub Actions).

## License

MIT, see [LICENSE](LICENSE).
