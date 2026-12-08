# Coverage closure — RV32I Core (`rv32i_core.sv`) · Christian (Team G14)

> Coverage is a measure of what you *looked at*, never of what is *correct*.
> A closed model with a weak checker reports 100% and proves nothing. This file
> is the argument that your number means something — and the honest list of
> what it still cannot mean.

## 1. The number

| | |
|---|---|
| Coverpoints closed | 4 / 4 (`rv.kind` 12/12, `rv.dest` 2/2, `rv.beq_taken` 2/2, `rv.beq_dir` 2/2) |
| Cross `rv.kind_x_dest` closed | 20 / 20 bins (4 spec-justified ignore bins) |
| Cross `rv.beq_taken_x_dir` closed | 4 / 4 bins |
| Total model (`rv` in `coverage.yml`) | 42 / 42 bins |
| Target declared in my vplan | 100% |
| Reached | 100.0% |
| Vectors to closure | 392 instructions (program 8 of 30) for `rv.kind_x_dest`; 1,556 instructions (1,550 random + 6 directed in `test_loop_backward`) for the full model |
| Vectors soaked past closure | 1,158 random instructions after `rv.kind_x_dest` closed (programs 9–30), plus 9 additional directed corner tests after `test_loop_backward` |

**How the report was produced:**

```bash
export PYTHONPATH="$PWD/lib"
make -s -C capstone/riscv SIM=icarus
# SEED defaults to 0xC0FFEE in test_final.py; coverage_db.report_coverage(...) logs all bins,
# exports capstone/riscv/coverage.yml, and test_random_programs writes capstone/riscv/curve.csv.
```

## 2. The convergence argument

**Shape of the curve (`curve.csv`, `SEED=0xC0FFEE`, 30 constrained-random programs):**

| Program | Cumulative Instructions | `rv.kind_x_dest` (%) | `rv.beq_taken_x_dir` (%) | Milestone |
|---:|---:|---:|---:|---|
| 1 | 52 | 60.0 | 25.0 | Initial random burst hits 12/20 instruction×dest bins and 1/4 `beq` bins |
| 2 | 84 | 60.0 | 50.0 | Both forward `beq` bins (`taken/forward`, `not taken/forward`) closed; cross stalls here |
| 3 | 138 | 65.0 | 50.0 | Slow climb as rarer `(op, x0)` bins begin hitting |
| 4 | 192 | 80.0 | 50.0 | Small register pool (`pool=4`) accelerates `rd = x0` hits |
| 7 | 337 | 95.0 | 50.0 | 19/20 bins hit; one `(op, x0)` bin left |
| 8 | 392 | 100.0 | 50.0 | `rv.kind_x_dest` closes at 20/20 |
| 9–30 | 439–1,550 | 100.0 | 50.0 | 1,158-instruction soak; `rv.beq_taken_x_dir` remains flat at 50.0% by construction |
| Directed (`test_loop_backward`) | +6 (1,556) | 100.0 | 100.0 | Backward `beq` loop hits both `taken/backward` and `not taken/backward` |

`rv.kind_x_dest` climbed steeply over the first 4 programs (60.0% to 80.0%) because all 12 contract instructions are uniformly weighted in `env/stimulus.py` and rotating `pool` across `{4, 8, 32}` raises the probability of `rd == 0` up to 25% on `pool=4` programs. It closed completely at program 8 (392 instructions), with every `(op, x0)` bin reaching between 6 and 19 hits by the end of the run (`coverage.yml`). By contrast, `rv.beq_taken_x_dir` hit 50.0% at program 2 (84 instructions) and flatlined for the remaining 28 programs because `shape_c` in `env/stimulus.py` enforces `self.hop > 0` (forward-only branches so random programs always terminate at `HALT`).

**The last bins to close, and what it took:**

