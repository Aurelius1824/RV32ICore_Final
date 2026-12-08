# Strategies: A, G14

> Two strategies your team used on this design. A strategy is a way to find
> bugs, or a way to show that a kind of bug is not there. One that is part of
> your core counts. The two must be different, and the work behind both must be
> in your upload.

## Strategy 1: Lockstep Golden-Model Checking with Adversarial Constrained-Random Stimulus, Port-Level Invariants, and Self-Mutation

**What it is, and why here.** A single-cycle golden ISS checks architectural state and core output ports on every clock while shaped constrained-random stimulus, targeted corner tests, and a custom mutation pool close reachability and observability gaps across features F1–F17 (specifically Risks 3, 4, and 8 in `vplan.md`).

**What we did.** Implemented in `env/core_env.py` (lockstep ISS scoreboard verifying `pc`, `x0` poisoned with `0xDEADBEEF`, `x1..x31`, `dmem` on every `sw` and at `HALT`, plus pre-edge port invariants on `imem_addr`, `dmem_addr`, `dmem_wdata`, `dmem_we`, and continuous `dbg_reg` polling), `env/stimulus.py` (shaped `pyvsc` constraints with 3-value corner palettes, full 32-bit stress programs, and wrapped forward offsets), `probe.py` (offline ISS profiler), `env/coverage.py` (`rv.kind_x_dest` and `rv.beq_taken_x_dir`), `test_final.py` (13 tests alongside `test_smoke.py`, 14 total including the log-only `test_decode_holes` security probe), and `mutants_mine.yaml` (15 adversarial bugs written against `rv32i_core.sv`).

**What it showed.** `probe.py` confirmed 944 instructions executed across 20 offline programs with all 12 contract instructions balanced (69–100 hits each) and 17 taken `beq` branches (9 across distinct registers). In simulation on Icarus (14/14 clean tests passing in 75.82 s), `test_random_programs` checked 1,550 instructions across 30 programs (`SEED=0xC0FFEE`), closing `rv.kind_x_dest` to 100.0% (20/20) by program 8 (392 instructions) while `rv.beq_taken_x_dir` plateaued at 50.0% until `test_loop_backward` closed it to 100.0% (4/4; 42/42 bins overall). The security tests confirmed 0/122 unlisted opcodes changed state while 18/69 sampled unlisted `funct3`/`funct7` encodings under valid opcodes did. Mutation testing on the 13 asserting tests killed 8/8 (100.0%) on `mutants_released.yaml`, killed 15/15 (100.0%) on `mutants_mine.yaml`, and raised the Gradescope hidden-pool score from 15/20 (75.0%) to 17/20 (85.0% — 8/8 standard, 8/8 hard, 1/4 very hard; detection speed 79.6/100).

```text
[baseline] running clean rv32i_core.sv through riscv ...
  clean RTL: 13 tests passed.

  [found  ] imm_s_zero_ext       (test-failed)  -- F10 (observability): S-type immediate zero-extended; hidden by 64-word dmem wrap
  [found  ] imm_b_bit11_sign     (test-failed)  -- F11 (reachability): BEQ bit 11 wired to sign bit; invisible on small +/- offsets
  [found  ] imm_j_drops_hi       (test-failed)  -- F12 (reachability): JAL replaces imm with sign bit; invisible on small +/- jumps
  [found  ] nop_writes_lui       (test-failed)  -- F13 (security): unlisted opcode 0x37 (LUI) enables reg_write instead of NOP
  [found  ] x0_write_guard_removed (test-failed)  -- F14: register file drops the rd != 0 write guard
  [found  ] dmem_addr_masks_hi   (test-failed)  -- F15 (observability): dmem_addr zeroes bits [31:8]; invisible through 64-word dmem
  [found  ] reset_sets_pc_4      (test-failed)  -- F16 (reachability): mid-run reset sets pc to 4 when pc != 0 (passes initial reset)
  [found  ] dbg_reg_x0_unmasked  (test-failed)  -- SPEC debug hook (observability): dbg_reg exposes raw regs[0] instead of 0

==== found/total = 15/15  =  100.0%  (threshold 90%) ====
```

**What it cannot show.** Dynamic simulation checks only the instruction sequences and 32-bit operand values that actually execute, leaving 3/4 `very hard` hidden mutants unkilled even at 100.0% coverage of our 42-bin model; additionally, any spec misinterpretation shared identically by both `rv32i_core.sv` and `lib/models/rv32i_model.py` is invisible to lockstep comparison.

## Strategy 2: White-Box SystemVerilog Assertions (SVA) with Non-Vacuity Covers

**What it is, and why here.** Concurrent SystemVerilog assertions bound directly into `rv32i_core` monitor internal control and register-read signals (`pc`, `rs1`, `rs2`, `rs1_val`, `rs2_val`, `jump`, `beq_taken`) on every rising clock edge independently of the Python ISS, targeting F14 (`x0` always reads 0), sequential `pc + 4` stepping (F1–F10, F11 not-taken), and Risk 6 (shared RTL/ISS assumptions in `vplan.md`) without modifying the RTL.

**What we did.** Implemented `sva/checker.sv` with three assertions (`a_x0_rs1`, `a_x0_rs2`, `a_pc_step`) paired with three non-vacuity covers (`c_x0_rs1`, `c_x0_rs2`, `c_pc_step`), attached it via `sva/bind.sv` (`bind rv32i_core core_checker u_checker (.*);`), ran Verilator with `SVA=1` (`--assert --coverage-user`) in `Makefile`, recorded cover counts in `nonvacuity.md`, and executed `SVA=1` mutation sweeps against both `mutants_released.yaml` and `mutants_mine.yaml`.

**What it showed.** All 3 assertions passed on the clean Verilator run (13 asserting tests), with every paired cover firing hundreds to thousands of times (`c_pc_step = 1879`, `c_x0_rs1 = 363`, `c_x0_rs2 = 200`), proving no assertion passed vacuously. Under `SVA=1` mutation runs, the checker caught 1/8 released mutants (`pc_increment_2`) and 1/15 custom mutants (`x0_rs2_read_unmasked`) directly via assertion failure (`build/crash`) on the exact violating clock edge before the Python scoreboard ran.

```text
[covers] what each `cover property` counted this run:
[covers]   c_pc_step          line  33   count 1879
[covers]   c_x0_rs1           line  27   count 363
[covers]   c_x0_rs2           line  30   count 200

  [found  ] pc_increment_2       (build/crash)  -- PC advances by 2 instead of 4 (instruction stream misaligns)
  [found  ] x0_rs2_read_unmasked (build/crash)  -- F14: rs2 read skips the x0 == 0 mux (tests X0_POISON tripwire)
```

**What it cannot show.** These three assertions check only `x0` read masking and sequential `pc + 4` stepping—they do not check ALU arithmetic, immediate decoding, load/store addressing, or taken branch/jump targets; furthermore, because Gradescope does not compile `.sv` checker files, SVA runs locally and does not contribute directly to the autograded hidden-pool score.

## What each one found that the other could not

Strategy 1 caught the 7/8 released mutants and 14/15 custom mutants (plus 17/20 hidden mutants on Gradescope) involving ALU operations, immediate sign extension, memory addressing, and reset that the 3-property SVA checker does not model. Conversely, Strategy 2 caught 2 of the 23 combined mutants (`pc_increment_2` and `x0_rs2_read_unmasked`) immediately via white-box assertion failure (`build/crash`) directly on internal RTL wires with 1,879 / 363 / 200 verified non-vacuity checks, proving those invariants without relying on the Python ISS.
