import os
import random
import cocotb

from cocotb.triggers import Timer
from cocotb_coverage.coverage import coverage_db
from env.core_env import HALT, CoreEnv
from env.coverage import pct, sample
from env.stimulus import Instr, random_program, random_state
from models.rv32i_model import ADD, ADDI, AND, ANDI, BEQ, JAL, LW, OR, ORI, SUB, SW, XOR

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = int(os.environ.get("SEED", "0xC0FFEE"), 0)  # the default is the seed you report
PROGRAMS = 30


@cocotb.test()
async def test_first_program(dut):
    """F1, F6, F9, F10: add, addi, lw, sw through the new environment."""
    env = CoreEnv(dut)

    await env.load([
        ADDI(1, 0, 7),
        ADD(2, 1, 1),
        SW(2, 0, 16),
        LW(3, 0, 16),
        HALT,
    ])

    await env.run(8, "first")

    dut._log.info(f"checked {env.checked} instructions against the ISS")


@cocotb.test()
async def test_random_programs(dut):
    """F1-F12: constrained-random programs, every instruction checked against the ISS."""
    random.seed(SEED)  # pyvsc draws from Python's random module
    env, it, curve = CoreEnv(dut), Instr(), []

    env.watch = sample  # coverage sees every instruction

    for p in range(PROGRAMS):
        words = random_program(
            it,
            pool=random.choice([4, 8, 32]),
        )

        data, regs = random_state(full_32bit=(p % 3 == 2))
        await env.load(words, data=data, regs=regs)

        while not env.halted:
            await env.run(1, f"seed {SEED:#x} program {p}")

        # Adversarial mid-run reset on every 10th program: reset pc -> 0, keep live regs, rerun to HALT
        if p % 10 == 9:
            await env.pulse_reset()
            while not env.halted:
                await env.run(1, f"seed {SEED:#x} program {p} post-reset")

        curve.append(
            f"{p + 1},{env.checked},"
            f"{pct('rv.kind_x_dest'):.1f},"
            f"{pct('rv.beq_taken_x_dir'):.1f}"
        )

    dut._log.info(f"checked {env.checked} instructions against the ISS")

    with open(os.path.join(HERE, "curve.csv"), "w") as fh:
        fh.write(
            "programs,instructions,kind_x_dest,beq_taken_x_dir\n"
            + "\n".join(curve)
            + "\n"
        )


@cocotb.test()
async def test_loop_backward(dut):
    """F11: beq backward, taken and then not taken: the two cells random cannot reach."""
    env = CoreEnv(dut)
    env.watch = sample

    await env.load([
        ADDI(1, 0, 1),   # 0x00  x1 = 1
        ADD(2, 2, 1),    # 0x04  x2 = x2 + 1     (1 then 2)
        BEQ(2, 1, -4),   # 0x08  back to 0x04 while x2 == x1
        HALT,            # 0x0C
    ])

    await env.run(6, "loop")

    assert env.halted, "the loop did not end at the halt"


@cocotb.test()
async def test_jal_backward(dut):
    """F12: backward JAL catches wrong negative J-immediate via link address."""
    env = CoreEnv(dut)
    env.watch = sample

    await env.load([
        JAL(1, 8),   # 0x00 -> jump to 0x08 (x1 = 0x04)
        JAL(2, 8),   # 0x04 -> jump to 0x0c (clean: x2 = 0x08; mutant at 0x05: x2 = 0x09!)
        JAL(3, -4),  # 0x08 -> jump -4 to 0x04 (mutant uses imm_i = -3 -> pc = 0x05)
        HALT,        # 0x0c
    ])

    while not env.halted:
        await env.run(1, "jal_backward")

    assert env.halted, "the jal did not end at the halt"


