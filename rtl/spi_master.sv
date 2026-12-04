// spi_master.sv - SPI master. Behavior is defined in docs/spec.md (R1..R11).
//
// All four SPI modes, selected at runtime by cpol/cpha (captured at start).
//
// How it works:
//   * A divider counter (div_cnt) produces a "tick" every CLK_DIV clocks.
//   * Tick k = 1..2N toggles SCLK (SCLK edge k). Tick 2N+1 ends the transfer.
//   * Odd edges are leading (SCLK leaves cpol), even edges are trailing.
//   * Each edge is either a SAMPLE edge (shift MISO into rx_shift) or a
//     LAUNCH edge (put the next tx bit on MOSI):
//       CPHA=0: sample on leading, launch on trailing (MSB already out at start)
//       CPHA=1: launch on leading, sample on trailing
//
// Mutation testing (M6): `ifdef MUT_* blocks insert one deliberate bug each.
// They are OFF in every normal build; scripts/mutation_run.py turns them on
// one at a time to prove the testbench catches each bug. See docs/mutations.md.
`timescale 1ns / 1ps

module spi_master #(
    parameter int DATA_WIDTH = 8,  // N, bits per transfer (>= 2)
    parameter int CLK_DIV    = 4   // SCLK half-period in clk cycles (>= 1)
) (
    input  logic                  clk,
    input  logic                  rst_n,    // synchronous, active low (R11)
    input  logic                  cpol,     // SCLK idle level
    input  logic                  cpha,     // 0: sample leading, 1: sample trailing
    input  logic                  start,
    input  logic [DATA_WIDTH-1:0] tx_data,
    output logic [DATA_WIDTH-1:0] rx_data,
    output logic                  busy,
    output logic                  done,
    output logic                  cs_n,
    output logic                  sclk,
    output logic                  mosi,
    input  logic                  miso
);

  // ---- sizes ---------------------------------------------------------------
  localparam int NUM_EDGES = 2 * DATA_WIDTH;                     // SCLK edges per transfer
  localparam int DIV_W     = (CLK_DIV > 1) ? $clog2(CLK_DIV) : 1;
  localparam int EDGE_W    = $clog2(NUM_EDGES + 1);              // holds 0..2N

`ifdef MUT_DIV_OFF
  localparam logic [DIV_W:0]    DIV_LAST  = (DIV_W+1)'(CLK_DIV);        // BUG: half-period CLK_DIV+1
`else
  localparam logic [DIV_W-1:0]  DIV_LAST  = DIV_W'(CLK_DIV - 1);
`endif
`ifdef MUT_BIT_COUNT
  localparam logic [EDGE_W-1:0] EDGE_LAST = EDGE_W'(NUM_EDGES - 2);    // BUG: one bit short
`else
  localparam logic [EDGE_W-1:0] EDGE_LAST = EDGE_W'(NUM_EDGES);
`endif

  // ---- state ---------------------------------------------------------------
`ifdef MUT_DIV_OFF
  logic [DIV_W:0]        div_cnt;
`else
  logic [DIV_W-1:0]      div_cnt;   // counts clk cycles within a half-period
`endif
  logic [EDGE_W-1:0]     edge_cnt;  // SCLK edges already made in this transfer
  logic [DATA_WIDTH-1:0] tx_shift;  // next bit to launch is the MSB
  logic [DATA_WIDTH-1:0] rx_shift;  // bits received so far, shifted in at LSB
  logic                  cpha_q;    // cpha captured at start (R1)

  wire tick        = busy && (div_cnt == DIV_LAST);
  wire leading     = ~edge_cnt[0];     // the edge about to happen is odd-numbered
`ifdef MUT_CPHA_EDGE
  wire sample_edge = leading;          // BUG: ignores CPHA
`elsif MUT_CPHA_LIVE
  wire sample_edge = leading ^ cpha;   // BUG: live cpha input, not the captured one
`else
  wire sample_edge = leading ^ cpha_q; // CPHA=0: leading. CPHA=1: trailing.
`endif

