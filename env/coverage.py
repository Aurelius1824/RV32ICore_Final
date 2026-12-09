# env/coverage.py -- functional coverage for the RV32I core (cocotb-coverage).

from cocotb_coverage.coverage import CoverCross, CoverPoint, coverage_db

from env.core_env import HALT

R_TYPE = {
    (0, 0x00): "add",
    (0, 0x20): "sub",
    (7, 0x00): "and",
    (6, 0x00): "or",
    (4, 0x00): "xor"
}

OTHERS = {
    (0x13, 0): "addi",
    (0x13, 7): "andi",
    (0x13, 6): "ori",
    (0x03, 2): "lw",
    (0x23, 2): "sw",
    (0x63, 0): "beq"
}

NAMES = list(R_TYPE.values()) + list(OTHERS.values()) + ["jal"]
NO_DEST = ["sw", "beq"]   # S and B types have no rd (SPEC.md table)
ALU_OPS = {"add", "sub", "and", "or", "xor", "addi", "andi", "ori"}
I_OPS = {"addi", "andi", "ori", "lw"}

_written_dmem = set()     # 64-word indices written by sw since program start (pc == 0)

def kind_of(word):
    """The contract-table row an instruction word belongs to, or None."""
    opcode, funct3, funct7 = word & 0x7F, (word >> 12) & 7, word >> 25

    if opcode == 0x33:
        return R_TYPE.get((funct3, funct7))

    return "jal" if opcode == 0x6F else OTHERS.get((opcode, funct3))


def _sext(val, bits):
    """Sign-extend a value of the given bit width to a Python int."""
    return val - (1 << bits) if (val & (1 << (bits - 1))) else val

def imm_of(kind, word):
    """Signed immediate value matching rv32i_core.sv, or None for R-type."""
    if kind in I_OPS:
        return _sext((word >> 20) & 0xFFF, 12)
    if kind == "sw":
        raw = (((word >> 25) & 0x7F) << 5) | ((word >> 7) & 0x1F)
        return _sext(raw, 12)
    if kind == "beq":
        raw = (
            (((word >> 31) & 1) << 12)
            | (((word >> 7) & 1) << 11)
            | (((word >> 25) & 0x3F) << 5)
            | (((word >> 8) & 0xF) << 1)
        )
        return _sext(raw, 13)
    if kind == "jal":
        raw = (
            (((word >> 31) & 1) << 20)
            | (((word >> 12) & 0xFF) << 12)
            | (((word >> 20) & 1) << 11)
            | (((word >> 21) & 0x3FF) << 1)
        )
        return _sext(raw, 21)
    return None


def _imm_bucket(imm):
    """Categorize an immediate value for coverage purposes."""
    if imm == 0:
        return "zero"
    if imm < 0:
        return "neg"
    if imm >= 256:
        return "high_pos"
    return "pos_small"


def _operand_bucket(val):
    """Categorize a register value for coverage purposes."""
    if val == 0:
        return "zero"
    if val == 0xFFFFFFFF:
        return "all_ones"
    if val in (0x7FFFFFFF, 0x80000000):
        return "sign_edge"
    return "other"

@CoverPoint(
    "rv.kind",
    xf=lambda kind, word: kind,
    bins=NAMES
)
@CoverPoint(
    "rv.dest",
    xf=lambda kind, word: (word >> 7) & 31 == 0,
    bins=[True, False],
    bins_labels=["x0", "other"]
)
@CoverCross(
    "rv.kind_x_dest",
    items=["rv.kind", "rv.dest"],
    ign_bins=[
        (k, d)
        for k in NO_DEST
        for d in ("x0", "other")
    ]
)

def sample_instr(kind, word):
    """Every instruction: which row of the table, and is its destination x0?"""

@CoverPoint(
    "rv.beq_taken",
    xf=lambda taken, back: taken,
    bins=[True, False],
    bins_labels=["taken", "not taken"]
)
@CoverPoint(
    "rv.beq_dir",
    xf=lambda taken, back: back,
    bins=[True, False],
    bins_labels=["backward", "forward"]
)
@CoverCross(
    "rv.beq_taken_x_dir",
    items=["rv.beq_taken", "rv.beq_dir"]
)
def sample_beq(taken, back):
    """beq only: the outcome, and which way the target lies."""


@CoverPoint(
    "rv.imm_class",
    xf=lambda cls: cls,
    bins=["zero", "pos_small", "high_pos", "neg"],
)
def sample_imm(cls):
    """Immediate-bearing ops (I/S/B/J): zero, small positive, high-bit positive (>=256), negative."""


@CoverPoint(
    "rv.alu_operand",
    xf=lambda cls: cls,
    bins=["zero", "all_ones", "sign_edge", "other"],
)
def sample_alu_op(cls):
    """ALU ops (F1-F8): rs1 operand corner class."""


@CoverPoint(
    "rv.dmem_reuse",
    xf=lambda hit: hit,
    bins=[True, False],
    bins_labels=["hit", "miss"],
)
def sample_dmem_reuse(hit):
    """lw only: whether target word index was previously written by sw in the same program."""

def sample(word, iss):
    """The env calls this before each instruction: the word, and the state before it."""
    if iss.pc == 0:
        _written_dmem.clear()

    kind = kind_of(word)

    if kind is None or word == HALT:
        # not in the table, or the halt
        return

    sample_instr(kind, word)

    rs1 = (word >> 15) & 31
    if kind in ALU_OPS:
        sample_alu_op(_operand_bucket(iss.reg(rs1)))

    imm = imm_of(kind, word)
    if imm is not None:
        sample_imm(_imm_bucket(imm))

    if kind == "sw":
        widx = (((iss.reg(rs1) + imm) & 0xFFFFFFFF) >> 2) & 0x3F
        _written_dmem.add(widx)
    elif kind == "lw":
        widx = (((iss.reg(rs1) + imm) & 0xFFFFFFFF) >> 2) & 0x3F
        sample_dmem_reuse(widx in _written_dmem)
    elif kind == "beq":
        rs2 = (word >> 20) & 31
        sample_beq(
            iss.reg(rs1) == iss.reg(rs2),
            bool(word >> 31),
        )


def pct(name):
    return coverage_db[name].cover_percentage