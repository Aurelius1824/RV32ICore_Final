# Verification plan — RV32I capstone core (Track A, `capstone/riscv`)

**Author:** Christian (drafted with AI assistance; see CONTRIBUTIONS.md) **Spec version:** `SPEC.md` as shipped with the Final Project packet (rev Nov 17) **Date:** 2026-12-01 

> A vplan is an argument that "done" is definable before you write tests. Every
> row here should be something you could defend in a signoff meeting. Rows you
> cannot defend are the honest content of the Risk section, not omissions.

## 1. Scope

**In scope:** the 12-instruction contract in SPEC.md (add, sub, and, or, xor, addi, andi, ori, lw, sw, beq, jal); x0 behavior; the memory index rule; reset of pc; and the spec's claim that every other word is a no-op (measured, not assumed). Checked against the golden ISS (`lib/models/rv32i_model.py`) after every instruction, on `pc`, x0..x31, the stored data word, and all 64 data words at each program's halt.

**Out of scope:** timing and performance; gate-level behavior; Verilator-specific behavior (SPEC.md says an unwritten register reads X on Icarus and 0 on Verilator; we run Icarus); byte and halfword accesses (the spec excludes them); the harness files `rv32i_top.sv`, `rv32i_imem.sv`, `rv32i_dmem.sv` (trusted, never mutated); formal proof.

**Assumptions about the environment:** 10 ns clock; programs and all 32 registers are loaded by back door while `rst_n` is low, with the instruction memory filled with no-ops during reset; the raw storage of x0 is loaded with `0xDEADBEEF` (poison) and must never change; every program ends at the halt word `BEQ x0,x0,0`; the ISS is the reference for the 12 contract rows but is itself a checked artifact (Risk 5).

## 2. Feature list

One row per behavior the spec requires. `Req` cites a line or section of the
spec — if you cannot cite one, that is a spec gap and it belongs in section 5.

"(built)" means the test or check exists and passes on the clean core.

| ID | Feature | Req (SPEC.md) | Priority | How it is verified |
|----|---------|---------------|----------|--------------------|
| F1 | add: rd = rs1 + rs2 | contract table | H | smoke, first_program (built); random, pyuvm, SVA a_add (built) |
| F2 | sub: rd = rs1 - rs2 | contract table | H | smoke (built); random (built) |
| F3 | and: rd = rs1 & rs2 | contract table | H | smoke (built); random (built) |
| F4 | or: rd = rs1 \| rs2 | contract table | H | smoke (built); random (built) |
| F5 | xor: rd = rs1 ^ rs2 | contract table | H | smoke (built); random (built) |
| F6 | addi: rd = rs1 + sext(imm) | contract table, "Immediates are sign-extended" | H | first_program, negative_immediates (built); random (built) |
| F7 | andi: rd = rs1 & sext(imm) | contract table | H | negative_immediates (built); random (built) |
| F8 | ori: rd = rs1 \| sext(imm) | contract table | H | negative_immediates (built); random (built) |
| F9 | lw: rd = DMEM[rs1 + sext(imm)] | contract table | H | first_program, store_offsets (built); random (built) |
| F10 | sw: DMEM[rs1 + sext(imm)] = rs2 | contract table | H | first_program, store_offsets (built); stored word compared after every sw; all 64 words at halt |
| F11 | beq: if rs1 == rs2, pc += sext(imm); else pc += 4 | contract table | H | loop_backward, beq_operands, large_offsets (built); random (built) |
| F12 | jal: rd = pc + 4, then pc += sext(imm) | contract table | H | jal_backward, large_offsets (built); random (built); SVA a_jal_link (built) |
| F13 | any other word is a no-op | "Everything else decodes to a NOP" | H | outside_the_table (built, asserts); decode_holes (built, **measures and logs only**: see Risk 4) |
| F14 | x0 reads 0 and ignores writes | Register model | H | x0 (built); poisoned x0 storage checked every instruction; SVA a_x0_* (built) |
| F15 | data memory index = (addr >> 2) mod 64; high bits ignored | Memory map | M | store_offsets (built: negative and high-bit addresses alias word 0); random (built) |
| F16 | reset returns pc to 0; register file is not reset | Reset | M | reset_midrun (built, at a halt only: see Risk 2) |

## 3. Coverage model

**Status: built.** `env/coverage.py` (cocotb-coverage, 166 bins) takes its bins from the cells of `env/space.py`; `DASHBOARD.md` shows which test visits which of the 136 cells and which test finds which of the 29 mutants. `closure.md` has the curve and the argument. The table below is the original design; the model as built also adds REGNUM (25 register-number cells) after measurement showed field-wiring mutants that identical cells could not separate.

