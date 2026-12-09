# FINDINGS — RV32I Capstone Core (Track A) · Christian (Team G14)

> The number is the start of the argument, not the end of it. This file is
> where you say what the number means and what it does not cover.

## Score

| Pool | found | total | % | Notes |
|------|------:|------:|--:|-------|
| released (`mutants_released.yaml`, Icarus & Verilator `SVA=1`) | 8 | 8 | 100.0% | `SEED=0xC0FFEE`; under `SVA=1`, `pc_increment_2` caught immediately (`build/crash`) by `a_pc_step` |
| custom (`mutants_mine.yaml`, Icarus & Verilator `SVA=1`) | 15 | 15 | 100.0% | `SEED=0xC0FFEE`; 15 adversarial mutants across F1–F17 and core ports; under `SVA=1`, `x0_rs2_read_unmasked` caught immediately (`build/crash`) by `a_x0_rs2` |
| hidden (Gradescope, reported at grading) | 17 | 20 | 85.0% | Meets full-credit threshold; standard `8/8`, hard `8/8`, very hard `1/4`; detection speed `79.6/100` |

**Command run:**

```bash
export PYTHONPATH="$PWD/lib"

# Released pool (Icarus; default SEED=0xC0FFEE in test_final.py)
python -m craft_mutate.mutate --tb capstone/riscv --sim icarus \
  --pool capstone/riscv/mutants_released.yaml --dut-dir capstone/riscv

# Custom adversarial pool (Icarus)
python -m craft_mutate.mutate --tb capstone/riscv --sim icarus \
  --pool capstone/riscv/mutants_mine.yaml --dut-dir capstone/riscv

# Verilator + white-box SVA runs (Strategy 2)
SVA=1 python -m craft_mutate.mutate --tb capstone/riscv --sim verilator \
  --pool capstone/riscv/mutants_released.yaml --dut-dir capstone/riscv
SVA=1 python -m craft_mutate.mutate --tb capstone/riscv --sim verilator \
  --pool capstone/riscv/mutants_mine.yaml --dut-dir capstone/riscv
```

## Survivors

On the final suite (`14/14` clean tests passing in `75.82 s`), **0 mutants survive** on `mutants_released.yaml` (`8/8`) and **0 mutants survive** on `mutants_mine.yaml` (`15/15`). **3 mutants survive** on the Gradescope hidden pool (`17/20`), all in the `very hard` tier (individual mutant IDs are withheld by Gradescope until grades publish). Because we also used earlier survivors on our starter suite to drive fixes, the table separates our final open survivors from the earlier gap classes closed during development.

| Mutant | What it changes | Reachable by my stimulus? | Observable by my checks? | Why it survived |
|--------|-----------------|---------------------------|--------------------------|-----------------|
| `hidden_very_hard_1` (Gradescope, ID sealed) | Unreleased `very hard` mutation in `rv32i_core.sv` | no (likely **reachability**) | yes (if architectural/port state diverges) | Survived `14` tests (`1,550` random instructions + directed corner sweeps); likely requires a specific multi-instruction sequence, rare operand/immediate interaction, or unaligned access not produced by our stimulus |
| `hidden_very_hard_2` (Gradescope, ID sealed) | Unreleased `very hard` mutation in `rv32i_core.sv` | no (likely **reachability**) | yes (if architectural/port state diverges) | Survived 100.0% functional coverage on our 42-bin model (`rv.kind_x_dest`, `rv.beq_taken_x_dir`), confirming our coverage model does not constrain the exact corner combination needed to activate it |
| `hidden_very_hard_3` (Gradescope, ID sealed) | Unreleased `very hard` mutation in `rv32i_core.sv` | yes / no (**observability** or **reachability** / equivalent) | no (if masked by `rv32i_dmem`/`rv32i_imem` or reset-edge timing) | Either triggers only on a condition we do not assert (e.g., mid-instruction `rst_n` during an active write, unlisted `funct3`/`funct7` decode holes under valid opcodes, or `pc[1:0] != 0`) or is functionally equivalent under our checked port/architectural contract |

*Closed earlier survivors (tracked before final freeze):* Before upgrading from the Track A starter suite (`15/20` hidden), `jal_backward_wrong` survived due to a **reachability** gap (forward-only `shape_c` never generated negative `jal` offsets), and observability bugs hidden behind 64-word memory wrapping (`imm_s_zero_ext`, `dmem_addr_masks_hi`) or unpolled ports (`dbg_reg_x0_unmasked`) represented **observability** gaps in the starter `x1..x31`-only scoreboard. All 15 adversarial mutants in `mutants_mine.yaml`—built specifically to test those **reachability** and **observability** gaps—were killed (`15/15`).

## What I changed, and what it bought

