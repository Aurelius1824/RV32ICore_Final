# Verification plan — RV32I capstone core (Track A, `capstone/riscv`)

**Author:** Christian (Team G14; drafted with AI assistance — see `CONTRIBUTIONS.md`)  
**Spec version:** `SPEC.md` as shipped with the Final Project packet  
**Date:** 2026-12-10

> A vplan is an argument that "done" is definable before you write tests. Every
> row here should be something you could defend in a signoff meeting. Rows you
> cannot defend are the honest content of the Risk section, not omissions.

## 1. Scope

**In scope:** The 12-instruction contract in `SPEC.md` (`add`, `sub`, `and`, `or`, `xor`, `addi`, `andi`, `ori`, `lw`, `sw`, `beq`, `jal`); `x0` hardwired-zero read and write-ignore behavior; the word-addressed memory index rule `(addr >> 2) mod 64`; synchronous active-low reset of `pc` to `0` without resetting the register file; the core's combinational debug read hook (`dbg_sel`/`dbg_reg`); and the spec's claim that any encoding outside the 12 contract rows decodes to a NOP. Dynamic checks compare the DUT against the golden ISS (`lib/models/rv32i_model.py`) after every instruction on `pc`, `x0..x31`, the target `dmem` word on every store, all 64 `dmem` words at `HALT`, and the core's combinational ports (`imem_addr`, `dmem_addr`, `dmem_wdata`, `dmem_we`, `dbg_reg`). White-box SVA checks (`sva/checker.sv`, bound via `sva/bind.sv`) run under Verilator (`SVA=1`), and static lint (`verilator --lint-only -Wall`) runs with `lint_waivers.vlt`.

**Out of scope:** Timing and performance; synthesis and gate-level simulation; Verilator-only behavior on uninitialized registers (`SPEC.md` notes unwritten registers read `X` on Icarus and `0` on Verilator; functional runs target Icarus, while SVA and lint run on Verilator); byte and halfword memory accesses (explicitly excluded by `SPEC.md`); the trusted harness files `rv32i_top.sv`, `rv32i_imem.sv`, and `rv32i_dmem.sv` (never mutated); formal proof.

**Assumptions about the environment:** 10 ns clock; `CoreEnv.load()` holds `rst_n` low while instruction memory is filled with no-ops, then loads `imem`, `dmem`, and all 32 registers via back door and initializes the golden `RV32I` ISS to the identical starting state; raw storage `regs[0]` is poisoned with `0xDEADBEEF` (`X0_POISON`) and checked every cycle so both illegal writes to `x0` and unmasked `x0` reads fail immediately; every program terminates at `HALT` (`BEQ x0, x0, 0`); constrained-random runs default to `SEED = 0xC0FFEE` (overridable via `SEED`); the ISS is the executable reference for the 12 contract rows while remaining a checked risk (Risk 6).

## 2. Feature list

One row per behavior required by `SPEC.md`. Every row cites its spec section and traces to built tests, coverage, or assertions that pass on the clean core.

