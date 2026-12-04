# spi-master-verif

A parameterized SPI master in SystemVerilog, verified with a Python (cocotb)
testbench on Verilator and Icarus Verilog: directed tests, seeded
constrained-random tests with a scoreboard, protocol monitors, functional
coverage and mutation testing, all run in GitHub Actions.

Student portfolio project. **Simulation only**: nothing here has run on an FPGA
or talked to a real SPI device. Every number below comes from a command shown
next to it, which you can rerun.

![SPI master waveforms in all four modes](docs/img/waves_modes.png)

*Drawn from a real Verilator VCD by `make wave-png`. Each panel sends `0xB4` on
MOSI while the slave model sends `0x4D` on MISO; dashed lines are sampling edges.*

## Quickstart

Needs Ubuntu 24.04 (or similar) with `verilator` and `iverilog` from apt
(see [docs/tool_install.md](docs/tool_install.md)).

```bash
git clone https://github.com/AryaA94/spi-master-verif.git && cd spi-master-verif
/usr/bin/python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make test            # directed tests at 6 parameter sets (SIM=icarus for Icarus)
make random SEED=1   # one constrained-random run (200 transfers), prints its seed
```

More: `make regress` (full regression with summary table, about 3 minutes),
`make mutation` (bug-injection table), `make lint`, `make unit`, `make waves`.

## The design

`rtl/spi_master.sv`, specified in [docs/spec.md](docs/spec.md) (rules R1-R11).

| | |
|---|---|
| Parameters | `DATA_WIDTH` (default 8; tested 8 and 16), `CLK_DIV` (SCLK period = 2*`CLK_DIV` clocks; tested 1-8) |
| SPI modes | all four, chosen at runtime by `cpol`/`cpha`, captured when `start` is accepted |
| Host side | `start` pulse, `tx_data`, `rx_data`, `busy`, one-cycle `done`, synchronous `rst_n` |
| Bus side | `cs_n`, `sclk`, `mosi`, `miso`; MSB first |
| Timing | `done` exactly (2N+1)*`CLK_DIV` clocks after `start` is accepted |

Inside it is one counter that makes a "tick" every `CLK_DIV` clocks, an edge
counter, and two shift registers. Each tick toggles SCLK; depending on CPHA the
edge either samples MISO or launches the next MOSI bit.

## How the testbench works

```mermaid
flowchart LR
    subgraph TB["cocotb testbench (Python)"]
        STIM["Test / stimulus<br/>directed or seeded random"]
        SB["Scoreboard<br/>expected vs actual, per transfer"]
        HMON["Host monitor<br/>rx_data at done"]
        PMON["Protocol monitor<br/>6 pin-rule checks, every clock"]
        SLAVE["Reference SPI slave<br/>(written from the spec)"]
        COV["Coverage<br/>cocotb-coverage"]
    end
    DUT["spi_master.sv<br/>(DUT)"]
    STIM -- "start, tx_data, cpol, cpha, rst_n" --> DUT
    STIM -- "expected words" --> SB
    DUT -- "cs_n, sclk, mosi" --> SLAVE
    SLAVE -- miso --> DUT
    SLAVE -- "word seen on MOSI" --> SB
    DUT -- "done, rx_data" --> HMON --> SB
    DUT -. "all pins" .-> PMON
    STIM -- "one sample per transfer" --> COV
```

- **Spec first.** The tests check the numbered rules in `docs/spec.md`, not
  what the RTL happens to do. Every directed assert names its rule.
- **Reference slave** (`tests/models/spi_slave.py`): behaves like a slave in any
  mode, samples MOSI and drives MISO.
- **Scoreboard** (`tests/models/scoreboard.py`): for each accepted `start` it
  expects a MOSI word, N sampling edges and an `rx_data`, and compares them with
  what the slave and a host-side monitor actually saw.
