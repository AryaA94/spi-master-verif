// smoke.sv - M0 toolchain check only. NOT part of the SPI design.
// A one-register pipeline stage: q follows d one clock later.
// Exists so the cocotb + Verilator + CI path can be proven before M1.
`timescale 1ns / 1ps

module smoke #(
    parameter int WIDTH = 8
) (
    input  logic             clk,
    input  logic             rst_n,  // active-low, synchronous
    input  logic [WIDTH-1:0] d,
    output logic [WIDTH-1:0] q
);

  always_ff @(posedge clk) begin
    if (!rst_n) q <= '0;
    else        q <= d;
  end

endmodule