| ID | Coverpoint | Bins | Why these bins |
|----|-----------|------|----------------|
| C1 | instruction kind | the 12 contract rows | every row must run |
| C2 | destination is x0 | x0, other | F14: the only writes the spec forbids |
| C3 | immediate class (I, S, B, J forms) | 0, +1, -1, +max, -min, other, high bits set (offset >= 256) | sign extension and high immediate bits: the survivors in FINDINGS came from here |
| C4 | operand class (ALU rows) | zero, ones, MSB only, 0x7FFFFFFF, alternating, other | carry, borrow, wrap |
| C5 | beq outcome | taken, not taken | F11 |
| C6 | beq target direction | backward, forward | random is forward-only by construction |
| C7 | beq operand relation | same register, equal values in different registers, differ in one low bit, differ in one high bit, other | a beq that compares too few bits (mutant `beq_low16_only`) |
| C8 | store then load of the same word index | hit, miss | F9/F10/F15 |
| C9 | data address class | in range, aliased by high bits, negative offset | F15 |
| C10 | out-of-contract word class | per table opcode: unlisted funct3, unlisted funct7 | F13 |

**Crosses**

| ID | Cross | The interaction it is aimed at |
|----|-------|-------------------------------|
| X1 | C1 × C2 | a write to x0 by each instruction that has an rd (mutant `x0_write_guard_removed`) |
| X2 | C5 × C6 | the backward taken and not-taken beq cells that forward-only random cannot reach |
| X3 | C5 × C7 | taken/not-taken for operands that differ in exactly one bit |
| X4 | C3 × C1 (I, S, B, J rows) | a field decoded wrong for one immediate class |

**Illegal / ignore bins:** X1 ignores `sw` and `beq` × {x0, other}: S and B types have no rd (SPEC.md contract table, Type column). X3 ignores (not taken, same register): the same register cannot be unequal to itself. No bin is excluded because it is hard to reach. Each ignore carries a runtime assertion that it never fires (`env/coverage.py`), as in the FIFO project; `closure.md` section 3 gives the authority for each.

## 4. Test matrix

Every feature maps to at least one test; every test traces back to a feature.
An untraceable test is a test nobody can defend.

| Test | Features | Kind | Pass criterion |
|------|----------|------|----------------|
| test_smoke | F1-F12 | directed | final registers and data word match the ISS |
| test_first_program | F1, F6, F9, F10 | directed | every instruction matches the ISS; data memory matches at halt |
| test_loop_backward | F11 | directed | the same, and the loop ends at the halt |
| test_jal_backward | F12 | directed | the same; link = 0x14; backward target reached |
| test_large_offsets | F11, F12 | directed | the same, for jal offsets with each high immediate bit set (bits 8-19, sign) and beq bits 8-11 and sign; aliasing makes the program still run, only the pc compare sees a wrong bit |
| test_store_offsets | F9, F10, F15 | directed | the same; negative, large and high-address offsets; rs2 >= 4 so an S-type read as I-type moves the address |
| test_negative_immediates | F6, F7, F8 | directed | the same; sign extension at both ends, carry into bit 11, wrap |
| test_x0 | F14 | directed | the same; every writing instruction aimed at x0; raw x0 storage still `0xDEADBEEF` |
| test_beq_operands | F11 | directed | the same; operands differing in exactly one bit (0, 16, 31), equal values in different registers |
| test_reset_midrun | F16 | directed | pc is 0 after reset; the register file keeps its values; the program reruns and x3 accumulates 5 then 10 |
| test_random_programs | F1-F12, F14, F15 | random | 30 programs from one seed; every instruction, `pc`, x0 storage, stored word and all data memory at halt match the ISS |
| test_alu_corners | F1-F8 | directed | the same; carry, borrow, signed overflow, zero result, equal/complement/disjoint logic operands |
| test_store_imm_corners | F9, F10 | directed | the same; sw/lw immediates +1, -1, +2047 with word-aligned addresses |
| test_lw_from_init | F9, F15 | directed | the same; lw of words never stored, at words 0, 32, 63 and through an alias |
| test_imem_wrap | F11, F12 | directed | the same; word 63 falls through to 0x100 and word 0 is fetched again |
| test_uvm_core | F1-F12, F14, F15 | random + directed (pyuvm) | the same checks through the pyuvm agent; same instruction count and verdicts as the plain random test |
| test_coverage_report | F1-F16 (report only) | report | writes coverage.yml; asserts closure only with COV_STRICT=1 |
| test_outside_the_table | F13 | directed | 122 opcodes no table row uses: state unchanged, pc + 4 |
| test_decode_holes | F13 | directed, measurement | 84 words with a table opcode and an unlisted funct3/funct7 are run; counts are logged, nothing is asserted about them |

**Also built:** the SVA checker (`sva/checker.sv`, run with `make SVA=1`: 22 properties, each with a cover) and the dashboard tools. Not built: a spec-derived oracle for out-of-contract words (it would fail the clean baseline if asserted), a reset probe on a store, formal proof.

## 5. Risk and spec ambiguity