`ifdef MUT_CS_EARLY
  // BUG: cs_n rises one clock before the end of the transfer.
  localparam logic [EDGE_W-1:0] EDGE_PRE = EDGE_W'(NUM_EDGES - 1);
  wire pre_end = (CLK_DIV == 1) ? (tick && edge_cnt == EDGE_PRE)
                                : (busy && edge_cnt == EDGE_LAST && div_cnt == DIV_LAST - 1'b1);
`endif

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      // R11: abandon everything, no done pulse. R4: sclk at idle level.
      busy     <= 1'b0;
      done     <= 1'b0;
`ifndef MUT_RESET_CS
      cs_n     <= 1'b1;
`endif                     // MUT_RESET_CS BUG: reset leaves cs_n as it was
      sclk     <= cpol;
      mosi     <= 1'b0;
      rx_data  <= '0;
      div_cnt  <= '0;
      edge_cnt <= '0;
      tx_shift <= '0;
      rx_shift <= '0;
      cpha_q   <= 1'b0;
    end else begin
`ifndef MUT_DONE_STUCK
      done <= 1'b0;  // default: done is a 1-cycle pulse (R8)
`endif               // MUT_DONE_STUCK BUG: done never clears

      if (!busy) begin
`ifdef MUT_SCLK_IDLE
        sclk <= 1'b0;  // BUG: idle level ignores cpol
`else
        sclk <= cpol;  // R4: idle level follows cpol (one clock later)
`endif
        // R1/R2: accept start only when idle.
        if (start) begin
          busy     <= 1'b1;
          cs_n     <= 1'b0;                   // R3
          cpha_q   <= cpha;                   // R1: mode fixed for this transfer
`ifdef MUT_LSB_FIRST
          mosi     <= tx_data[0];             // BUG: LSB first (tx and rx)
          tx_shift <= cpha ? tx_data : {1'b0, tx_data[DATA_WIDTH-1:1]};
`else
          mosi     <= tx_data[DATA_WIDTH-1];  // R6 CPHA=0: MSB valid from E0
          // CPHA=0 already put the MSB out, so the first launch sends bit N-2.
          // CPHA=1 launches the MSB itself on edge 1.
          tx_shift <= cpha ? tx_data : {tx_data[DATA_WIDTH-2:0], 1'b0};
`endif
          div_cnt  <= '0;
          edge_cnt <= '0;
        end
      end else begin
        // R5: one tick every CLK_DIV clocks.
        div_cnt <= tick ? '0 : div_cnt + 1'b1;
`ifdef MUT_START_BUSY
        if (start) tx_shift <= tx_data;  // BUG: start while busy reloads data
`endif
`ifdef MUT_CS_EARLY
        if (pre_end) cs_n <= 1'b1;
`endif

        if (tick) begin
          if (edge_cnt != EDGE_LAST) begin
            // SCLK edge number edge_cnt+1. sclk started at cpol, so toggling
            // gives leading/trailing edges for either polarity.
            sclk     <= ~sclk;
            edge_cnt <= edge_cnt + 1'b1;
`ifdef MUT_LSB_FIRST
            if (sample_edge) begin
              rx_shift <= {miso, rx_shift[DATA_WIDTH-1:1]};
            end else begin
              mosi     <= tx_shift[0];
              tx_shift <= {1'b0, tx_shift[DATA_WIDTH-1:1]};
            end
`else
            if (sample_edge) begin
              rx_shift <= {rx_shift[DATA_WIDTH-2:0], miso};  // MSB first (R7)
`ifdef MUT_MOSI_ON_SAMPLE
              mosi     <= tx_shift[DATA_WIDTH-1];  // BUG: MOSI also moves on sampling edges
`endif
            end else begin
              mosi     <= tx_shift[DATA_WIDTH-1];
              tx_shift <= {tx_shift[DATA_WIDTH-2:0], 1'b0};
            end
`endif
          end else begin
            // Tick 2N+1: end of transfer (R8).
            busy    <= 1'b0;
            cs_n    <= 1'b1;
            done    <= 1'b1;
            rx_data <= rx_shift;
            mosi    <= 1'b0;  // R10
            sclk    <= cpol;  // R4 (already idle unless cpol changed mid-transfer)
          end
        end
      end
    end
  end

endmodule