| Bin | Why it was rare | What I changed to hit it |
|---|---|---|
| `('add', 'x0')`, `('sub', 'x0')` (last bins of `rv.kind_x_dest`) | Writing `rd = x0` occurs only 1/32 of the time on full-register programs (`pool=32`) for a specific 1-in-12 opcode | Rotated register pool size `random.choice([4, 8, 32])` per program in `test_random_programs` so `pool=4` programs hit `rd = x0` ~8x more often, closing at program 8 |
| `('taken', 'forward')` on `rv.beq_taken_x_dir` | Two random 32-bit registers drawn uniformly from $2^{32}$ almost never match | Shaped `random_state()` in `env/stimulus.py` to draw from 3-value corner palettes on 2/3 of programs (verified offline with `probe.py`: 17 taken `beq` branches, 9 across distinct registers), closing `taken/forward` by program 2 (27 total hits) |
| `('taken', 'backward')` and `('not taken', 'backward')` on `rv.beq_taken_x_dir` | **Structurally unreachable** under random stimulus: `shape_c` forbids negative hops (`self.hop > 0`) to guarantee loop-free termination | Added directed test `test_loop_backward` (4-word program executing `BEQ(2, 1, -4)` once taken and once not taken before reaching `HALT`), closing the cross from 50.0% to 100.0% |

**Why I stopped where I stopped:**

I ran all 30 constrained-random programs (`1,550` instructions) rather than stopping at program 8 (`392` instructions) when `rv.kind_x_dest` closed. That **1,158-instruction soak** (programs 9–30) was essential for three reasons: (1) our 3-value palettes cycle across 9 corner bit patterns and every 3rd program injects full 32-bit random state, so soaking exercises many distinct operand and immediate combinations per covered opcode bin; (2) periodic `pulse_reset()` calls fire on programs 10, 20, and 30; and (3) bugs whose corruption only surfaces under specific register-dependency chains or wrapped memory accesses are far more likely to propagate and fail during a long soak. I stopped at 30 programs (plus 12 directed tests and `test_smoke`) because total clean Icarus runtime reached `75.82 s`—safely beneath the 90 s half-limit target for Track A's 180 s per-run cap—while closing 100% of the model and killing `8/8` released and `15/15` custom mutants.

## 3. Bin justification

Every ignored bin in `env/coverage.py` corresponds to a field that does not exist in the RV32I encoding for that instruction type.

| Bin | illegal / ignore | The claim | Authority (`SPEC.md` line, or the argument) |
|---|---|---|---|
| `rv.kind_x_dest`: `('sw', 'x0')` | ignore | `sw` has no destination register `rd`; bits `[11:7]` are `imm[4:0]` | `SPEC.md`, Supported instruction subset table (`sw rs2,imm(rs1)`, Type `S`); `rv32i_core.sv` line 64 (`imm_s`) |
| `rv.kind_x_dest`: `('sw', 'other')` | ignore | `sw` never writes the register file (`reg_write = 0`), so `rd` is meaningless | `SPEC.md`, Supported instruction subset table (`sw`, Type `S`) |
| `rv.kind_x_dest`: `('beq', 'x0')` | ignore | `beq` has no destination register `rd`; bits `[11:7]` are `imm[4:1], imm[11]` | `SPEC.md`, Supported instruction subset table (`beq rs1,rs2,imm`, Type `B`); `rv32i_core.sv` line 65 (`imm_b`) |
| `rv.kind_x_dest`: `('beq', 'other')` | ignore | `beq` never writes the register file (`reg_write = 0`), so `rd` is meaningless | `SPEC.md`, Supported instruction subset table (`beq`, Type `B`) |

In addition, `sample()` in `env/coverage.py` intentionally skips `HALT` (`BEQ x0, x0, 0`) and encodings with `kind_of(word) is None` so the test termination sentinel does not artificially inflate `beq` hit counts and out-of-contract security probes (`test_outside_the_table`, `test_decode_holes`) are tracked separately.

**Corner bins that are legal and must be covered, not excluded:**

- **All 10 `(op, 'x0')` bins in `rv.kind_x_dest`** (`add`, `sub`, `and`, `or`, `xor`, `addi`, `andi`, `ori`, `lw`, `jal` targeting `rd = x0`): `SPEC.md` (Register model) explicitly permits instructions with `rd = x0` and requires the core to ignore the write while `x0` always reads `0`. Moving these bins to `ignore` would hide write-guard bugs such as `x0_write_guard_removed`.
- **`('taken', 'backward')` and `('not taken', 'backward')` in `rv.beq_taken_x_dir`**: Backward branches are legal RV32I loop instructions (`SPEC.md`, `beq` contract row). Excluding them simply because forward-only random stimulus cannot generate them would hide broken sign extension in `imm_b`.

