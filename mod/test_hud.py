"""Self-check for the HUD-scale cave in patch_d3d.hud_patches: run the generated x86 in a tiny capstone-driven
interpreter and compare against a Python model of the layout rule. Usage: py test_hud.py"""
import random
import re
import struct
import sys

import capstone
from capstone import x86

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import patch_d3d as P

REGS = {x86.X86_REG_EAX: "eax", x86.X86_REG_ECX: "ecx", x86.X86_REG_EDX: "edx", x86.X86_REG_EBX: "ebx",
        x86.X86_REG_ESP: "esp", x86.X86_REG_EBP: "ebp", x86.X86_REG_ESI: "esi", x86.X86_REG_EDI: "edi"}
M32 = 0xFFFFFFFF
s32 = lambda v: v - (1 << 32) if v & 0x80000000 else v


def run(code, base, W, H, rect, design_h, topleft=0):
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.detail = True
    mem = {}
    def wr(a, v): mem.update({a + i: (v >> (8 * i)) & 0xFF for i in range(4)})
    def rd(a): return sum(mem.get(a + i, 0) << (8 * i) for i in range(4))
    wr(0x6B9DFC, W); wr(0x6B9E00, H); wr(P.HUD_TOPLEFT, topleft)
    RECT_IN = 0x00100000
    for i, v in enumerate(rect): wr(RECT_IN + 4 * i, v & M32)
    r = {"eax": 0x11, "ecx": 0x22, "edx": RECT_IN, "ebx": 0x44, "esp": 0x00200000, "ebp": 0x66, "esi": 0x77, "edi": 0x88}
    SRC = 0x00300000; r["ecx"] = SRC; wr(SRC + 8, 99)
    flags = {"cmp": 0}
    def addr(op):
        m = op.mem; a = m.disp
        if m.base: a += r[REGS[m.base]]
        if m.index: a += r[REGS[m.index]] * m.scale
        return a & M32
    def val(op):
        if op.type == x86.X86_OP_REG: return r[REGS[op.reg]]
        if op.type == x86.X86_OP_IMM: return op.imm & M32
        return rd(addr(op))
    def setv(op, v):
        v &= M32
        if op.type == x86.X86_OP_REG: r[REGS[op.reg]] = v
        else: wr(addr(op), v)
    pc, steps = base, 0
    while steps < 500:
        steps += 1
        ins = next(md.disasm(code[pc - base:pc - base + 16], pc))
        m, ops, nxt = ins.mnemonic, ins.operands, pc + ins.size
        if m in ("pushad", "pushal"):
            sp = r["esp"]
            for name in ("eax", "ecx", "edx", "ebx", "esp", "ebp", "esi", "edi"):
                sp -= 4; wr(sp, r[name] if name != "esp" else r["esp"])
            r["esp"] = sp
        elif m in ("popad", "popal"):
            sp = r["esp"]
            for name in ("edi", "esi", "ebp", "esp", "ebx", "edx", "ecx", "eax"):
                if name != "esp": r[name] = rd(sp)
                sp += 4
            r["esp"] = sp
        elif m == "mov": setv(ops[0], val(ops[1]))
        elif m == "lea": setv(ops[0], addr(ops[1]))
        elif m == "add": setv(ops[0], val(ops[0]) + val(ops[1]))
        elif m == "sub": setv(ops[0], val(ops[0]) - val(ops[1]))
        elif m == "xor": setv(ops[0], val(ops[0]) ^ val(ops[1]))
        elif m == "shl": setv(ops[0], val(ops[0]) << val(ops[1]))
        elif m == "sar": setv(ops[0], s32(val(ops[0])) >> (val(ops[1]) if len(ops) > 1 else 1))
        elif m == "imul": setv(ops[0], s32(val(ops[0])) * s32(val(ops[1])))
        elif m == "div":
            n = (r["edx"] << 32) | r["eax"]; d = val(ops[0]); r["eax"], r["edx"] = n // d, n % d
        elif m == "cmp": flags["cmp"] = s32(val(ops[0])) - s32(val(ops[1]))
        elif m in ("jg", "jl", "jge", "jne"):
            # sub-based branches use the result of the last sub/cmp on edx or explicit cmp
            v = flags["cmp"]
            if (m == "jg" and v > 0) or (m == "jl" and v < 0) or (m == "jge" and v >= 0) or (m == "jne" and v): nxt = ops[0].imm
        elif m == "call": r["esp"] -= 4; wr(r["esp"], nxt); nxt = ops[0].imm
        elif m == "ret":
            nxt = rd(r["esp"]); r["esp"] += 4
            if nxt == 0xDEAD: break
        elif m == "jmp":
            if ops[0].imm == 0x508AA9: break
            nxt = ops[0].imm
        else: raise RuntimeError(f"unhandled {m} {ins.op_str}")
        if m in ("sub",) and ops[0].type == x86.X86_OP_REG: flags["cmp"] = s32(val(ops[0]))
        pc = nxt
    assert r["edx"] == P.HUD_RECT, hex(r["edx"])
    assert r["eax"] == 99 and r["esp"] == 0x00200000 - 0xA4, (r["eax"], hex(r["esp"]))
    return tuple(s32(rd(P.HUD_RECT + 4 * i)) for i in range(4))