| # | Ambiguity or risk | Where in the spec | How I resolved it | Residual |
|---|-------------------|-------------------|-------------------|----------|
| 1 | The register file has no reset: an unwritten register is X on Icarus and 0 on Verilator | Reset | assumed + built: `load()` writes all 32 registers; x0 storage is poisoned with `0xDEADBEEF` and checked every instruction, so a core that writes x0 or stops masking it on read is visible | Verilator not run; a test that reads a register nobody wrote is not written |
| 2 | While `rst_n` is low the core still executes the word at pc; the spec says only that pc becomes 0 | Reset | assumed: no-ops are loaded during reset; a mid-run reset is applied only while the core sits at the halt, where the executed word has no effect | what a reset edge does to a store or register-writing instruction is unspecified and untested (a probe was not built) |
| 3 | The instruction and data memories wrap: index is `(addr >> 2) mod 64` | Memory map | built: used on purpose. High offsets alias to a near word, so `test_large_offsets` and `test_store_offsets` run normally and `pc` is compared every instruction | address bits above 7 are ignored by the trusted harness memories, which are never mutated |
| 4 | The spec says every word outside the 12 rows is a no-op. The core checks funct3/funct7 only where a row needs it. Measured on Icarus: of 84 table-opcode words with an unlisted funct3/funct7, **77 changed state** (I-type -> addi, R-type -> add, or sub when funct7[5] is set with funct3 = 0, load -> lw, store -> sw, branch with equal operands taken as beq). The 7 that did not are unequal-operand branches (pc + 4). | contract table, "Everything else decodes to a NOP" | measured: `test_decode_holes` logs the counts and asserts nothing, because the clean core violates the spec and an assertion would fail the clean run, which fails the whole hidden pool. Reported as the answer to the track's security question | one random operand set per word; funct7 sampled at 7 of 128 values; the answer to "does any encoding change state" is yes on the evidence, but the full set is not enumerated |
| 5 | Core, ISS and spec disagree on R-type funct7 with funct3 = 0: the core subtracts whenever funct7[5] is set, the ISS only when funct7 is exactly 0x20 | contract table | measured: 3 of the 84 words (`0x424101b3`, `0xc04101b3`, `0xfe4101b3`) make core and ISS differ; those runs use `check=False` so the scoreboard does not fail on the clean core | the ISS is a reference nobody reviewed; a misreading of the spec shared by ISS and core is invisible to lockstep checking |
| 6 | Word accesses must be aligned; a random address is `rs1 + imm`, and nothing keeps it aligned. Core and ISS both drop the low two bits | Memory map | decided: unaligned accesses are legal, unspecified stimulus; the random generator does not constrain them and core and ISS agree (both drop the low two bits) | the spec's "aligned" requirement is not verified as a requirement; SVA `a_lw_ea`/`a_sw_ea` check the address the core emits |
| 7 | A beq/jal offset with bit 1 set makes pc[1] = 1; the spec does not say what an unaligned fetch means | contract table | assumed: offsets are multiples of 4 | misaligned pc is untested |
| 8 | The guide's first scoreboard compares x1..x31 only, so wrong pc, wrong store address and a write to x0 can pass | (guide) | built: v2 compares pc, x0 storage, every register, the stored word, and all data memory at halt | per-instruction compare of the other 63 data words is not done (cost); a stray write is caught at the halt, not at the instruction |
| 9 | pyuvm or SVA tooling missing where the hidden pool runs | (packet: Gradescope) | built: `test_uvm.py` defines no test if pyuvm cannot be imported; SVA never runs there (Gradescope does not run `.sv`), so it counts through `strategies.md` and `nonvacuity.md` | if the autograder lacks pyuvm the pyuvm test is simply absent from the hidden-pool run |
| 10 | Anything the clean core fails fails the baseline and zeroes the hidden pool | (packet: Gradescope) | rule adopted: measurement tests log, they do not assert; coverage closure will gate only behind a local environment variable | none beyond the rule being followed |

## 6. Closure criteria

State the numbers *before* you start, so closure is a measurement and not a
negotiation.

- Functional coverage target: **100%** of the model in section 3, every ignore bin defended and runtime-checked. **Reached: 166 / 166 bins**, 136 / 136 cells; random alone plateaus at 90.4%, by design (`closure.md`)
- Mutation target: **8/8** released (reached: 8/8); **15/16** on our own pool when it had 16 mutants (reached: 20/21 on the final pool of 21, 28/29 over all 29; the survivor is architecturally equivalent); **18/20 (90%)** on the hidden pool (not yet known)
- Assertions: every property paired with a passing `cover` (reached: 22 of 22, `nonvacuity.md`); only properties the clean core satisfies are asserted (F13 is cover only)
- What I will report as **not verified**: see the paragraph below

This plan does not verify timing, gate-level or Verilator behavior of the Python tests (the SVA run is on Verilator, the tests on Icarus); unaligned data accesses and misaligned fetches; what the core does on a reset edge when the word at pc writes a register or memory; the full space of 2^32 instruction words (the out-of-contract behavior is a measured sample of 84 table-opcode words plus 122 other opcodes, one random operand set each); operand values beyond the classes in C4; byte and halfword behavior; or the correctness of the ISS itself beyond its agreement with the core on the words tested. A closed coverage model says what ran, not what was checked, and an equivalent mutant (such as a data address with its low bits cleared) cannot be found by any test, so a missing 100% mutation score is not by itself a gap.
