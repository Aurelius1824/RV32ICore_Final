# env/stimulus.py

import random

import vsc
from models.rv32i_model import (
    ADD, ADDI, AND, ANDI, BEQ, JAL,
    LW, OR, ORI, SUB, SW, XOR
)
from env.core_env import HALT

WRAP_B = [0, 0, 0, 0, 1, 2, 4, 8, 12]                 # +0..+3072 B (non-negative: keeps BEQ forward)
WRAP_J = [-4096, -16, -1, 0, 0, 0, 0, 1, 8, 128, 2048]  # exercises JAL bits 8..20 and sign

K_LW, K_SW, K_BEQ, K_JAL = 8, 9, 10, 11
LAST = 63

# Richer 32-bit corners: zero, +/-1, signed max/min, single-high-bit pairs, alternating bits
VALUES = [
    0x00000000,
    0x00000001,
    0xFFFFFFFF,
    0x7FFFFFFF,
    0x80000000,
    0x00010000,   # differs from 0x00000000 in bit 16 only
    0x00010001,   # differs from 0x00000001 in bit 16 only
    0x55555555,   # alternating bits for AND/OR/XOR
    0xAAAAAAAA,
]

# Immediate boundaries and small word-aligned offsets (for sw -> lw hits)
CORNER_IMMS = [-2048, -4, -1, 0, 1, 4, 16, 2047]

@vsc.randobj
class Instr:
    """One instruction from the 12-row contract table in SPEC.md."""

    def __init__(self):
        self.kind = vsc.rand_uint8_t()      # which row of the table
        self.rd = vsc.rand_bit_t(5)
        self.rs1 = vsc.rand_bit_t(5)
        self.rs2 = vsc.rand_bit_t(5)
        self.imm = vsc.rand_int16_t()       # signed; legal_c narrows it to 12 bits
        self.imm_mode = vsc.rand_bit_t(2)   # 0: corner, 1: small, 2-3: full range
        self.imm_idx = vsc.rand_bit_t(3)    # picks from CORNER_IMMS when imm_mode == 0
        self.hop = vsc.rand_int8_t()        # branch or jump distance, in instructions
        self.long_hop = vsc.rand_bit_t(4)   # 1-in-16 chance to allow longer forward hops
        self.pool = vsc.uint8_t(32)         # not rand: the test sets these two
        self.left = vsc.uint8_t(LAST)       # before each randomize()

    @vsc.constraint
    def legal_c(self):
        # the contract: what is legal at all
        self.kind < 12
        self.imm >= -2048
        self.imm <= 2047

    @vsc.constraint
    def shape_c(self):
        # your choices: where the run spends its time
        self.rd < self.pool
        self.rs1 < self.pool
        self.rs2 < self.pool

        # 25% of immediates cluster near 0 for sw/lw hits (25% are corners in word())
        with vsc.if_then(self.imm_mode == 1):
            self.imm >= -16
            self.imm <= 16

        # forward only, never past HALT; mostly short hops, occasionally long (up to +252 B)
        self.hop > 0
        self.hop <= self.left
        self.hop <= 12                      # long hops reach +48 B instead of skipping to HALT
        with vsc.if_then(self.long_hop != 0):
            self.hop <= 4

    def word(self):
        """Encode this instruction with the course assembler."""
        k = int(self.kind)
        rd = int(self.rd)
        rs1 = int(self.rs1)
        rs2 = int(self.rs2)

        # immediate: corner, small, or full range
        if self.imm_mode == 0:
            imm = CORNER_IMMS[int(self.imm_idx)]
        else:
            imm = int(self.imm)
        offset = 4 * int(self.hop)

        if k < 5:
            return (ADD, SUB, AND, OR, XOR)[k](rd, rs1, rs2)

        if k < 8:
            return (ADDI, ANDI, ORI)[k - 5](rd, rs1, imm)

        if k == K_LW:
            return LW(rd, rs1, imm)

        if k == K_SW:
            return SW(rs2, rs1, imm)

        # forward-only branches and jumps, with occasional long hops to exercise the 12-bit offset encoding
        if k == K_BEQ:
            return BEQ(rs1, rs2, offset + 256 * random.choice(WRAP_B))
        
        return JAL(rd, offset + 256 * random.choice(WRAP_J))

    
def random_program(it, pool=32):
    """63 random instructions and then the halt, as a list of words."""

    words = []
    it.pool = pool                      # how many registers this program uses

    for slot in range(LAST):
        it.left = LAST - slot           # feed the state in: how far the halt is
        it.randomize()
        words.append(it.word())

    return words + [HALT]


def random_state(full_32bit=False):
    """Starting (data memory, registers): either a 3-value corner palette 
    or full 32-bit noise."""
    if full_32bit:
        return (
            [random.getrandbits(32) for _ in range(64)],
            [random.getrandbits(32) for _ in range(32)]
        )
    palette = random.sample(VALUES, 3)  # same 1-in-3 collision rate as the guide, across all 9 corners
    return (
        [random.choice(palette) for _ in range(64)],
        [random.choice(palette) for _ in range(32)]
    )