- **Protocol monitor** (`tests/models/protocol_monitor.py`): runs in every
  directed and random test and checks, on every clock edge: `cs_n` low only
  while busy; SCLK idles at `cpol`; 2N SCLK edges with N sampling edges per
  transfer; MOSI changes only on launch edges (stable around sampling edges);
  `done` lasts one clock; SCLK edge spacing and transfer length.
- **Why Python monitors and not SVA:** Verilator 5.020 accepts concurrent
  SystemVerilog assertions, but Icarus Verilog 12 rejects them (syntax error on
  `assert property`, checked during M4). Writing the checks in cocotb lets the
  same checks run on both simulators.

## Results

All results are from simulation of this repo's own testbench on Ubuntu 24.04.

### Regression

`make regress` runs the directed suite (8 tests x 4 modes = 32 tests at each of
6 parameter sets, plus 2 smoke tests), random seeds 1-20, the 3
coverage-closure runs, and the coverage merge.

| Command | Directed tests | Random runs (200 transfers each) | Cross coverage |
|---|---|---|---|
| `make regress` | 194/194 passed | 23/23 passed | 128/128 bins (100.00%) |
| `make regress SIM=icarus` | 194/194 passed | 23/23 passed | 128/128 bins (100.00%) |

Also: `make lint` gives 0 `verilator -Wall` warnings at all 6 parameter sets;
`make unit` passes 27/27 pytest unit tests for the Python models and scripts.

**Seeds and replay.** Every random run prints its seed, and the seed picks
everything: `DATA_WIDTH`, `CLK_DIV`, each transfer's mode, data, gap, stray
`start` pulses (about 20% of transfers) and mid-transfer resets (about 5%).
`python3 scripts/random_run.py 7` run twice gave byte-identical transaction logs.
A failing seed prints its own replay command.

### Functional coverage

The coverage goal from the project plan is the cross
**mode (4) x CLK_DIV bin {1, 2, 3-4, 5-8} x tx data {zero, ones, alternating,
other} x {back-to-back, gapped} = 128 bins**, sampled once per completed random
transfer (`tests/models/coverage_model.py`).

| Random runs merged | Cross bins covered |
|---|---|
| seeds 1-20 only | 92/128 (71.88%); holes: all 32 `CLK_DIV=1` bins and 4 back-to-back `CLK_DIV=2` bins |
| + 3 closure runs with `CLK_DIV` pinned (seeds 21, 22, 23) | 128/128 (100.00%) |

Commands: `make regress` (prints the report), or `make random SEEDS="..."`
then `make coverage`. The closure runs are listed in `scripts/regress.py`.