| ID | Feature | Req (SPEC.md) | Priority | How it is verified |
|----|---------|---------------|----------|--------------------|
| F1 | add: rd = rs1 + rs2 | Contract table | H | test_smoke, test_first_program, test_random_programs, test_loop_backward, test_alu_and_imm_corners, test_all_regs_and_x0; rv.kind_x_dest; SVA a_pc_step |
| F2 | sub: rd = rs1 - rs2 | Contract table | H | test_smoke, test_random_programs, test_alu_and_imm_corners, test_all_regs_and_x0; rv.kind_x_dest; SVA a_pc_step |
| F3 | and: rd = rs1 & rs2 | Contract table | H | test_smoke, test_random_programs, test_alu_and_imm_corners, test_all_regs_and_x0; rv.kind_x_dest; SVA a_pc_step |
| F4 | or: rd = rs1 \| rs2 | Contract table | H | test_smoke, test_random_programs, test_alu_and_imm_corners, test_all_regs_and_x0; rv.kind_x_dest; SVA a_pc_step |
| F5 | xor: rd = rs1 ^ rs2 | Contract table | H | test_smoke, test_random_programs, test_alu_and_imm_corners, test_all_regs_and_x0; rv.kind_x_dest; SVA a_pc_step |
| F6 | addi: rd = rs1 + sext(imm) | Contract table, "Immediates are sign-extended" | H | test_smoke, test_first_program, test_random_programs, test_loop_backward, test_alu_and_imm_corners, test_all_regs_and_x0; rv.kind_x_dest; SVA a_pc_step |
| F7 | andi: rd = rs1 & sext(imm) | Contract table, "Immediates are sign-extended" | H | test_smoke, test_random_programs, test_alu_and_imm_corners, test_all_regs_and_x0; rv.kind_x_dest; SVA a_pc_step |
| F8 | ori: rd = rs1 \| sext(imm) | Contract table, "Immediates are sign-extended" | H | test_smoke, test_random_programs, test_alu_and_imm_corners, test_all_regs_and_x0; rv.kind_x_dest; SVA a_pc_step |
| F9 | lw: rd = DMEM[rs1 + sext(imm)] | Contract table, Security properties (effective address) | H | test_smoke, test_first_program, test_random_programs, test_store_offsets, test_all_regs_and_x0; pre-edge dmem_addr check in CoreEnv; rv.kind_x_dest; SVA a_pc_step |
| F10 | sw: DMEM[rs1 + sext(imm)] = rs2 | Contract table, Security properties (effective address) | H | test_smoke, test_first_program, test_random_programs, test_store_offsets, test_all_regs_and_x0; pre-edge dmem_addr/dmem_wdata/dmem_we checks, per-store word check, and full 64-word dmem check at HALT; rv.kind; SVA a_pc_step |
| F11 | beq: if rs1 == rs2, pc += sext(imm); else pc += 4 | Contract table | H | test_smoke, test_random_programs, test_loop_backward, test_large_offsets, test_beq_operands, test_all_regs_and_x0; rv.beq_taken_x_dir; SVA a_pc_step (not-taken) |
| F12 | jal: rd = pc + 4, then pc += sext(imm) | Contract table, Security properties (jal link) | H | test_smoke, test_random_programs, test_jal_backward, test_large_offsets, test_all_regs_and_x0; rv.kind_x_dest |
| F13 | Any other encoding decodes to a NOP | "Everything else decodes to a NOP" | H | test_outside_the_table (all 122 unlisted opcodes asserted as NOPs); test_decode_holes (69 unlisted funct3/funct7 encodings under valid opcodes, measures and logs only: 18/69 changed state); static Verilator lint flags unused funct7[6,4:0] (see Risk 4) |
| F14 | x0 always reads 0 and ignores writes | Register model, Security properties | H | test_random_programs, test_all_regs_and_x0, test_debug_port; X0_POISON (0xDEADBEEF) checked every cycle in CoreEnv; rv.kind_x_dest (x0 bins); SVA a_x0_rs1, a_x0_rs2 |
| F15 | Memory index = (addr >> 2) mod 64; high bits ignored | Memory map | M | test_random_programs (wrapped offsets), test_large_offsets, test_store_offsets; pre-edge dmem_addr and imem_addr checks in CoreEnv; lint_waivers.vlt |
| F16 | Synchronous active-low reset returns pc to 0; register file is not reset | Reset | M | CoreEnv.load() (initial reset); test_reset_midrun and periodic pulse_reset() in test_random_programs (mid-run reset at HALT; see Risk 2) |
| F17 | Debug observability hook dbg_sel/dbg_reg reads 0 for x0 and regs[dbg_sel] otherwise | Observability hooks (harness) | M | test_debug_port (full 0..31 sweep with poisoned x0); continuous dbg_sel = checked % 32 polling in CoreEnv.check() |

## 3. Coverage model

**Status: built and closed at 100.0% (42/42 total bins).** Implemented with `cocotb-coverage` in `env/coverage.py` and attached via `env.watch = sample`. `test_random_programs` writes per-program convergence to `curve.csv`, and final bin counts are exported to `coverage.yml`. `closure.md` records the convergence curve, ignore-bin justifications, and what 100% of this model does not establish.

