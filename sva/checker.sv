// sva/checker.sv -- rules from SPEC.md, watched on every clock. The RTL is not edited.

module core_checker (
    input logic        clk,
    input logic        rst_n,
    input logic [31:0] pc,
    input logic [31:0] rs1_val,
    input logic [31:0] rs2_val,
    input logic [4:0]  rs1,
    input logic [4:0]  rs2,
    input logic        jump,
    input logic        beq_taken
);

    // "x0 always reads 0."                           (SPEC.md, Register model)
    a_x0_rs1: assert property (@(posedge clk) disable iff (!rst_n)
        (rs1 == 5'd0) |-> (rs1_val == 32'd0));

    a_x0_rs2: assert property (@(posedge clk) disable iff (!rst_n)
        (rs2 == 5'd0) |-> (rs2_val == 32'd0));

    // No jump and no taken branch: the next pc is this pc plus 4.
    a_pc_step: assert property (@(posedge clk) disable iff (!rst_n)
        (!jump && !beq_taken) |=> (pc == $past(pc) + 32'd4));

    // Every assert needs a cover: was its "if" part ever true?
    c_x0_rs1: cover property (@(posedge clk)
        rst_n && rs1 == 5'd0);

    c_x0_rs2: cover property (@(posedge clk)
        rst_n && rs2 == 5'd0);

    c_pc_step: cover property (@(posedge clk)
        rst_n && !jump && !beq_taken);

endmodule