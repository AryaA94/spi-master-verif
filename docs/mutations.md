# Mutation testing results

**Question this answers:** if the RTL had a bug, would the testbench notice?

Each "mutation" is one deliberate bug, inserted with an `` `ifdef MUT_* `` block in
`rtl/spi_master.sv`. All of them are off in normal builds. `make mutation`
(`scripts/mutation_run.py`) builds the RTL once per mutation, runs the directed
suite (32 tests at each of `DATA_WIDTH:CLK_DIV` = 8:1, 8:4, 16:3) and the random
test (seeds 1, 2, 3), and records which tests and which protocol-monitor checks
failed. A run with no mutation ("control") must pass, otherwise the table would
be meaningless.

Command: `make mutation` (Verilator, 4 parallel jobs). Output is copied below
unedited from `tests/results_mutation/summary.md`.

| Mutation | Bug | Directed tests failed | Random seeds failed | Monitor checks that fired (tests) | Result |
|---|---|---|---|---|---|
| `control` | no bug (baseline) | 0/96 | 0/3 | none | pass (expected) |
| `MUT_CPHA_EDGE` | wrong sampling edge for CPHA=1 (CPHA ignored) | 42/96 | 3/3 | mosi_stable (39) | **caught** |
| `MUT_CPHA_LIVE` | uses live cpha input instead of the value captured at start | 12/96 | 0/3 | mosi_stable (12) | **caught** |
| `MUT_BIT_COUNT` | off-by-one bit count (N-1 bits per transfer) | 84/96 | 3/3 | edge_count (87), timing (87) | **caught** |
| `MUT_CS_EARLY` | cs_n releases one clock early | 84/96 | 3/3 | cs_n_iff_busy (87), done_one_cycle (3), edge_count (28), sclk_idle_cpol (12), timing (87) | **caught** |
| `MUT_LSB_FIRST` | bit order swapped (LSB first, tx and rx) | 84/96 | 3/3 | none | **caught** |
| `MUT_DONE_STUCK` | done stuck high after the first transfer | 84/96 | 3/3 | done_one_cycle (87) | **caught** |
| `MUT_DIV_OFF` | clock divider off by one (half-period CLK_DIV+1) | 84/96 | 3/3 | none | **caught** |
| `MUT_SCLK_IDLE` | SCLK idles low regardless of cpol | 54/96 | 3/3 | mosi_stable (36), sclk_idle_cpol (51) | **caught** |
| `MUT_START_BUSY` | start while busy reloads tx data | 12/96 | 3/3 | none | **caught** |
| `MUT_RESET_CS` | reset does not release cs_n | 18/96 | 3/3 | cs_n_iff_busy (21), mosi_stable (6) | **caught** |
| `MUT_MOSI_ON_SAMPLE` | MOSI also changes on sampling edges | 84/96 | 3/3 | mosi_stable (87) | **caught** |

11 of 11 injected bugs caught (simulator: verilator; directed params [(8, 1), (8, 4), (16, 3)]; random seeds [1, 2, 3]). Control run: passed.

"Monitor checks that fired (tests)" = the protocol-monitor checks
(`tests/models/protocol_monitor.py`) that reported a violation, and in how many
tests. "none" means the bug was caught by data checks (scoreboard or directed
asserts), not by a pin-protocol rule.

## Notes on the interesting rows

- **`MUT_CPHA_LIVE` is missed by the random test (0/3 seeds).** The random test
  only changes `cpol`/`cpha` while idle, so using the live input instead of the
  captured value makes no difference there. Only the directed `mode_change`
  test (which flips the mode mid-transfer) catches it. This is why the project
  keeps both directed and random tests.
- **`MUT_LSB_FIRST`, `MUT_START_BUSY` and `MUT_DIV_OFF` fire no monitor check.**
  The first two only corrupt data (pin timing is legal), so the scoreboard and
  directed data checks catch them. For `MUT_DIV_OFF` the tests' own "done within
  (2N+1)*CLK_DIV clocks" checks fail mid-transfer, before the monitor gets to
  judge a completed transfer, so its `timing` check is never reached. The
  `timing` check is shown to work by `MUT_BIT_COUNT` and `MUT_CS_EARLY`.
- **`MUT_START_BUSY` is caught by only 12 directed tests**: the
  `start_while_busy` test in 4 modes x 3 parameter sets. The random test catches
  it because about 20% of its transfers get a stray `start` pulse. An earlier
  version of the random test had no such pulses and missed this bug (M3).
- Every one of the 6 monitor checks fires for at least one mutation, so none of
  them is a check that can never fail.

## Limits of this result

- 11 hand-written mutations, chosen by the same person who wrote the testbench.
  A tool that generates mutations automatically would be a stronger test.
- Run on Verilator only. Directed and random suites also pass on Icarus
  without mutations.