@cocotb.test()
async def test_large_offsets(dut):
    """F11, F12: exercise every upper immediate bit of BEQ (6..12) and JAL (6..20)."""
    env = CoreEnv(dut)
    env.watch = sample

    # Part A: bits 8..12 of BEQ and bits 8..20 of JAL.
    # Jumping by (multiple of 256) + 4 lands on the very next word in the 64-word imem
    # while turning on one high bit at a time in pc.
    program = [
        BEQ(0, 0, (1 << 8) + 4),     # BEQ bit 8 = 1, sign = 0
        BEQ(0, 0, (1 << 9) + 4),     # BEQ bit 9 = 1, sign = 0
        BEQ(0, 0, (1 << 10) + 4),    # BEQ bit 10 = 1, sign = 0
        BEQ(0, 0, (1 << 11) + 4),    # BEQ bit 11 = 1, sign = 0 (isolated bit 7)
        BEQ(0, 0, -(1 << 12) + 4),   # BEQ sign = 1, bit 11 = 0 (-4092)
    ]
    for bit in range(8, 20):
        program.append(JAL(1, (1 << bit) + 4))   # JAL bit `bit` = 1, sign = 0
    program.append(JAL(1, -(1 << 20) + 4))       # JAL sign = 1, bits 19..8 = 0 (-1048572)
    program.append(HALT)

    await env.load(program)
    while not env.halted:
        await env.run(1, "large_offsets_hi")

    # Part B: bits 6 (+64 B) and 7 (+128 B) using explicit slots in the 64-word imem.
    prog_mid = [0] * 64
    prog_mid[0]  = BEQ(0, 0, 128)   # slot 0  -> slot 32 (BEQ bit 7)
    prog_mid[32] = BEQ(0, 0, 64)    # slot 32 -> slot 48 (BEQ bit 6)
    prog_mid[48] = ADDI(0, 0, 0)    # slot 48 -> slot 49 (step onto an odd slot)
    prog_mid[49] = JAL(1, 128)      # slot 49 -> slot 17 (JAL bit 7, wraps past 63)
    prog_mid[17] = JAL(2, 64)       # slot 17 -> slot 33 (JAL bit 6)
    prog_mid[33] = HALT

    await env.load(prog_mid)
    while not env.halted:
        await env.run(1, "large_offsets_mid")


@cocotb.test()
async def test_reset_midrun(dut):
    """F16: mid-run reset returns pc to 0 while keeping register values intact."""
    env = CoreEnv(dut)

    await env.load([
        ADDI(1, 1, 5),    # 0x00: x1 = x1 + 5 (5 first pass, 10 after reset)
        ADDI(2, 0, 99),   # 0x04: x2 = 99
        HALT,             # 0x08
    ])

    while not env.halted:
        await env.run(1, "before_reset")

    await env.pulse_reset()   # asserts pc == 0, x1 == 5, x2 == 99, x0 == X0_POISON

    while not env.halted:
        await env.run(1, "after_reset")

    assert env.iss.reg(1) == 10, f"expected x1 = 10 after rerun, got {env.iss.reg(1)}"


@cocotb.test()
async def test_beq_operands(dut):
    """F11: check BEQ on pairs differing in every single bit position 0..31."""
    env = CoreEnv(dut)
    program = [
        BEQ(1, 2, 8),   # 0x00: 0 vs (1 << b)        -> must NOT take (pc -> 0x04)
        BEQ(3, 4, 8),   # 0x04: ~0 vs ~(1 << b)      -> must NOT take (pc -> 0x08)
        BEQ(2, 5, 8),   # 0x08: (1 << b) vs (1 << b) -> MUST take (pc -> 0x10)
        HALT,           # 0x0C (trap if taken BEQ breaks)
        HALT,           # 0x10 (expected finish)
    ]

    for b in range(32):
        mask = 1 << b
        regs = [0] * 32
        regs[1] = 0
        regs[2] = mask
        regs[3] = 0xFFFFFFFF
        regs[4] = 0xFFFFFFFF ^ mask
        regs[5] = mask

        await env.load(program, regs=regs)
        while not env.halted:
            await env.run(1, f"beq_bit_{b}")


@cocotb.test()
async def test_store_offsets(dut):
    """F9, F10, F15: SW/LW split immediates, negative offsets, and high-bit aliasing."""
    env = CoreEnv(dut)
    env.watch = sample

    regs = [0] * 32
    regs[1] = 32           # word 8 (0x20)
    regs[2] = 0x10000020   # high bits set: aliases to word 8 via (addr >> 2) % 64
    regs[5] = 0x11112222
    regs[6] = 0x33334444
    regs[7] = 0x55556666

    await env.load([
        SW(5, 1, 16),      # imm[4:0] = 16 != rs2 (5) -> writes dmem[12]
        SW(6, 1, -16),     # negative S-immediate     -> writes dmem[4]
        SW(7, 2, 128),     # high-bit base + imm[7]   -> writes dmem[40]
        LW(8, 1, 16),      # reads back 0x11112222
        LW(9, 1, -16),     # reads back 0x33334444
        LW(10, 2, 128),    # reads back 0x55556666
        SW(5, 1, -2048),   # min 12-bit S-immediate   -> aliases dmem[8]
        LW(11, 1, 2044),   # max aligned I-immediate  -> aliases dmem[7]
        HALT,
    ], regs=regs)

    while not env.halted:
        await env.run(1, "store_offsets")


