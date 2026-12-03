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

  localparam logic [DIV_W-1:0]  DIV_LAST  = DIV_W'(CLK_DIV - 1);
  localparam logic [EDGE_W-1:0] EDGE_LAST = EDGE_W'(NUM_EDGES);

  // ---- state ---------------------------------------------------------------
  logic [DIV_W-1:0]      div_cnt;   // counts clk cycles within a half-period
  logic [EDGE_W-1:0]     edge_cnt;  // SCLK edges already made in this transfer
  logic [DATA_WIDTH-1:0] tx_shift;  // next bit to launch is the MSB
  logic [DATA_WIDTH-1:0] rx_shift;  // bits received so far, shifted in at LSB
  logic                  cpha_q;    // cpha captured at start (R1)

  wire tick        = busy && (div_cnt == DIV_LAST);
  wire leading     = ~edge_cnt[0];     // the edge about to happen is odd-numbered
  wire sample_edge = leading ^ cpha_q; // CPHA=0: leading. CPHA=1: trailing.

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      // R11: abandon everything, no done pulse. R4: sclk at idle level.
      busy     <= 1'b0;
      done     <= 1'b0;
      cs_n     <= 1'b1;
      sclk     <= cpol;
      mosi     <= 1'b0;
      rx_data  <= '0;
      div_cnt  <= '0;
      edge_cnt <= '0;
      tx_shift <= '0;
      rx_shift <= '0;
      cpha_q   <= 1'b0;
    end else begin
      done <= 1'b0;  // default: done is a 1-cycle pulse (R8)

      if (!busy) begin
        sclk <= cpol;  // R4: idle level follows cpol (one clock later)
        // R1/R2: accept start only when idle.
        if (start) begin
          busy     <= 1'b1;
          cs_n     <= 1'b0;                   // R3
          cpha_q   <= cpha;                   // R1: mode fixed for this transfer
          mosi     <= tx_data[DATA_WIDTH-1];  // R6 CPHA=0: MSB valid from E0
          // CPHA=0 already put the MSB out, so the first launch sends bit N-2.
          // CPHA=1 launches the MSB itself on edge 1.
          tx_shift <= cpha ? tx_data : {tx_data[DATA_WIDTH-2:0], 1'b0};
          div_cnt  <= '0;
          edge_cnt <= '0;
        end
      end else begin
        // R5: one tick every CLK_DIV clocks.
        div_cnt <= tick ? '0 : div_cnt + 1'b1;

        if (tick) begin
          if (edge_cnt != EDGE_LAST) begin
            // SCLK edge number edge_cnt+1. sclk started at cpol, so toggling
            // gives leading/trailing edges for either polarity.
            sclk     <= ~sclk;
            edge_cnt <= edge_cnt + 1'b1;
            if (sample_edge) begin
              rx_shift <= {rx_shift[DATA_WIDTH-2:0], miso};  // MSB first (R7)
            end else begin
              mosi     <= tx_shift[DATA_WIDTH-1];
              tx_shift <= {tx_shift[DATA_WIDTH-2:0], 1'b0};
            end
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