## 4. What the cross is aimed at

**The bugs `rv.kind_x_dest` and `rv.beq_taken_x_dir` are aimed at:**

- `rv.kind_x_dest` targets writeback-guard and register-write bugs that depend on which instruction writes `x0`—for example, a core that removes `rd != 5'd0` (`x0_write_guard_removed` in `mutants_mine.yaml`) or guards ALU writebacks while forgetting to guard `lw` (`wb_sel = 2'b01`) or `jal` (`wb_sel = 2'b10`).
- `rv.beq_taken_x_dir` targets branch condition inversion (`beq_polarity` in `mutants_released.yaml`), broken negative B-type immediate sign extension, and branch-direction bugs where forward jumps work but negative offsets miscalculate `pc_target`.

**Bugs they would *not* see, even fully closed:**

- **`beq_low16_only` (`rs1_val[15:0] == rs2_val[15:0]`):** Both `taken` and `not taken` bins close cleanly whenever low 16 bits match or differ, without ever requiring operands that match in bits `[15:0]` and differ only in bits `[31:16]`.
- **`imm_b_bit11_sign` and `imm_j_drops_hi`:** Small forward offsets (`+4..+48`) and `-4` close both crosses while every high immediate bit equals the sign bit; miswiring bit 11 of `imm_b` or bits `[19:12]` of `imm_j` to `instr[31]` stays invisible until large offsets (`test_large_offsets`, wrapped CRV) run.
- **`jal_backward_wrong`:** `rv.kind_x_dest` bins `jal` by destination (`x0` vs. `other`), not jump direction, so 100% coverage does not require a single backward `jal` (caught instead by `test_jal_backward`).
- **`dmem_addr_masks_hi` and `imm_s_zero_ext`:** `lw` and `sw` close their bins even when upper `dmem_addr` bits are corrupted, because `rv32i_dmem.sv` wraps addresses via `addr[7:2]`; only our pre-edge port check in `CoreEnv._check_outputs()` exposes them.

## 5. Coverage vs. correctness — the blind spots

My model is closed (`42/42 = 100.0%`) and my suite is green (`14/14 PASS`). That coverage number still establishes nothing about:

1. **Immediate bit-slicing and sign-extension boundaries (`imm_i`, `imm_s`, `imm_b`, `imm_j`):** `env/coverage.py` tracks instruction kind and `beq` sign bit (`word[31]`), not individual immediate bit lanes or extremes (`-2048`, `-1`, `+1024`, `+2047`, `imm_b[11]` at `instr[7]`, `imm_j[19:12]`). Catching bugs there relies on `test_large_offsets`, `test_store_offsets`, `test_alu_and_imm_corners`, and wrapped CRV offsets rather than coverage bins.
2. **32-bit datapath bit-lanes and partial-width comparisons:** No coverpoint inspects operand values (`rs1_val`, `rs2_val`), carry/borrow propagation across bits `0..31`, or single-bit mismatches in `beq`. A 16-bit comparator bug or dropped carry bit at lane 24 passes at 100% coverage unless caught by `test_beq_operands`, `test_alu_and_imm_corners`, and full 32-bit random state.
3. **Core port invariants and observability hooks (`dmem_addr`, `dmem_we`, `imem_addr`, `dbg_reg`):** Coverage only records which instructions were fetched (`sample()` runs before execution); it checks zero outputs. Without `CoreEnv._check_outputs()`, `X0_POISON`, and `test_debug_port`, a mutant that zeroes `dmem_addr[31:8]`, asserts spurious `dmem_we`, or exposes raw `regs[0]` on `dbg_reg` still scores 100% coverage.
4. **Mid-run reset behavior and out-of-contract decode holes (F13, F16):** `sample()` skips `HALT` and non-table words and has no bin for `rst_n` transitions. A 100% coverage report says nothing about whether `rst_n` preserves registers (`test_reset_midrun`, `pulse_reset()`), whether unlisted opcodes are NOPs (`test_outside_the_table`), or the real clean-RTL decode defect we found via Verilator lint (`funct7[6,4:0]` unused) and `test_decode_holes` (`18/69` unlisted `funct3`/`funct7` encodings changed state).