@cocotb.test()
async def test_debug_port(dut):
    """SPEC observability hook: dbg_reg reads 0 for x0 (even when poisoned) and regs[i] for x1..x31."""
    env = CoreEnv(dut)
    regs = [0] + [0xA5000000 | (i << 8) | i for i in range(1, 32)]
    await env.load([HALT], regs=regs)

    for i in range(32):
        dut.dbg_sel.value = i
        await Timer(1, units="ns")
        got = env._read_int(dut.dbg_reg, f"dbg_reg[{i}]")
        want = 0 if i == 0 else regs[i]
        assert got == want, f"dbg_sel={i}: dbg_reg={got:#010x}, expected {want:#010x}"
    dut.dbg_sel.value = 0


@cocotb.test()
async def test_alu_and_imm_corners(dut):
    """F1-F8: walking-1 carry/borrow across bits 0..31, truth tables, and I-imm sign extension."""
    env = CoreEnv(dut)
    env.watch = sample

    # Part A: bitwise truth tables, overflow/underflow, and negative/positive I-immediates
    regs = [0] * 32
    regs[1] = 0x55555555
    regs[2] = 0x33333333
    regs[3] = 0x7FFFFFFF
    regs[4] = 0x80000000
    regs[5] = 0xFFFF0000
    regs[6] = 0x00000000

    await env.load([
        AND(7, 1, 2),       # all 4 bitwise input pairs across 32 bits
        OR(8, 1, 2),
        XOR(9, 1, 2),
        ADD(10, 3, 3),      # 0x7FFFFFFF + 0x7FFFFFFF (signed overflow)
        ADDI(11, 3, 1),     # 0x7FFFFFFF + 1 -> 0x80000000
        SUB(12, 4, 3),      # 0x80000000 - 0x7FFFFFFF -> 1
        SUB(13, 6, 3),      # 0 - 0x7FFFFFFF (borrow)
        ADDI(14, 5, -1),    # sign-extend -1 (also imm[10] == 1)
        ADDI(15, 5, -2048), # min 12-bit imm
        ADDI(16, 5, 1024),  # imm[10] == 1 (catches funct7[5] leaking into OP_ITYPE)
        ADDI(17, 5, 2047),  # max 12-bit imm
        ANDI(18, 5, -1),    # must preserve upper bits 0xFFFF0000 (catches zero-extend)
        ANDI(19, 5, -2048), # 0xFFFF0000 & 0xFFFFF800
        ORI(20, 6, -1),     # must set upper bits to 0xFFFFFFFF (catches zero-extend)
        ORI(21, 6, -2048),  # 0 | 0xFFFFF800
        HALT,
    ], regs=regs)
    while not env.halted:
        await env.run(1, "alu_imm_corners")

    # Part B: walking-1 across every bit lane 0..31 for ADD, SUB, AND, OR, XOR
    walk_prog = [
        ADD(4, 1, 1),       # carry out of bit b into bit b+1
        SUB(5, 1, 3),       # (1 << b) - 0xFFFFFFFF
        SUB(6, 0, 1),       # 0 - (1 << b) (borrow from bit b upward)
        AND(7, 1, 3),
        OR(8, 2, 1),
        XOR(9, 3, 1),
        HALT,
    ]
    for b in range(32):
        mask = 1 << b
        r = [0] * 32
        r[1] = mask
        r[2] = 0xFFFFFFFF ^ mask
        r[3] = 0xFFFFFFFF
        await env.load(walk_prog, regs=r)
        while not env.halted:
            await env.run(1, f"alu_bit_{b}")