**What 100% does and does not mean:** every bin of *this* model was hit at
least once. It does not prove the design is correct, and it says nothing about
behavior the model does not measure (for example, a mode change in the same
clock as a back-to-back start is excluded by the random test's constraints).

### Mutation testing

`make mutation` injects 11 deliberate bugs one at a time (compile-time defines
in the RTL) and runs the directed suite (3 parameter sets) plus random seeds 1-3
against each. **11 of 11 injected bugs were caught**, and the no-bug control
run passed. Full table and notes: [docs/mutations.md](docs/mutations.md).

| Bug (define) | Caught by |
|---|---|
| wrong sampling edge for CPHA (`MUT_CPHA_EDGE`) | directed, random, monitor |
| live `cpha` instead of captured (`MUT_CPHA_LIVE`) | directed `mode_change` only (random: 0/3) |
| one bit short (`MUT_BIT_COUNT`) | directed, random, monitor |
| `cs_n` releases one clock early (`MUT_CS_EARLY`) | directed, random, monitor |
| LSB first (`MUT_LSB_FIRST`) | directed, random |
| `done` stuck high (`MUT_DONE_STUCK`) | directed, random, monitor |
| divider off by one (`MUT_DIV_OFF`) | directed, random |
| SCLK ignores `cpol` when idle (`MUT_SCLK_IDLE`) | directed, random, monitor |
| `start` while busy reloads data (`MUT_START_BUSY`) | directed, random |
| reset leaves `cs_n` low (`MUT_RESET_CS`) | directed, random, monitor |
| MOSI moves on sampling edges (`MUT_MOSI_ON_SAMPLE`) | directed, random, monitor |

## Three things the testbench caught in itself

These are bugs in my own tests, found by checking that tests can fail:

1. **Palindrome test data.** The first mode-0 tests used `0xA5`, `0x5A`, `0x81`
   (and the slave sent `0x3C`, `0x7E`, `0xC3`). All of them read the same
   bit-reversed, so an LSB-first bug passed. Fixed with non-palindromic words
   and a guard that rejects palindromes.
2. **Random stimulus that could not reach two bugs.** The first random test had
   no stray `start` pulses and no resets, so it caught only 2 of 4 injected
   bugs. Adding both raised it to 4 of 4.
3. **A coverage hole.** Seeds 1-20 never picked `CLK_DIV=1`; the coverage report
   showed it (71.88%), and three pinned runs closed it.

## CI

GitHub Actions (`.github/workflows/ci.yml`) runs on every push, on Verilator and
Icarus: lint, unit tests, and `make regress SEEDS_N=3`. A second workflow
(`mutation.yml`) reruns the mutation table when RTL or tests change.
The short CI regression (seeds 1-3 plus the 3 closure runs) reaches 125/128
cross bins (97.66%) in its log; the 100% figure above needs the full
`make regress` (seeds 1-20 plus closure runs).

## Repo layout

```
rtl/spi_master.sv            the design (+ MUT_* bug switches, off by default)
rtl/smoke.sv                 M0 toolchain check, not part of the design
docs/spec.md                 the spec the tests are written from (R1-R11)
docs/mutations.md            mutation results and notes
docs/tool_install.md         tools, versions, and setup gotchas
tests/test_spi_directed.py   8 directed tests x 4 modes
tests/test_spi_random.py     constrained-random test (scoreboard, monitor, coverage)
tests/models/                slave model, scoreboard, protocol monitor, coverage, stimulus
tests/unit/                  pytest tests for the Python helpers
scripts/regress.py           regression + summary table
scripts/random_run.py        run seeds; prints replay commands
scripts/coverage_report.py   merge coverage from many runs, list holes
scripts/mutation_run.py      bug-injection campaign
scripts/plot_waves.py        draw the README waveform from a VCD
scripts/check_results.py     cocotb results -> exit code (cocotb 1.9 make exits 0 on failures)
```

## Tools and versions

Ubuntu 24.04.5, Verilator 5.020, Icarus Verilog 12.0, cocotb 1.9.2,
cocotb-coverage 1.2.0, Python 3.13 locally and 3.12 in CI (system Python).
Exact pins in `requirements.txt`; why these versions in
[docs/tool_install.md](docs/tool_install.md).

## Limitations

- **Simulation only.** No FPGA, no real SPI device, no timing constraints, no
  synthesis results. Nothing here shows real-hardware behavior.
- **Same author for design and checker.** The RTL, the slave model and the
  spec were all written for this project; a misreading of SPI shared by all
  three would not be caught. The slave was not checked against a third-party
  SPI model.
- **The random test changes the mode only while idle**, with at least one idle
  clock before the next start (back-to-back transfers keep the mode). A mode
  change mid-transfer is tested only by the directed `mode_change` test.
- **Coverage model is small** (one 128-bin cross plus 7 coverpoints). 100% of
  it is not proof of correctness.
- **Mutations are hand-written** (11), by the same author as the tests.
- **Not done (stretch goals):** UVM version, formal proof (SymbiYosys),
  synthesis/Fmax numbers.
- Only tested on Ubuntu 24.04 (local container and GitHub Actions runners).

## License

MIT, see [LICENSE](LICENSE).
