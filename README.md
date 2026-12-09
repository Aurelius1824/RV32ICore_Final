# RV32I Core Verification Suite — Track A (`capstone/riscv`), Team G14

**Repository:** https://github.com/Aurelius1824/RV32ICore_Final  
**DUT:** `rv32i_core.sv` (single-cycle 12-instruction RV32I subset core, `SPEC.md`)  
**Golden Reference:** `lib/models/rv32i_model.py`  
**Course Stack:** cocotb 1.9.2, pyvsc 0.9.5, cocotb-coverage, Icarus Verilog 12.0, Verilator 5.020

---

## Quick Reproduction (One Command)

From the `code/` directory with the course virtual environment active:

```bash
source /opt/course/cocotb-env/bin/activate
export PYTHONPATH="$PWD/lib"
make -s -C capstone/riscv SIM=icarus
```

### Seed Configuration
- **Default seed (reported across all deliverables):** `SEED=0xC0FFEE` (fixed in `test_final.py`, runs `PROGRAMS = 30` constrained-random programs).
- **Override the seed at runtime:**
  ```bash
  SEED=0x123456 make -s -C capstone/riscv SIM=icarus
  ```

### Expected Clean-RTL Result
- **Tests:** `14/14 PASS` (`test_smoke` + 13 tests in `test_final.py`) in `~75.8 s` on Icarus.
- **Constrained-random volume (`SEED=0xC0FFEE`):** `1,550` instructions checked against the ISS across 30 programs, generating `curve.csv` and `coverage.yml`.
- **Functional coverage:** `100.0%` (`42/42` total bins; `rv.kind_x_dest` = `20/20`, `rv.beq_taken_x_dir` = `4/4`).
- **Security probe (`test_decode_holes`, log only):** `18/69` sampled unlisted `funct3`/`funct7` encodings under valid opcodes change architectural state (`test_outside_the_table` asserts `0/122` unlisted opcodes change state).

---

## Reproducing All Verification Runs

Run all commands below from `code/` after setting `PYTHONPATH="$PWD/lib"`:

1. **Offline stimulus profiler (no simulator):**
   ```bash
   (cd capstone/riscv && python probe.py)
   ```
   *(Expected: `944` instructions across 20 programs, seed 1; all 12 contract instructions `69–100` hits; `17` taken `beq`, `9` across distinct registers.)*

2. **Released mutation pool (`mutants_released.yaml`, 8 mutants):**
   ```bash
   python -m craft_mutate.mutate --tb capstone/riscv --sim icarus \
     --pool capstone/riscv/mutants_released.yaml --dut-dir capstone/riscv
   ```
   *(Expected: `8/8 = 100.0%`.)*

3. **Custom adversarial mutation pool (`mutants_mine.yaml`, 15 mutants):**
   ```bash
   python -m craft_mutate.mutate --tb capstone/riscv --sim icarus \
     --pool capstone/riscv/mutants_mine.yaml --dut-dir capstone/riscv
   ```
   *(Expected: `15/15 = 100.0%`.)*

4. **White-box SVA checker & non-vacuity covers (Verilator, Strategy 2):**
   ```bash
   make -s -C capstone/riscv SVA=1
   python demos/wk07-s1-sva/show_covers.py capstone/riscv/coverage.dat
   ```
   *(Mutation sweeps with SVA active: pass `SVA=1` and `--sim verilator` to `craft_mutate.mutate`.)*

5. **Static lint (run from `code/capstone/riscv/`):**
   ```bash
   cd capstone/riscv
   verilator --lint-only -Wall --top-module rv32i_top \
     lint_waivers.vlt rv32i_core.sv rv32i_top.sv rv32i_imem.sv rv32i_dmem.sv 2>&1 | tee lint.log
   ```
   *(Expected: 2 memory-wrap warnings waived by `lint_waivers.vlt`; 2 unwaived findings in `rv32i_core.sv`: `funct7[6,4:0]` and `mem_read`.)*

---

## Guide Provenance: Files Kept, Changed, or Added

Per the Track A Field Guide, the table below documents every file in `capstone/riscv/` relative to the shipped track starter and guide files.