| ID | Coverpoint | Bins | Why these bins |
|----|------------|------|----------------|
| C1 | rv.kind | The 12 contract instructions (add, sub, and, or, xor, addi, andi, ori, lw, sw, beq, jal) | Confirms every row of the contract table executes (F1–F12) |
| C2 | rv.dest | x0 (rd == 0), other (rd != 0) | Tracks writes aimed at hardwired-zero x0 vs. general registers (F14) |
| C3 | rv.beq_taken | taken, not taken | Both branch outcomes must execute (F11) |
| C4 | rv.beq_dir | backward (word[31] == 1), forward (word[31] == 0) | Separates forward-only random branches from backward loop branches (F11) |

**Crosses**

| ID | Cross | Active Bins | The interaction it is aimed at |
|----|-------|------------:|--------------------------------|
| X1 | rv.kind_x_dest (rv.kind × rv.dest) | 20 | Every writing instruction targets both x0 and a non-x0 destination (F1–F9, F12, F14; e.g., mutant x0_write_guard_removed) |
| X2 | rv.beq_taken_x_dir (rv.beq_taken × rv.beq_dir) | 4 | Covers both backward branch outcomes (taken/backward, not taken/backward) that forward-only constrained random cannot reach (F11) |

**Illegal / ignore bins:**
- `rv.kind_x_dest` ignores `(sw, x0)`, `(sw, other)`, `(beq, x0)`, and `(beq, other)` (4 bins). **Authority:** `SPEC.md` contract table (`Type` column) — S-type (`sw`) and B-type (`beq`) instructions have no `rd` field; instruction bits `[11:7]` carry immediate bits instead.
- `sample()` also skips `HALT` (`BEQ x0, x0, 0`) and out-of-contract encodings so the halt sentinel does not artificially inflate `beq` coverage. No bin is excluded merely because it is difficult to hit.

## 4. Test matrix

Every `@cocotb.test()` in the upload (14 tests total across `test_smoke.py` and `test_final.py`) maps to at least one feature ID from Section 2, and every feature maps to at least one built test.

| Test | Features | Kind | Pass criterion |
|------|----------|------|----------------|
| test_smoke | F1–F12 | directed | Shipped bring-up program (`test_smoke.py`); final architectural registers and data word match the ISS |
| test_first_program | F1, F6, F9, F10 | directed | 4-instruction `addi`/`add`/`sw`/`lw` sequence (8 cycles) matches ISS and port invariants on every cycle and `dmem` at `HALT` |
| test_random_programs | F1–F12, F14, F15, F16, F17 | random | 30 `pyvsc` programs (`SEED=0xC0FFEE`, 1,550 instructions checked, pools `{4, 8, 32}`, mixed 3-value corner palettes and full 32-bit random state, wrapped offsets, mid-run `pulse_reset()` every 10th program); every instruction, port, and `dmem` matches the ISS; writes `curve.csv` |
| test_loop_backward | F1, F6, F11 | directed | 4-word backward `beq` loop exercises both `taken/backward` and `not taken/backward`, matches ISS each step, and ends at `HALT` |
| test_jal_backward | F12 | directed | Backward `JAL(3, -4)` sequence verifies negative J-immediate decoding via subsequent link register (`x2 = 0x08`) and matches ISS to `HALT` |
| test_large_offsets | F11, F12, F15 | directed | Isolates high immediate bits `6..12` of `beq` and `6..20` of `jal` (using 64-word `imem` wrapping) while checking full 32-bit `pc` every cycle |
| test_reset_midrun | F16 | directed | Pulses `rst_n` at `HALT` after `x1 = 5`, verifies `pc == 0` with registers intact, reruns, and asserts `x1 == 10` |
| test_beq_operands | F11 | directed | Sweeps all 32 bit positions `0..31` for single-bit `beq` mismatches (both polarities) plus equal distinct registers; verifies `pc` every step |
| test_store_offsets | F9, F10, F15 | directed | Negative, boundary (`-2048`, `+2044`), and high-bit aliased `sw`/`lw` offsets with `rs2 >= 5` to catch S-type/I-type decode mix-ups and upper `dmem_addr` bugs |
| test_debug_port | F14, F17 | directed | Sweeps `dbg_sel = 0..31` with poisoned `regs[0]` and unique fingerprints in `x1..x31`; asserts `dbg_reg == 0` for `x0` and exact register values for `x1..x31` |
| test_alu_and_imm_corners | F1–F8 | directed | Bitwise truth tables, signed overflow/borrow, negative/positive I-immediates (`-2048`, `-1`, `1024`, `2047`), and walking-1 carry/borrow across all 32 bit lanes |
| test_all_regs_and_x0 | F1–F12, F14 | directed | Unique fingerprints across all 31 registers (read and write sweeps), every writing op aimed at `x0`, `sw` storing `x0`, and `beq` comparing `x0` against a zero register |
| test_outside_the_table | F13 | directed | All 122 unlisted 7-bit opcodes tested with active non-zero `rd`/`rs1`/`rs2`/`imm` fields and equal `x1 == x2`; registers, `dmem`, `dmem_we`, and `pc + 4` confirm pure NOP behavior |
| test_decode_holes | F13 | directed | Probes 69 unlisted `funct3`/`funct7` combinations under valid table opcodes with `check=False`; logs `18/69` encodings that changed architectural state without asserting so the clean baseline stays green |

