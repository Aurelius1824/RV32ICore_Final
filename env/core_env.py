# env/core_env.py

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from models.rv32i_model import BEQ, OP_LOAD, OP_STORE, RV32I, XMASK

WORDS = 64                      # words in each memory (SPEC.md, Memory map)
HALT = BEQ(0, 0, 0)             # a branch to itself: the program stops here
X0_POISON = 0xDEADBEEF          # raw storage of x0; must never change or leak on read


class CoreEnv:
    def __init__(self, dut):
        self.dut = dut
        self.iss = None          # the reference; load() makes it
        self.watch = None        # coverage hook: watch(word, iss)
        self.clocked = False
        self.checked = 0         # instructions compared so far

    @staticmethod
    def _read_int(handle, what):
        """Read a signal as an int, failing clearly if any bit is X or Z."""
        val = handle.value
        assert val.is_resolvable, f"{what} is X/Z ({val}) -- was it ever written?"
        return int(val)

    def _store_index(self, word):
        """Word index in dmem that a store instruction writes, or None."""
        if (word & 0x7F) != OP_STORE:
            return None
        imm = (((word >> 25) & 0x7F) << 5) | ((word >> 7) & 0x1F)
        if imm & 0x800:
            imm -= 1 << 12
        ea = (self.iss.reg((word >> 15) & 0x1F) + imm) & XMASK
        return (ea >> 2) % WORDS

    def _check_outputs(self, word, where):
        """Check rv32i_core combinational ports right before the rising clock edge."""
        d = self.dut
        opcode = word & 0x7F
        bad = []

        got_imem = self._read_int(d.u_core.imem_addr, "imem_addr")
        if got_imem != self.iss.pc:
            bad.append(f"imem_addr = {got_imem:#010x}, expected {self.iss.pc:#010x}")

        got_we = self._read_int(d.u_core.dmem_we, "dmem_we")
        want_we = 1 if opcode == OP_STORE else 0
        if got_we != want_we:
            bad.append(f"dmem_we = {got_we}, expected {want_we}")

        if opcode in (OP_LOAD, OP_STORE):
            rs1 = (word >> 15) & 0x1F
            if opcode == OP_LOAD:
                imm = (word >> 20) & 0xFFF
            else:   # OP_STORE
                imm = (((word >> 25) & 0x7F) << 5) | ((word >> 7) & 0x1F)
            if imm & 0x800: # sign-extend negative S-immediates
                imm -= 1 << 12

            want_addr = (self.iss.reg(rs1) + imm) & XMASK
            got_addr = self._read_int(d.u_core.dmem_addr, "dmem_addr")

            if got_addr != want_addr:
                bad.append(f"dmem_addr = {got_addr:#010x}, expected {want_addr:#010x}")

        if opcode == OP_STORE:
            rs2 = (word >> 20) & 0x1F
            want_wdata = self.iss.reg(rs2)
            got_wdata = self._read_int(d.u_core.dmem_wdata, "dmem_wdata")
            if got_wdata != want_wdata:
                bad.append(f"dmem_wdata = {got_wdata:#010x}, expected {want_wdata:#010x}")

        assert not bad, f"{where} (pre-edge): " + "; ".join(bad[:6])

    async def load(self, program, data=None, regs=None):
        """Driver: put a program in by the back door, then let reset go."""
        d = self.dut

        if not self.clocked:
            cocotb.start_soon(Clock(d.clk, 10, units="ns").start())
            self.clocked = True

        d.dbg_sel.value = 0
        d.dbg_dmem_idx.value = 0
        d.rst_n.value = 0

        for i in range(WORDS):       # no-ops while reset is low: the core
            d.u_imem.mem[i].value = 0    # still runs the word at pc in reset

        await RisingEdge(d.clk)
        await RisingEdge(d.clk)
        await FallingEdge(d.clk)

        words = [(w & XMASK) for w in (list(program) + [0] * WORDS)[:WORDS]]
        data = [(w & XMASK) for w in (list(data or []) + [0] * WORDS)[:WORDS]]
        regs = [0] + [(r & XMASK) for r in (list(regs or []) + [0] * 32)[1:32]]

        for i in range(WORDS):
            d.u_imem.mem[i].value = words[i]
            d.u_dmem.mem[i].value = data[i]

        for i in range(32):          # the register file has no reset: write all 32
            d.u_core.regs[i].value = X0_POISON if i == 0 else regs[i]

        d.rst_n.value = 1

        self.iss = RV32I(words)      # the reference starts from the same state
        self.iss.dmem, self.iss.regs = list(data), list(regs)

    async def run(self, n, name="run", check=True):
        """Run n instructions. After each one, compare the core with the ISS."""
        for k in range(n):
            pc = self.iss.pc
            word = self.iss.imem[(pc >> 2) % WORDS]

            if self.watch:           # monitor: tell coverage what is about to run
                self.watch(word, self.iss)

            store_idx = self._store_index(word)   # compute before ISS steps

            # Inside run(), right before `await Timer(1, units="ns")`:
            sel = self.checked % 32
            self.dut.dbg_sel.value = sel

            # The ISS runs first, so it can tell us what the core should do on this instruction.
            await Timer(1, units="ns")
            if check:
                where = f"{name}: instruction {k} at pc {pc:#x} (word {word:#010x})"
                self._check_outputs(word, where)

            self.iss.step()                       # the reference runs it first

            await RisingEdge(self.dut.clk)        # the core runs it on this edge
            await FallingEdge(self.dut.clk)       # its new state has settled by here

            if check:
                self.check(where, store_idx=store_idx)
                if self.halted:
                    self.check_dmem(f"{name}: dmem at halt")
                self.checked += 1

    def check(self, where, store_idx=None, dbg_sel=None):
        """Scoreboard: pc, x0..x31, and (after a store) the target dmem word."""
        d = self.dut
        bad = []

        got_pc = self._read_int(d.u_core.pc, "pc")
        if got_pc != self.iss.pc:
            bad.append(f"pc = {got_pc:#010x}, ISS says {self.iss.pc:#010x}")

        got_x0 = self._read_int(d.u_core.regs[0], "x0")
        if got_x0 != X0_POISON:
            bad.append(f"x0 storage written = {got_x0:#010x}, expected {X0_POISON:#010x}")

        for i in range(1, 32):
            got = self._read_int(d.u_core.regs[i], f"x{i}")
            want = self.iss.reg(i)
            if got != want:
                bad.append(f"x{i} = {got:#010x}, ISS says {want:#010x}")

        if store_idx is not None:
            got = self._read_int(d.u_dmem.mem[store_idx], f"dmem[{store_idx}]")
            want = self.iss.dmem[store_idx] & XMASK
            if got != want:
                bad.append(f"dmem[{store_idx}] = {got:#010x}, ISS says {want:#010x}")

        # Check the debug port, if the test has selected one of the 32 registers to read.
        if dbg_sel is not None:
            got_dbg = self._read_int(d.dbg_reg, f"dbg_reg[{dbg_sel}]")
            want_dbg = 0 if dbg_sel == 0 else self.iss.reg(dbg_sel)
            if got_dbg != want_dbg:
                bad.append(f"dbg_reg[{dbg_sel}] = {got_dbg:#010x}, expected {want_dbg:#010x}")
        

        assert not bad, f"{where}: " + "; ".join(bad[:6])

    def check_dmem(self, where):
        """Compare all 64 words of data memory against the ISS."""
        d = self.dut
        bad = []

        for i in range(WORDS):
            got = self._read_int(d.u_dmem.mem[i], f"dmem[{i}]")
            want = self.iss.dmem[i] & XMASK
            if got != want:
                bad.append(f"dmem[{i}] = {got:#010x}, ISS says {want:#010x}")

        assert not bad, f"{where}: " + "; ".join(bad[:6])
        
    async def pulse_reset(self):
        """Assert rst_n for one clock at HALT; pc must return to 0 and regs stay."""
        assert self.halted, "pulse_reset should only run while the core sits at HALT"
        d = self.dut
        d.rst_n.value = 0

        await RisingEdge(d.clk)
        await FallingEdge(d.clk)

        d.rst_n.value = 1
        self.iss.pc = 0
        self.check("after mid-run reset")

    def state(self):
        """All architectural state, by the back door: (registers, data memory, pc)."""
        d = self.dut
        return (
            [self._read_int(d.u_core.regs[i], f"x{i}") for i in range(1, 32)],
            [self._read_int(d.u_dmem.mem[i], f"dmem[{i}]") for i in range(WORDS)],
            self._read_int(d.u_core.pc, "pc"),
        )

    @property
    def halted(self):
        """True when the next instruction is the halt."""
        return self.iss.imem[(self.iss.pc >> 2) % WORDS] == HALT