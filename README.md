# spi-master-verif

A parameterized SPI master in SystemVerilog, verified with a Python (cocotb)
testbench on Verilator. Student portfolio project; simulation only, no hardware.

> **Status: M0 (toolchain setup).** The SPI design does not exist yet.
> The only RTL today is `rtl/smoke.sv`, a one-register test design used to
> prove the cocotb + Verilator + CI flow.

## Quickstart

Needs Ubuntu 24.04 (or similar) with `verilator` and `iverilog` installed
(see [docs/tool_install.md](docs/tool_install.md)).

```bash
git clone https://github.com/AryaA94/spi-master-verif.git && cd spi-master-verif
/usr/bin/python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make test            # cocotb tests on Verilator (SIM=icarus for Icarus)
make unit            # pytest for the Python helper scripts
```

## Repo layout

```
rtl/        SystemVerilog design files
tests/      cocotb testbenches (+ tests/unit for plain pytest)
scripts/    helper scripts (results checking, later: regression)
docs/       spec and tool notes
```

## Tools and versions

See [docs/tool_install.md](docs/tool_install.md). Short version: Verilator 5.020,
Icarus Verilog 12.0, cocotb 1.9.2, Python 3.13 locally / 3.12 in CI (system Python), Ubuntu 24.04.

## Results

None yet. Every number added here will come with the command that produces it.

## Limitations

- Simulation only. Nothing has been run on an FPGA or real SPI device.
- Only tested on Ubuntu 24.04 (local container and GitHub Actions).

## License

MIT, see [LICENSE](LICENSE).