| File | Status vs. Starter / Guide | Summary of Changes or Purpose |
|---|---|---|
| `rv32i_core.sv`, `rv32i_top.sv`, `rv32i_imem.sv`, `rv32i_dmem.sv`, `program.hex`, `SPEC.md`, `mutants_released.yaml` | **Kept (untouched)** | Shipped DUT, harness, spec, and released mutant pool (never edited) |
| `test_smoke.py` | **Kept (untouched)** | Shipped bring-up smoke test; continues to run alongside `test_final.py` |
| `Makefile` | **Changed** | Set `MODULE = test_smoke,test_final` and added the `SVA=1` Verilator target (`--assert --coverage-user`) for `sva/checker.sv` and `sva/bind.sv` |
| `env/__init__.py` | **Kept (guide)** | Empty package marker for `env/` |
| `env/core_env.py` | **Changed (extended from guide)** | Kept the single-class `CoreEnv` API and added: `X0_POISON = 0xDEADBEEF` tripwire on raw `regs[0]`, `is_resolvable` X/Z checks, per-cycle `pc` checking, per-store and at-halt `dmem` checks, pre-edge core port invariants (`imem_addr`, `dmem_addr`, `dmem_wdata`, `dmem_we`), continuous `dbg_reg` polling, `pulse_reset()`, and `check=False` support |
| `env/stimulus.py` | **Changed (extended from guide)** | Kept `legal_c` / `shape_c` structure and expanded `VALUES` to 9 32-bit corners (3-value per-program palettes + full 32-bit random state every 3rd program), added `CORNER_IMMS`, occasional longer hops (`<= 12`), and wrapped high-bit offsets (`WRAP_B`, `WRAP_J`) |
| `env/coverage.py` | **Changed (extended from guide)** | 42-bin `cocotb-coverage` model (`rv.kind`, `rv.dest`, `rv.kind_x_dest` with 4 spec-justified ignore bins, `rv.beq_taken`, `rv.beq_dir`, `rv.beq_taken_x_dir`) |
| `probe.py` | **Changed (minor from guide)** | Added `% 64` memory-wrap indexing on `iss.pc >> 2` to support wrapped offsets in `env/stimulus.py` |
| `test_final.py` | **Changed (extended from guide)** | Expanded from the 4 guide tests to 13 tests: added `test_large_offsets`, `test_reset_midrun`, `test_beq_operands`, `test_store_offsets`, `test_debug_port`, `test_alu_and_imm_corners`, `test_all_regs_and_x0`, `test_outside_the_table` (hardened active fields), `test_decode_holes` (log-only security measurement), and periodic mid-run resets in `test_random_programs` |
| `sva/checker.sv`, `sva/bind.sv` | **Kept (guide)** | White-box SVA checker (`a_x0_rs1`, `a_x0_rs2`, `a_pc_step` + paired non-vacuity covers) bound into `rv32i_core` |
| `lint_waivers.vlt` | **Kept (guide)** | Spec-justified waivers for unused address bits in `rv32i_imem.sv` and `rv32i_dmem.sv`; `rv32i_core.sv` warnings intentionally left unwaived |
| `mutants_mine.yaml` | **Replaced / expanded (new)** | 15 custom adversarial mutants targeting F1–F17, port observability, high-bit immediate slicing, reset, debug mux, and rogue opcodes |
| `vplan.md`, `closure.md`, `FINDINGS.md`, `strategies.md`, `nonvacuity.md`, `CONTRIBUTIONS.md`, `REPORT.pdf`, `README.md` | **Added (deliverables)** | Verification plan, coverage closure, survivor analysis, two strategies, SVA non-vacuity log, team contributions, sign-off report, and documentation |
| `lint.log`, `curve.csv`, `coverage.yml` | **Added (generated artifacts)** | Captured static lint log, coverage convergence curve, and final 100% coverage export |

---

## Packaging for Gradescope

From inside `code/capstone/riscv/`:

```bash
zip -r ../track-a-upload.zip . \
  -x 'sim_build*' '*__pycache__*' 'results.xml' '*.vcd' '*.fst' '.git*'
```

Or with local copy:
Zip local folder containing files, and upload to grade scope, ensure to remove .git files, beforehand.