**Supporting verification artifacts (built):**
- `probe.py`: Offline ISS stimulus profiler (20 programs, seed 1: 944 instructions executed, all 12 contract instructions balanced 69–100 hits, 17 taken `beq` branches with 9 across distinct registers).
- `sva/checker.sv` + `sva/bind.sv` (`SVA=1` under Verilator): 3 white-box assertions (`a_x0_rs1`, `a_x0_rs2`, `a_pc_step`) paired with 3 non-vacuity covers (`c_x0_rs1 = 363`, `c_x0_rs2 = 200`, `c_pc_step = 1879` in `nonvacuity.md`).
- `lint_waivers.vlt` + `lint.log`: Verilator `-Wall` static lint (2 memory-wrap warnings waived per `SPEC.md`; 2 unwaived findings in `rv32i_core.sv` reported).
- `mutants_mine.yaml`: 15 custom adversarial mutants covering F1–F17 and core output ports (15/15 killed).

## 5. Risk and spec ambiguity

| # | Ambiguity or risk | Where in SPEC.md | How we resolved it | Residual |
|---|-------------------|------------------|--------------------|----------|
| 1 | The register file has no reset: unwritten registers read X on Icarus and 0 on Verilator | Reset | Mitigated in `CoreEnv.load()` by initializing all 32 registers; `regs[0]` is poisoned with `0xDEADBEEF` and `CoreEnv._read_int()` asserts `is_resolvable` on every read | Reading an uninitialized register without back-door preload is untested |
| 2 | While `rst_n` is low, `rv32i_core.sv` still executes the word at `pc`; `SPEC.md` only specifies `pc <= 0` | Reset | Mitigated by loading no-ops into `imem` during initial reset and calling `pulse_reset()` only while sitting at `HALT` | Behavior of asserting `rst_n` mid-cycle during an active store or register write is unspecified and untested |
| 3 | Memories wrap via `(addr >> 2) mod 64`, which can mask upper-bit bugs in `dmem_addr` and `imem_addr` | Memory map | Mitigated by checking full 32-bit `imem_addr`, `dmem_addr`, `dmem_wdata`, and `dmem_we` directly on `rv32i_core` ports pre-edge (`CoreEnv._check_outputs()`), and by using wrap intentionally in `test_large_offsets` and `test_store_offsets` | Trusted harness memories ignore `addr[31:8,1:0]` by design (waived in `lint_waivers.vlt`) |
| 4 | `SPEC.md` states "Everything else decodes to a NOP", but `rv32i_core.sv` never checks `funct7[6,4:0]` (flagged unwaived by Verilator lint at line 54) and uses default branches in `funct3` cases under valid opcodes | Contract table, "Everything else decodes to a NOP" | `test_outside_the_table` asserts pure NOP behavior on all 122 unlisted opcodes (0/122 changed state); `test_decode_holes` runs a 69-word sample of unlisted `funct3`/`funct7` encodings with `check=False` and logs 18/69 changing architectural state without asserting (asserting would fail the clean baseline on Gradescope) | Unlisted `funct3`/`funct7` combinations under valid opcodes violate the spec's NOP claim on clean RTL and remain an open defect for sign-off; only 69 encodings were sampled, not all 2^32 words |
| 5 | Dead control signal `mem_read` flagged by Verilator lint (`rv32i_core.sv:75`) | Control decode | Left unwaived in `lint.log` and documented as benign dead logic because `rv32i_dmem` uses asynchronous reads and `wb_sel` selects `dmem_rdata` | Cannot be removed because the DUT is frozen |
| 6 | Lockstep checking against `rv32i_model.py` cannot detect a spec misreading shared identically by both RTL and ISS | Golden ISS | Partially mitigated by independent white-box SVA assertions (`sva/checker.sv`) derived directly from `SPEC.md` | SVA covers only `x0` read masking and sequential `pc + 4` stepping; ALU and immediate decode rely on the ISS |
| 7 | Word accesses must be aligned, but constrained-random `rs1 + imm` is not forced to a multiple of 4 | Memory map | Both RTL and ISS drop bits `[1:0]` in memory indexing while `CoreEnv._check_outputs()` checks exact 32-bit `dmem_addr == rs1 + sext(imm)` | Misaligned `pc` fetches (`pc[1:0] != 0`) and strict alignment error handling are not tested |
| 8 | Functional coverage model (`env/coverage.py`) covers 42 instruction/dest/`beq` bins and does not bin operand values, immediate ranges, or memory addresses | Coverage model | Mitigated by walking-bit, corner-immediate, offset, and adversarial CRV tests plus custom mutation testing (`15/15`) | 100% coverage of this 42-bin model did not prevent 3/4 `very hard` hidden mutants from surviving (17/20 on Gradescope) |
| 9 | Gradescope does not compile `.sv` checker files and enforces a 180 s per-run / 38 min total budget | Course packet | SVA evidence is delivered via `strategies.md` and `nonvacuity.md`; clean Icarus runtime across all 14 tests is `75.82 s`, safely under the 90 s half-limit target | SVA assertions do not execute inside the hidden-pool autograder |

