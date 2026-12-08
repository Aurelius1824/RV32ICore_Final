import os
import random
import cocotb

from models.rv32i_model import ADD, ADDI, BEQ, LW, SW, JAL
from env.core_env import HALT, CoreEnv
from cocotb_coverage.coverage import coverage_db
from env.coverage import pct, sample
from env.stimulus import Instr, random_program, random_state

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
        HALT
    ])

    await env.run(8, "first")

    dut._log.info(
        f"checked {env.checked} instructions against the ISS"
    )

@cocotb.test()
async def test_random_programs(dut):
    """F1-F12: constrained-random programs, every instruction checked against the ISS."""

    random.seed(SEED)                     # pyvsc draws from Python's random module
    env, it, curve = CoreEnv(dut), Instr(), []

    env.watch = sample                    # coverage sees every instruction

    for p in range(PROGRAMS):
        words = random_program(
            it,
            pool=random.choice([4, 8, 32])
        )

        data, regs = random_state()

        await env.load(words, data=data, regs=regs)

        while not env.halted:
            await env.run(
                1,
                f"seed {SEED:#x} program {p}"
            )

        curve.append(
            f"{p + 1},{env.checked},"
            f"{pct('rv.kind_x_dest'):.1f},"
            f"{pct('rv.beq_taken_x_dir'):.1f}"
        )

    dut._log.info(
        f"checked {env.checked} instructions against the ISS"
    )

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
        ADDI(1, 0, 1),     # 0x00  x1 = 1
        ADD(2, 2, 1),      # 0x04  x2 = x2 + 1     (1 then 2)
        BEQ(2, 1, -4),     # 0x08  back to 0x04 while x2 == x1
        HALT               # 0x0C
    ])

    await env.run(6, "loop")

    assert env.halted, "the loop did not end at the halt"

    coverage_db.report_coverage(dut._log.info, bins=True)

    coverage_db.export_to_yaml(
        filename=os.path.join(HERE, "coverage.yml")
    )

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

    coverage_db.report_coverage(dut._log.info, bins=True)
    
    coverage_db.export_to_yaml(
        filename=os.path.join(HERE, "coverage.yml")
    )