# SPI master: specification

This is the contract the testbench is written against. The RTL must meet it;
the tests must not peek at the RTL to decide what is "correct".
Rules are numbered (R1, R2, ...) so tests and checks can cite them.

## Parameters

| Name | Default | Legal values | Meaning |
|---|---|---|---|
| `DATA_WIDTH` | 8 | >= 2 (tested: 8, 16) | bits per transfer, N |
| `CLK_DIV` | 4 | >= 1 | SCLK half-period in system clocks. SCLK period = 2*CLK_DIV clocks |

## Interface

| Port | Dir | Width | Description |
|---|---|---|---|
| `clk` | in | 1 | system clock; everything happens on its rising edge |
| `rst_n` | in | 1 | synchronous reset, active low |
| `cpol` | in | 1 | clock polarity: SCLK idle level |
| `cpha` | in | 1 | clock phase: 0 = sample on leading edge, 1 = sample on trailing edge |
| `start` | in | 1 | request a transfer (1-cycle pulse expected) |
| `tx_data` | in | N | word to send, captured when `start` is accepted |
| `rx_data` | out | N | word received; valid when `done` is 1, held until the next `done` |
| `busy` | out | 1 | 1 from the accepted `start` until the transfer ends |
| `done` | out | 1 | 1 for exactly one clock when a transfer completes |
| `cs_n` | out | 1 | chip select, active low |
| `sclk` | out | 1 | SPI clock |
| `mosi` | out | 1 | master out, slave in |
| `miso` | in | 1 | master in, slave out |

## Behavior

- **R1 Start.** `start` is *accepted* at a rising edge of `clk` where `start`=1 and `busy`=0.
  `tx_data`, `cpol` and `cpha` are captured at that edge. Changing them later has no effect on that transfer.
- **R2 Ignored start.** `start` while `busy`=1 is ignored (no effect, not queued).
- **R3 Chip select.** `cs_n` goes low at the accepted edge and is low only during a transfer.
  `busy` = 1 exactly while `cs_n` = 0.
- **R4 SCLK idle.** While `cs_n` = 1, `sclk` equals the value `cpol` had one clock earlier.
- **R5 Timing.** Let E0 be the accepted edge. SCLK edge k (k = 1..2N) happens CLK_DIV*k clocks after E0.
  Odd edges are *leading* (leave the idle level), even edges are *trailing* (return to it).
- **R6 Sampling.** CPHA=0: both sides sample on the N leading edges; MOSI changes on trailing edges, and
  the MSB is on MOSI from E0. CPHA=1: MOSI changes on leading edges, both sides sample on the N trailing edges.
  Exactly N sampling edges per transfer.
- **R7 Bit order.** MSB first, on both MOSI and MISO.
- **R8 End.** (2N+1)*CLK_DIV clocks after E0, at the same edge: `cs_n` goes high, `busy` goes low,
  `done` goes high and `rx_data` holds the N bits sampled from MISO. `done` is low again one clock later.
- **R9 Back-to-back.** A new `start` may be accepted on any edge where `busy`=0, including the clock
  right after the edge where `done` rose. So `cs_n` is high for at least one clock between transfers.
- **R10 Idle MOSI.** While `cs_n` = 1, `mosi` = 0. (MOSI is only meaningful while `cs_n` = 0.)
- **R11 Reset.** At any rising edge with `rst_n`=0, including mid-transfer: `cs_n`=1, `busy`=0, `done`=0,
  `mosi`=0, `rx_data`=0, and the transfer is abandoned with no `done` pulse. After reset, `sclk` follows R4.

## Timing diagram (example N = 4; one column step = CLK_DIV clocks)

CPOL only flips the SCLK waveform. CPHA only moves the data half a SCLK period:
which edge launches the data and which edge samples it.

```
t (half-periods)      0     1     2     3     4     5     6     7     8     9
cs_n            ‾‾‾‾‾‾\_____________________________________________________/‾‾‾‾‾‾
sclk  CPOL=0    ____________/‾‾‾‾‾\_____/‾‾‾‾‾\_____/‾‾‾‾‾\_____/‾‾‾‾‾\____________
sclk  CPOL=1    ‾‾‾‾‾‾‾‾‾‾‾‾\_____/‾‾‾‾‾\_____/‾‾‾‾‾\_____/‾‾‾‾‾\_____/‾‾‾‾‾‾‾‾‾‾‾‾

mosi  CPHA=0    ------<     b3    X     b2    X     b1    X     b0    >------------
sample CPHA=0               ^           ^           ^           ^

mosi  CPHA=1    ------------<     b3    X     b2    X     b1    X     b0    >------
sample CPHA=1                     ^           ^           ^           ^

done            ____________________________________________________________/\_____   (1 clk)
```

`b3`..`b0` = bits of `tx_data`, MSB first. `^` = sampling edge (master samples MISO, slave samples MOSI).
`-` = don't care. For N = 8, the transfer lasts (2*8+1)*CLK_DIV clocks from the accepted edge to `done`.

| Mode | CPOL | CPHA | Idle SCLK | Sample on |
|---|---|---|---|---|
| 0 | 0 | 0 | low | rising (leading) |
| 1 | 0 | 1 | low | falling (trailing) |
| 2 | 1 | 0 | high | falling (leading) |
| 3 | 1 | 1 | high | rising (trailing) |

## Not in scope

Multiple slaves, `cs_n` setup/hold times other than one half-period, LSB-first, continuous
(cs_n-held) multi-word transfers, and any real-hardware timing (no I/O constraints, simulation only).
