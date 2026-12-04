# spi-master-verif

A parameterized SPI master in SystemVerilog, verified with a Python (cocotb)
testbench on Verilator. Student portfolio project; simulation only, no hardware.

> **Status: M3 of 7.** `rtl/spi_master.sv` supports all four SPI modes
> (runtime `cpol`/`cpha`) and is parameterized by `DATA_WIDTH` and `CLK_DIV`.
> Verified with directed tests and a seeded constrained-random test with a
> scoreboard. Protocol monitors, coverage and mutation testing come in M4-M6.
> Behavior is defined in [docs/spec.md](docs/spec.md).

## Quickstart

Needs Ubuntu 24.04 (or similar) with `verilator` and `iverilog` installed
(see [docs/tool_install.md](docs/tool_install.md)).

```bash
git clone https://github.com/AryaA94/spi-master-verif.git && cd spi-master-verif
/usr/bin/python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make test            # all cocotb tests, 6 parameter sets, Verilator (SIM=icarus for Icarus)
make random SEED=1   # one constrained-random run (200 transfers), prints its seed
```

## Repo layout

```
rtl/spi_master.sv        the design (SPI master)
rtl/smoke.sv             M0 toolchain check, not part of the design
docs/spec.md             the spec the tests are written from (rules R1-R11)
tests/test_spi_directed.py  directed tests, all 4 modes (each assert cites a spec rule)
tests/test_spi_random.py    constrained-random test, checked by a scoreboard
tests/models/            reference slave model, scoreboard, random stimulus helpers
tests/unit/              plain pytest tests for the Python helpers
scripts/check_results.py turns cocotb results into a pass/fail exit code
scripts/random_run.py    runs random seeds; the seed picks DATA_WIDTH and CLK_DIV
```

Other commands: `make unit` (pytest), `make lint` (verilator -Wall), `make waves` (VCD + GTKWave),
`make -C tests TOP=spi DATA_WIDTH=16 CLK_DIV=1` (other parameters).

## Tools and versions

See [docs/tool_install.md](docs/tool_install.md). Short version: Verilator 5.020,
Icarus Verilog 12.0, cocotb 1.9.2, Python 3.13 locally / 3.12 in CI (system Python), Ubuntu 24.04.

## Results

Simulation results from this repo's own testbench (no hardware).

**Directed tests (M2).** `make test` runs 8 directed tests x 4 SPI modes = 32
tests at each of 6 parameter sets (`DATA_WIDTH:CLK_DIV` = 8:1, 8:2, 8:4, 8:7,
16:1, 16:3), plus 2 smoke tests.

| Command | Result |
|---|---|
| `make test SIM=verilator` | 194/194 passed |
| `make test SIM=icarus` | 194/194 passed |
| `make lint` | 0 Verilator `-Wall` warnings at all 6 parameter sets |

Directed tests: single transfer; three transfers; data patterns 0x00/0xFF/0xAA/0x55;
back-to-back (next start one clock after `done`); `start` held high while busy;
reset at 4 points in a transfer; `cpol`/`cpha` changes while idle and mid-transfer;
idle levels after reset.

**Constrained-random test (M3).** Each seed runs 200 transfers with a random
mode per transfer, random data (all-zeros / all-ones / alternating / random),
random idle gaps (about 30% back-to-back), stray `start` pulses while busy
(about 20% of transfers) and resets mid-transfer (about 5%). The seed also
picks `DATA_WIDTH` (8 or 16) and `CLK_DIV` (1-8). A scoreboard checks each
transfer's MOSI word, sampling-edge count and `rx_data`.

| Command | Result |
|---|---|
| `make random SEEDS="$(seq -s ' ' 1 20)"` | 20/20 seeds passed (4,000 transfers) |
| `make random SIM=icarus SEEDS="1 2 3 4 5"` | 5/5 seeds passed |
| `make unit` | 24/24 pytest unit tests passed |

Replay: `python3 scripts/random_run.py 7` run twice gives byte-identical
transaction logs (`tests/results/*_s7.log`).

## Limitations

- Simulation only. Nothing has been run on an FPGA or real SPI device.
- No protocol monitors, functional coverage or mutation score yet (M4-M6).
  For example, seeds 1-20 happen to never pick `CLK_DIV=1` (the directed
  tests do cover it); coverage in M5 is meant to find gaps like this.
- The random test changes `cpol` only while idle with at least one idle clock
  before the next start (a back-to-back transfer keeps the previous mode).
- The slave model and the RTL were both written for this project, from the
  same spec, so a misreading of the spec could be shared by both.
- Only tested on Ubuntu 24.04 (local container and GitHub Actions).

## License

MIT, see [LICENSE](LICENSE).