| Change | Score before | Score after | Which survivors it caught |
|--------|-------------:|------------:|---------------------------|
| Built `CoreEnv`, shaped `pyvsc` CRV (`env/stimulus.py`, `probe.py`), and coverage-driven backward-branch/jump tests (`test_loop_backward`, `test_jal_backward`) | 8/8 released (smoke only) | 8/8 released; 15/20 hidden (75.0%) | Closed `rv.beq_taken_x_dir` from 50% to 100% and killed backward-`beq`/`jal` **reachability** gaps (including `jal_backward_wrong`) |
| Upgraded `env/core_env.py` scoreboard: added per-cycle `pc`, `X0_POISON = 0xDEADBEEF` tripwire on raw `regs[0]`, `is_resolvable` X/Z guard, per-store + at-halt `dmem` checks, pre-edge core port invariants (`imem_addr`, `dmem_addr`, `dmem_wdata`, `dmem_we`), and continuous `dbg_reg` polling | 15/20 hidden (75.0%) | 17/20 hidden (85.0%, full credit; std 8/8, hard 8/8, very hard 1/4) | Closed **observability** gaps across `pc`, `x0` reads/writes, upper `dmem_addr` bits masked by 64-word `dmem` wrap (`imm_s_zero_ext`, `dmem_addr_masks_hi`), and `dbg_reg` (`dbg_reg_x0_unmasked`) |
| Upgraded `env/stimulus.py` (9 32-bit corner `VALUES` in 3-value palettes + full 32-bit random state every 3rd program, `CORNER_IMMS`, wrapped offsets) and added directed corner/reset/security tests (`test_large_offsets`, `test_reset_midrun`, `test_beq_operands`, `test_store_offsets`, `test_debug_port`, `test_alu_and_imm_corners`, `test_all_regs_and_x0`, `test_outside_the_table`) | 17/20 hidden (detection speed 76.6/100) | 17/20 hidden (detection speed 79.6/100); 15/15 custom (100.0%) | Closed **reachability** gaps for high `beq`/`jal` immediate bits (`imm_b_bit11_sign`, `imm_j_drops_hi`), mid-run reset (`reset_sets_pc_4`), single-bit `beq` mismatches (`beq_low16_only`), split `sw` offsets (`sw_uses_imm_i`), and rogue unlisted opcodes (`nop_writes_lui`) |
| Bound white-box SVA checker (`sva/checker.sv`, `sva/bind.sv`) under Verilator `SVA=1` | 8/8 released, 15/15 custom (Python scoreboard only) | 8/8 released, 15/15 custom (2 caught directly via SVA `build/crash`) | Caught `pc_increment_2` (released) and `x0_rs2_read_unmasked` (custom) on the exact violating clock edge independently of the Python ISS (`c_pc_step=1879`, `c_x0_rs1=363`, `c_x0_rs2=200`) |

## Residual risk

What this suite still cannot catch, stated plainly by fault class (each tagged as **reachability** or **observability**):

1. **Out-of-contract `funct3`/`funct7` decode holes under valid opcodes (`observability` — open clean-RTL defect):** `rv32i_core.sv` ignores `funct7[6,4:0]` (flagged by Verilator lint) and falls through to default ALU/load/store/branch behaviors for unlisted `funct3` values. `test_decode_holes` measured **18/69** sampled encodings changing architectural state, but because asserting NOP behavior there would fail the clean baseline on Gradescope, mutations that alter unlisted `funct3`/`funct7` decode behavior are not asserted against.
2. **Reset asserted mid-instruction during an active register write or store (`reachability`):** Both `CoreEnv.load()` (with no-ops loaded in `imem`) and `pulse_reset()` (called only while sitting at `HALT`) avoid asserting `rst_n == 0` while `reg_write == 1` or `dmem_we == 1`. A fault where reset corrupts a register or writes stale memory during an active instruction will not be reached.
3. **Unaligned instruction fetches (`pc[1:0] != 0`) and strict data-alignment faults (`reachability` / `observability`):** All directed and random branch/jump offsets are multiples of 4, so misaligned `pc` fetches are never generated (**reachability**), and while `dmem_addr` is checked bitwise, unaligned word accesses are neither forbidden nor separately trapped because both RTL and ISS ignore `addr[1:0]` (**observability**).
4. **Rare multi-instruction interactions and unmodeled 32-bit operand/immediate pairs (`reachability`):** Our 42-bin functional coverage model does not track operand classes, immediate ranges, or store-to-load forwarding patterns across long random sequences. As demonstrated by the **3/4 surviving `very hard` hidden mutants**, subtle multi-cycle or narrow bit-pattern bugs outside our directed sweeps can still escape.
5. **Spec misinterpretations shared identically by `rv32i_core.sv` and `lib/models/rv32i_model.py` (`observability`):** Outside the 3 invariants checked independently by `sva/checker.sv` (`a_x0_rs1`, `a_x0_rs2`, `a_pc_step`), lockstep comparison cannot catch any behavior where both the RTL and the Python ISS implement the same wrong reading of `SPEC.md`.
6. **Combinational glitches, timing, and uninitialized-register reads (`observability` / `reachability`):** Cycle-accurate Icarus/Verilator simulation cannot detect sub-cycle glitches or setup/hold violations, and because `CoreEnv.load()` preloads all 32 registers via back door, reading an uninitialized register is never reached.

**If I had another day:** I would extend `env/coverage.py` with coverpoints and crosses on immediate bit classes (`imm_i`, `imm_s`, `imm_b`, `imm_j`), ALU operand corners, store-to-load address reuse, and register-dependency hazards (RAW/WAW across back-to-back instructions), and add a bounded formal proof (SymbiYosys `.sby`) proving `SPEC.md`'s four security properties (`x0` immutability, non-writeback register preservation, `jal` link `pc + 4`, and `lw`/`sw` effective address) across all $2^{32}$ inputs simultaneously—directly attacking the remaining `very hard` **reachability** blind spots that random sampling missed.