def model(W, H, rect, design_h):
    S = max(256, (H * 256) // design_h)
    def axis(lo, hi, D):
        w = hi - lo
        if 2 * w > D: return lo, hi
        w2 = (w * S) >> 8; c2 = lo + hi
        if 3 * c2 - 2 * D < 0:
            l2 = (lo * S) >> 8; return l2, l2 + w2
        if 3 * c2 - 4 * D > 0:
            h2 = D - (((D - hi) * S) >> 8); return h2 - w2, h2
        c = (((c2 - D) * S) >> 8) + D; l2 = (c - w2) >> 1; return l2, l2 + w2
    x0, x1 = axis(rect[0], rect[2], W); y0, y1 = axis(rect[1], rect[3], H)
    return x0, y0, x1, y1


def flag_is_free():
    """The power menu flag: same address in the exe patches and the DLL, and in no other patch's code (2.1.4's first
    build shared it with a movement friction factor: the HUD panels went off the screen)."""
    c = open(__file__.rsplit("\\", 1)[0] + "\\..\\menu\\rqmenu.c", encoding="utf-8").read()
    assert int(re.search(r"#define TOPLEFT \(\*\(volatile int \*\)(0x[0-9A-F]+)\)", c)[1], 16) == P.HUD_TOPLEFT
    used = set()
    for _, _, new, _ in P.PATCHES + P.aspect_patches(16 / 9) + P.gen_patches():
        for i in range(len(new) - 3):
            a = struct.unpack_from("<I", new, i)[0]
            if 0x6BF2F8 <= a < 0x6C0000: used.add(a)
    used |= set(range(P._DECAY_F, P._DECAY_F + 4 * len(P._DRAG), 4))
    near = [hex(a) for a in used if abs(a - P.HUD_TOPLEFT) < 16]
    assert used and not near, near


if __name__ == "__main__":
    flag_is_free()
    patches, code = P.hud_patches(480)
    random.seed(1)
    n = 0
    for W, H in ((1920, 1080), (1280, 720), (640, 480), (2560, 1440), (3840, 2160)):
        cases = [(10, 1000, 70, 1070), (W - 80, H - 60, W - 10, H - 5), (W // 2 - 8, H // 2 - 8, W // 2 + 8, H // 2 + 8),
                 (0, 0, W, H), (5, 5, 40, 30)]
        cases += [tuple(sorted(random.sample(range(W), 2)))[:1] + (random.randrange(H),) for _ in range(0)]
        for _ in range(300):
            x0 = random.randrange(W - 2); x1 = random.randrange(x0 + 1, W)
            y0 = random.randrange(H - 2); y1 = random.randrange(y0 + 1, H)
            cases.append((x0, y0, x1, y1))
        for rect in cases:
            got, want = run(code, P.HUD_CAVE, W, H, rect, 480), model(W, H, rect, 480)
            assert got == want, (W, H, rect, got, want)
            n += 1
    for W, H in ((800, 600), (1152, 648), (1440, 1080), (2560, 1440)):   # power menu: slots from the corner, wherever they are
        for x in range(8):
            for y in range(5):
                l, t = 70 + 33 * x, 80 + 34 * y; S = H * 256 // 480
                l2, t2 = l * S >> 8, t * S >> 8; w = 32 * S >> 8
                assert run(code, P.HUD_CAVE, W, H, (l, t, l + 32, t + 32), 480, 1) == (l2, t2, l2 + w, t2 + w); n += 1
    print(f"ok: {n} rects match the model; e.g. 1920x1080 bottom-left {(10,1000,70,1070)} ->",
          run(code, P.HUD_CAVE, 1920, 1080, (10, 1000, 70, 1070), 480),
          "| bottom-right", run(code, P.HUD_CAVE, 1920, 1080, (1840, 1020, 1910, 1075), 480),
          "| full screen", run(code, P.HUD_CAVE, 1920, 1080, (0, 0, 1920, 1080), 480))
