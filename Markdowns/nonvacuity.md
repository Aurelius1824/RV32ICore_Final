# SVA Non-Vacuity Evidence — Track A (Team G14)

Every `assert property` in `sva/checker.sv` (bound into `rv32i_core` via `sva/bind.sv` without editing the RTL) is paired with a matching `cover property` whose antecedent must fire on the clean core so no assertion can pass vacuously.

## Commands Used

```bash
make -s -C capstone/riscv SVA=1
python demos/wk07-s1-sva/show_covers.py capstone/riscv/coverage.dat