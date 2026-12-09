# Contributions — Team G14 · RV32I core (Track A)

> This file and the git history are cross-checked against each other, and
> against every member's confidential peer eval. Where the three disagree, the
> conversation happens *before* the Professionalism row is scored — so make
> them agree.

**Members:** Christian Pumarada (ch133458) · Ha Anh Khoi Tran (ha651177) · Robert Ramkissoon (ro906735)  
**Repo:** https://github.com/Aurelius1824/RV32ICore_Final  
**Track:** Track A — RV32I core (`capstone/riscv/rv32i_core.sv`)  
**Last updated:** 2026-12-10 (single-submission final project; M1–M4 sections omitted per Final Project packet)

---

## Whole-project summary

All three members independently worked through the Track A Field Guide to bring up baseline verification flows and understand the `cocotb`/`pyvsc`/Icarus/Verilator toolchain. After comparing approaches, the team converged on Christian's extended testbench as the final submitted codebase, while Ha Anh Khoi and Robert adapted the repository's code, logs, and metrics to build, draft, and condense the four-page sign-off report (`REPORT.pdf`).

| Member | Principal contributions (full project) | Overall share |
|--------|----------------------------------------|--------------:|
| Christian Pumarada | Project manager; created and maintained the team GitHub repository; built the final submitted verification environment on top of the Track A guide (`env/core_env.py` with `pc`, `dmem`, `X0_POISON`, and pre-edge port invariants; `env/stimulus.py` adversarial CRV; `test_final.py` expanded to 13 tests including `test_outside_the_table` and `test_decode_holes`; 15-mutant `mutants_mine.yaml`; Verilator `SVA=1` and lint runs; Gradescope hidden-pool tuning from 15/20 to 17/20); authored technical deliverables (`vplan.md`, `strategies.md`, `closure.md`, `FINDINGS.md`, `nonvacuity.md`, `README.md`, `CONTRIBUTIONS.md`) | 60% |
| Ha Anh Khoi Tran | Independently implemented the baseline Track A guide flow (Steps 1–6: `CoreEnv`, `probe.py`, coverage closure, and custom mutant testing) prior to team convergence; created the sign-off report Word template; adapted repository code and logs to draft Section 2 (Residual Risk) and Section 5 (Security & Strategies); coordinated edits and condensed the final 4-page `REPORT.pdf` | 20% |
| Robert Ramkissoon | Independently worked through the Track A Field Guide and attempted an independent verification solution prior to team convergence; adapted the repository's final codebase, coverage, lint, and mutation results to help draft and review the executive dashboard and technical sections of `REPORT.pdf` | 20% |

**The three things this team did that we would each defend in an interview:**

1. **Demonstrating why 100% functional coverage is not correctness:** Our 42-bin coverage model closed at 100.0% (`rv.kind_x_dest` 20/20 at program 8 / 392 instructions; `rv.beq_taken_x_dir` 4/4 via `test_loop_backward`), yet the starter suite still scored only 15/20 on the hidden pool. Closing port-level **observability** gaps (`dmem_addr`, `dmem_we`, `dbg_reg`, `X0_POISON`) and corner **reachability** gaps (wrapped offsets, walking-1 ALU/`beq` sweeps, mid-run reset) killed 15/15 custom mutants and raised the hidden-pool score to 17/20 (85.0%, full credit; 8/8 standard, 8/8 hard, 1/4 very hard).
2. **Answering Track A's security question with linked static and dynamic evidence:** Verilator static lint flagged unwaived `funct7[6,4:0]` unused in `rv32i_core.sv:54` (alongside dead `mem_read` at line 75 and two spec-justified memory-wrap waivers). Dynamically, `test_outside_the_table` confirmed 0/122 unlisted opcodes alter state, while `test_decode_holes` proved 18/69 sampled unlisted `funct3`/`funct7` encodings under valid opcodes corrupt architectural state—justifying our `GO with waivers` verdict on F1–F12 with an explicit open defect disclosed for the out-of-contract NOP claim.
3. **Pairing lockstep golden-ISS checking with white-box SVA and non-vacuity covers:** Binding `sva/checker.sv` into `rv32i_core` under Verilator (`SVA=1`) proved three independent spec invariants (`a_x0_rs1`, `a_x0_rs2`, `a_pc_step`) with verified non-vacuity cover counts (`c_pc_step = 1879`, `c_x0_rs1 = 363`, `c_x0_rs2 = 200`), catching `pc_increment_2` (released) and `x0_rs2_read_unmasked` (custom) directly on internal RTL wires on the violating clock edge without consulting the Python ISS.

## Non-code contributions

| Member | Contribution | Where it shows |
|--------|--------------|----------------|
| Christian Pumarada | Project management, repo coordination, spec archaeology (`SPEC.md` into F1–F17), lint waiver justification, Gradescope submission/debugging, and final verification documentation | `vplan.md`, `strategies.md`, `closure.md`, `FINDINGS.md`, `nonvacuity.md`, `README.md`, `lint.log`, GitHub repo history |
| Ha Anh Khoi Tran | Parallel baseline guide implementation (Steps 1–6), report Word template creation, drafting Sections 2 & 5 from repo artifacts, and layout/condensation of the final 4-page sign-off report | `REPORT.pdf` (template, Sections 2 & 5, final formatting) |
| Robert Ramkissoon | Parallel baseline guide walkthrough/attempt, cross-referencing repository outputs into the sign-off report, and reviewing final report deliverables | `REPORT.pdf` (report drafting and cross-checking against repo logs) |

## AI assistance

| Where | Used for | Verified by | Where the verification shows |
|-------|----------|-------------|------------------------------|
| `env/core_env.py`, `env/stimulus.py`, `test_final.py`, `mutants_mine.yaml` | Brainstorming and drafting scoreboard port-invariant checks, adversarial CRV shaping, walking-bit/security tests, and the 15-mutant custom pool (built on top of the Track A Field Guide) | Christian Pumarada | Clean run (`14/14 PASS` in `75.82 s` on Icarus), `8/8` released, `15/15` custom (`craft_mutate`), `17/20` Gradescope hidden pool, `coverage.yml` (`100.0%`, 42/42 bins) |
| `vplan.md`, `strategies.md`, `closure.md`, `FINDINGS.md`, `nonvacuity.md`, `README.md`, `CONTRIBUTIONS.md` | Structuring, editing, and checking cross-document consistency against course templates and measured logs | Christian Pumarada | Every reported number cross-checked verbatim against Icarus/Verilator runs, `curve.csv`, `coverage.yml`, `lint.log`, `show_covers.py`, and Gradescope output |
| `REPORT.pdf` | Assisting with report drafting, formatting, and condensing to the 4-page limit | Ha Anh Khoi Tran, Robert Ramkissoon, Christian Pumarada | `REPORT.pdf` dashboard and text verified against `lint.log`, `coverage.yml`, `curve.csv`, `FINDINGS.md`, `strategies.md`, and Gradescope results |

---

## Attestation

- [x] Every claim above accurately reflects each member's work and aligns with the repository history and submitted deliverables.
- [x] Every member has read this file and agrees the contribution descriptions and approximate shares are accurate.

