// spi_master.sv - SPI master. Behavior is defined in docs/spec.md (R1..R11).
//
// M1 status: implements mode 0 only (CPOL=0, CPHA=0). The cpol/cpha ports
// exist so the interface is final, but they are ignored until M2.
//
// How it works:
//   * A divider counter (div_cnt) produces a "tick" every CLK_DIV clocks.
//   * Tick k = 1..2N toggles SCLK (SCLK edge k). Tick 2N+1 ends the transfer.
//   * Odd edges are leading (sample MISO in mode 0), even edges are trailing
//     (shift the next tx bit onto MOSI in mode 0).
`timescale 1ns / 1ps

module spi_master #(
    parameter int DATA_WIDTH = 8,  // N, bits per transfer (>= 2)
    parameter int CLK_DIV    = 4   // SCLK half-period in clk cycles (>= 1)
) (
    input  logic                  clk,
    input  logic                  rst_n,    // synchronous, active low (R11)
    input  logic                  cpol,     // ignored in M1 (mode 0 only)
    input  logic                  cpha,     // ignored in M1 (mode 0 only)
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
  logic [DATA_WIDTH-1:0] tx_shift;  // bits still to send; MSB is on MOSI
  logic [DATA_WIDTH-1:0] rx_shift;  // bits received so far, shifted in at LSB

  wire tick       = busy && (div_cnt == DIV_LAST);
  wire leading    = ~edge_cnt[0];  // the edge about to happen is odd-numbered

  // Mark unused-in-M1 inputs so `verilator -Wall` stays quiet (removed in M2).
  logic unused_m1;
  assign unused_m1 = cpol ^ cpha;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      // R11: abandon everything, no done pulse.
      busy     <= 1'b0;
      done     <= 1'b0;
      cs_n     <= 1'b1;
      sclk     <= 1'b0;
      mosi     <= 1'b0;
      rx_data  <= '0;
      div_cnt  <= '0;
      edge_cnt <= '0;
      tx_shift <= '0;
      rx_shift <= '0;
    end else begin
      done <= 1'b0;  // default: done is a 1-cycle pulse (R8)

      if (!busy) begin
        // R1/R2: accept start only when idle.
        if (start) begin
          busy     <= 1'b1;
          cs_n     <= 1'b0;                     // R3
          tx_shift <= tx_data;
          mosi     <= tx_data[DATA_WIDTH-1];    // R6 (CPHA=0): MSB valid from E0
          div_cnt  <= '0;
          edge_cnt <= '0;
        end
      end else begin
        // R5: one tick every CLK_DIV clocks.
        div_cnt <= tick ? '0 : div_cnt + 1'b1;

        if (tick) begin
          if (edge_cnt != EDGE_LAST) begin
            // SCLK edge number edge_cnt+1.
            sclk     <= ~sclk;
            edge_cnt <= edge_cnt + 1'b1;
            if (leading) begin
              // Mode 0 leading edge: sample MISO, MSB first (R6, R7).
              rx_shift <= {rx_shift[DATA_WIDTH-2:0], miso};
            end else begin
              // Mode 0 trailing edge: put the next bit on MOSI.
              tx_shift <= {tx_shift[DATA_WIDTH-2:0], 1'b0};
              mosi     <= tx_shift[DATA_WIDTH-2];
            end
          end else begin
            // Tick 2N+1: end of transfer (R8).
            busy    <= 1'b0;
            cs_n    <= 1'b1;
            done    <= 1'b1;
            rx_data <= rx_shift;
            mosi    <= 1'b0;                    // R10
          end
        end
      end
    end
  end

endmodule