@cocotb.test()
async def test_all_regs_and_x0(dut):
    """F1-F12, F14: unique fingerprints across x1..x31, x0 write-guard on every writing op, BEQ with x0."""
    env = CoreEnv(dut)
    uniq = [0] + [0xA5000000 | (i << 8) | i for i in range(1, 32)]

    # Read every register x1..x31 as both rs1 and rs2
    prog_read = [ADD(1, i, 32 - i) for i in range(1, 32)] + [HALT]
    await env.load(prog_read, regs=uniq)
    while not env.halted:
        await env.run(1, "regs_read_unique")

    # Write every register x1..x31 uniquely
    prog_write = [ADDI(i, 0, i * 17) for i in range(1, 32)] + [HALT]
    await env.load(prog_write, regs=uniq)
    while not env.halted:
        await env.run(1, "regs_write_unique")

    # Aim every writing instruction at x0 + test BEQ reading x0 vs a zero register
    regs = list(uniq)
    regs[3] = 0
    await env.load([
        ADD(0, 1, 2),
        SUB(0, 1, 2),
        AND(0, 1, 2),
        OR(0, 1, 2),
        XOR(0, 1, 2),
        ADDI(0, 1, 123),
        ANDI(0, 1, -1),
        ORI(0, 1, 123),
        LW(0, 3, 0),
        SW(0, 3, 4),        # must store 0 (not X0_POISON) to dmem[1]
        JAL(0, 4),          # link aimed at x0
        BEQ(0, 3, 8),       # x0 == x3 (0 == 0) -> must take (catches unmasked rs1 in BEQ)
        HALT,               # trap if BEQ(0, 3) failed
        BEQ(3, 0, 8),       # x3 == x0 (0 == 0) -> must take (catches unmasked rs2 in BEQ)
        HALT,               # trap if BEQ(3, 0) failed
        HALT,               # expected finish
    ], data=[0xCAFEBABE] * 64, regs=regs)
    while not env.halted:
        await env.run(1, "x0_all_ops")


@cocotb.test()
async def test_outside_the_table(dut):
    """F13: all 122 unlisted opcodes behave as pure NOPs even with active rd/rs1/rs2/imm fields."""
    env = CoreEnv(dut)
    valid_ops = {0x33, 0x13, 0x03, 0x23, 0x63, 0x6F}
    regs = [0] * 32
    regs[1] = 0x00000010
    regs[2] = 0x00000010
    dmem = [0xCAFEBABE] * 64

    for op in range(128):
        if op in valid_ops:
            continue
        # Active fields: funct7=0x5A (negative imm), rs2=2, rs1=1, funct3=3, rd=5
        word = (0x5A << 25) | (2 << 20) | (1 << 15) | (3 << 12) | (5 << 7) | op
        await env.load([word, HALT], data=dmem, regs=regs)
        await env.run(1, f"outside_op_{op:#04x}")


@cocotb.test()
async def test_decode_holes(dut):
    """F13 (security measurement, log only): unlisted funct3/funct7 under valid opcodes."""
    env = CoreEnv(dut)
    regs = [0] * 32
    regs[1] = 0x00000010
    regs[2] = 0x00000010   # equal so rogue branches take
    dmem = [0xCAFEBABE] * 64

    # Sample unlisted funct3/funct7 pairs under the 5 table opcodes that have funct3
    probes = []
    for f3 in range(8):
        for f7 in (0x00, 0x01, 0x20, 0x21, 0x40, 0x7F):
            if (f3, f7) not in {(0, 0x00), (0, 0x20), (7, 0x00), (6, 0x00), (4, 0x00)}:
                probes.append((f7 << 25) | (2 << 20) | (1 << 15) | (f3 << 12) | (5 << 7) | 0x33)
    for op, valid_f3 in ((0x13, {0, 6, 7}), (0x03, {2}), (0x23, {2}), (0x63, {0})):
        for f3 in range(8):
            if f3 not in valid_f3:
                probes.append((0x01 << 25) | (2 << 20) | (1 << 15) | (f3 << 12) | (5 << 7) | op)

    changed = 0
    for w in probes:
        await env.load([w, HALT], data=dmem, regs=regs)
        before = env.state()
        await env.run(1, "decode_hole", check=False)   # log only: clean RTL violates SPEC here
        after = env.state()
        # A pure NOP leaves regs and dmem untouched and advances pc by 4
        if after[0] != before[0] or after[1] != before[1] or after[2] != before[2] + 4:
            changed += 1

    dut._log.info(
        f"decode_holes: {changed}/{len(probes)} unlisted funct3/funct7 encodings changed state"
    )

    coverage_db.report_coverage(dut._log.info, bins=True)
    coverage_db.export_to_yaml(filename=os.path.join(HERE, "coverage.yml"))