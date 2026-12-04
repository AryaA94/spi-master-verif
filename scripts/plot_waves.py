#!/usr/bin/env python3
"""Draw docs/img/waves_modes.png from a real simulator VCD (M7).

The VCD comes from Verilator running the directed test `single_transfer` in
all four modes (one transfer each). Regenerate with `make wave-png`.
This script only redraws what the simulator dumped; it does not model SPI.

Usage: scripts/plot_waves.py VCD OUT.png [--clk-period-ns 10]
"""

import argparse
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SIGNALS = ["cs_n", "sclk", "mosi", "miso", "done"]
INK = "#24292f"
MUTED = "#6e7781"
ACCENT = "#0969da"  # sampling edges only


def parse_vcd(path):
    """Minimal VCD reader for 1-bit and vector signals of the top module.

    Returns (timescale_ns, {name: [(time, int_value), ...]}).
    """
    ids, waves = {}, {}
    scale_ns = 1.0
    t = 0
    with open(path) as f:
        text = f.read()
    m = re.search(r"\$timescale\s+(\d+)\s*(s|ms|us|ns|ps|fs)\s+\$end", text)
    if m:
        unit = {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1.0, "ps": 1e-3, "fs": 1e-6}[m.group(2)]
        scale_ns = int(m.group(1)) * unit
    for m in re.finditer(r"\$var\s+\w+\s+\d+\s+(\S+)\s+(\w+)", text):
        ident, name = m.groups()
        ids.setdefault(ident, name)  # first scope wins (the top level)
        waves.setdefault(name, [])
    body = text.split("$enddefinitions", 1)[1]
    for tok in body.split():
        if tok.startswith("#"):
            t = int(tok[1:])
        elif tok[0] in "01xz" and tok[1:] in ids:
            waves[ids[tok[1:]]].append((t, 1 if tok[0] == "1" else 0))
        elif tok[0] == "b":
            pending = tok[1:]
            waves["__pending__"] = pending
        elif "__pending__" in waves and tok in ids:
            bits = waves.pop("__pending__")
            val = int(bits, 2) if set(bits) <= {"0", "1"} else 0
            waves[ids[tok]].append((t, val))
    return scale_ns, waves


def value_at(wave, t):
    v = 0
    for tt, vv in wave:
        if tt > t:
            break
        v = vv
    return v


def windows(cs_wave):
    """(start, end) times where cs_n is low."""
    out, start = [], None
    for t, v in cs_wave:
        if v == 0 and start is None:
            start = t
        elif v == 1 and start is not None:
            out.append((start, t))
            start = None
    return out


def step_xy(wave, t0, t1, period):
    xs, ys = [], []
    v = value_at(wave, t0)
    xs.append(0.0)
    ys.append(v)
    for t, vv in wave:
        if t0 < t <= t1:
            x = (t - t0) / period
            xs += [x, x]
            ys += [v, vv]
            v = vv
    xs.append((t1 - t0) / period)
    ys.append(v)
    return xs, ys


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("vcd")
    ap.add_argument("out")
    ap.add_argument("--clk-period-ns", type=float, default=10.0)
    args = ap.parse_args(argv)

    scale_ns, w = parse_vcd(args.vcd)
    period = args.clk_period_ns / scale_ns  # clock period in VCD time units
    xfers = windows(w["cs_n"])
    if len(xfers) < 4:
        print(f"plot_waves: expected 4 transfers in {args.vcd}, found {len(xfers)}")
        return 1

    fig, axes = plt.subplots(4, 1, figsize=(11, 13), facecolor="white")
    for ax, (start, end) in zip(axes, xfers[:4]):
        pad = 2 * period
        t0, t1 = start - pad, end + pad
        cpol, cpha = value_at(w["cpol"], start), value_at(w["cpha"], start)
        tx, rx = value_at(w["tx_data"], start), value_at(w["rx_data"], end)
        n = len(SIGNALS)
        for i, name in enumerate(SIGNALS):
            base = (n - 1 - i) * 1.6
            xs, ys = step_xy(w[name], t0, t1, period)
            ax.plot([x - pad / period for x in xs], [base + y for y in ys],
                    color=INK, linewidth=1.6, solid_joinstyle="miter")
            ax.text(-pad / period - 0.6, base + 0.5, name, ha="right", va="center",
                    fontsize=10, color=INK, family="monospace")
        # Sampling edges: leading edges if CPHA=0, trailing if CPHA=1.
        lvl = cpol
        for t, v in w["sclk"]:
            if start < t < end and v != lvl:
                leading = v != cpol
                if leading == (cpha == 0):
                    ax.axvline((t - start) / period, color=ACCENT, linewidth=0.9,
                               linestyle=(0, (3, 3)))
                lvl = v
        ax.set_title(f"Mode {2 * cpol + cpha}  (CPOL={cpol}, CPHA={cpha})   "
                     f"tx_data=0x{tx:02X} on MOSI, slave sends 0x4D, rx_data=0x{rx:02X}",
                     loc="left", fontsize=11, color=INK)
        ax.set_yticks([])
        ax.set_ylim(-0.4, (n - 1) * 1.6 + 1.4)
        ax.set_xlim(-pad / period - 0.2, (end - start + pad) / period + 0.2)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(MUTED)
        ax.tick_params(axis="x", colors=MUTED, labelsize=9)
    axes[-1].set_xlabel("system clock cycles from cs_n falling edge", color=MUTED)
    fig.suptitle("SPI master, all four modes - Verilator 5.020 simulation, DATA_WIDTH=8, "
                 "CLK_DIV=2\nDashed blue lines = sampling edges. Drawn from the simulator's "
                 "VCD by scripts/plot_waves.py", fontsize=11, color=INK, x=0.02, ha="left")
    fig.tight_layout(rect=(0.03, 0, 1, 0.955))
    fig.savefig(args.out, dpi=110)
    print(f"plot_waves: wrote {args.out} ({len(xfers)} transfers in VCD, plotted 4)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