**Transients in particular:** Because `rv32i_core.sv` is a single-cycle RTL design and `sample()` only observes the fetched instruction word, our coverage model cannot detect any transient event. A combinational glitch on `alu_result`, `dmem_addr`, or `dmem_we` that settles before the rising clock edge is invisible to both functional coverage and cycle-accurate RTL simulation (detecting it requires post-synthesis timing/gate-level simulation). For multi-cycle architectural transients—such as a register or memory word briefly corrupted and later overwritten before `HALT`—coverage alone would miss them, but our lockstep `CoreEnv.check()` compares `pc`, `x0..x31`, pre-edge ports, and stored `dmem` words on *every* cycle, and `sva/checker.sv` watches internal `pc`, `rs1_val`, and `rs2_val` on every rising clock edge.

## 6. Correlation with mutation

Cross-referenced with `FINDINGS.md` (`SEED=0xC0FFEE`, Icarus unless noted):

| Stage | Released (`mutants_released.yaml`) | Custom (`mutants_mine.yaml`) | Hidden Pool (Gradescope) | Model Coverage (`coverage.yml`) |
|---|---:|---:|---:|---:|
| Starter guide suite (before closing observability & corner holes; `check()` on `x1..x31` only) | 8 / 8 (100.0%) | — | 15 / 20 (75.0%) | 100.0% (42 / 42) |
| Upgraded suite (`X0_POISON`, `pc`/`dmem`/port invariants, shaped & adversarial CRV, directed corner & reset tests) | 8 / 8 (100.0%) | 15 / 15 (100.0%) | 17 / 20 (85.0%; std 8/8, hard 8/8, very hard 1/4) | 100.0% (42 / 42) |

**Did closing holes raise the score?**

- **Closing coverage holes alone was necessary but not sufficient.** Adding `test_loop_backward` closed `rv.beq_taken_x_dir` from 50.0% to 100.0% (eliminating a **reachability** gap for backward `beq` bugs), and adding `test_jal_backward` closed the analogous **reachability** gap for `jal_backward_wrong` (which the 42-bin model had no bin for).
- **The clear divergence proves why coverage is not correctness:** Even at **100.0% functional coverage (42/42 bins)**, the starter guide suite still left **5/20 hidden mutants surviving (15/20)**. Closing **observability** gaps in `CoreEnv` (`pc`, `X0_POISON`, per-store/halt `dmem`, pre-edge `dmem_addr`/`dmem_we`/`imem_addr`, `dbg_reg`) and **reachability** gaps beyond the 42-bin model (expanded corner `VALUES`, wrapped high-bit offsets, walking-bit ALU/`beq` sweeps, mid-run reset) killed **15/15** custom mutants—including `imm_s_zero_ext`, `dmem_addr_masks_hi`, `dbg_reg_x0_unmasked` (**observability**) and `imm_b_bit11_sign`, `imm_j_drops_hi`, `reset_sets_pc_4` (**reachability**)—and pushed the Gradescope hidden pool from **15/20 to 17/20** (detection speed `79.6/100`).
- **Residual divergence at freeze:** Even with `100.0%` coverage and `15/15` on `mutants_mine.yaml`, **3 of 4 `very hard` hidden mutants still survive** on Gradescope. Because the hidden mutant definitions are sealed until grades publish, those 3 survivors represent unmodeled corner **reachability** or internal-signal **observability** gaps beyond our current 42-bin coverage model (analyzed further in `FINDINGS.md`).

---

- [x] Every `illegal` and `ignore` bin in section 3 cites an authority.
- [x] Section 5 names blind spots of this design, not of coverage in general.
- [x] The numbers here agree with `coverage.yml` and `FINDINGS.md`.