## 6. Closure criteria

- **Functional coverage:** **100%** of the built model in Section 3 (`42/42` bins: `rv.kind_x_dest` = `20/20`, `rv.beq_taken_x_dir` = `4/4`), with all ignore bins defended in `closure.md`. **Reached: 100.0% (42/42 bins).**
- **Mutation score:**
  - Released pool (`mutants_released.yaml`): target **8/8 (100%)** — **Reached: 8/8 (100.0%)** on Icarus and Verilator (`SVA=1`).
  - Custom pool (`mutants_mine.yaml`): target **>= 90%** — **Reached: 15/15 (100.0%)** on Icarus and Verilator (`SVA=1`).
  - Gradescope hidden pool: target **>= 85% (full-credit threshold)** — **Reached: 17/20 (85.0%)** (standard `8/8`, hard `8/8`, very hard `1/4`; detection speed `79.6/100`).
- **SVA non-vacuity:** Every `assert property` in `sva/checker.sv` passes on clean RTL with its paired `cover property` firing `> 0` times. **Reached: 3/3 assertions passing (`c_pc_step = 1879`, `c_x0_rs1 = 363`, `c_x0_rs2 = 200` in `nonvacuity.md`).**
- **Lint:** Zero unwaived unexpected warnings after documenting real RTL defects and spec-justified waivers in `lint_waivers.vlt` and `lint.log`. **Reached: 2/4 waived (`imem`/`dmem` address bits), 2/4 open findings in `rv32i_core.sv` (`funct7[6,4:0]`, `mem_read`).**
- **Clean runtime:** Full suite passes on clean RTL in **< 90 s** (half of Track A's 180 s per-run cap). **Reached: `75.82 s` across 14/14 passing tests.**

This plan does not verify timing, synthesis, gate-level netlists, or Verilator behavior on uninitialized registers; byte or halfword memory operations; misaligned instruction fetches (`pc[1:0] != 0`) or strict alignment fault behavior; what the core does on a reset edge while executing an active store or register-writing instruction; exhaustive coverage of all 2^32 instruction encodings or all 32-bit operand pairs; full enumeration of unlisted `funct3`/`funct7` decode holes under the 6 valid opcodes beyond the 69-encoding sample measured in `test_decode_holes`, static lint, and RTL review; or spec discrepancies shared identically by both `rv32i_core.sv` and `lib/models/rv32i_model.py` outside the three white-box SVA properties. Reaching 100% functional coverage on a 42-bin model proves only that the modeled bins executed—not that every corner bug was triggered or observed—as demonstrated by the 3 surviving `very hard` hidden-pool mutants.
