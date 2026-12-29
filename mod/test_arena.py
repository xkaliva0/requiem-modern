"""The game's fixed memory range belongs to the patched D3D.exe before anything else can take it (GitHub issue 3).
Usage: py test_arena.py ORIGINAL_D3D.exe   - patches a copy in a temporary folder and creates it suspended: the game itself
never runs. Then something else tries to take a block in the range, as a driver's library would."""
import ctypes as C, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patch_d3d

K = C.WinDLL("kernel32"); PV = C.c_void_p
K.VirtualAllocEx.restype = PV; K.VirtualAllocEx.argtypes = [PV, PV, C.c_size_t, C.c_uint32, C.c_uint32]
K.VirtualQueryEx.argtypes = [PV, PV, PV, C.c_size_t]; K.TerminateProcess.argtypes = [PV, C.c_uint]
class SI(C.Structure): _fields_ = [("cb", C.c_uint32)] + [(f"p{i}", PV) for i in range(3)] + [(f"d{i}", C.c_uint32) for i in range(8)] + [("s", C.c_uint16 * 2)] + [(f"h{i}", PV) for i in range(4)]
class PI(C.Structure): _fields_ = [("process", PV), ("thread", PV), ("pid", C.c_uint32), ("tid", C.c_uint32)]
class MBI(C.Structure): _fields_ = [("base", PV), ("alloc", PV), ("ap", C.c_uint32), ("part", C.c_uint16), ("size", C.c_size_t), ("state", C.c_uint32), ("prot", C.c_uint32), ("type", C.c_uint32)]


def probe(exe):
    """-> (every address of the game's two blocks is ours, readable and writable; another block fits into the range)"""
    si, pi = SI(), PI(); si.cb = C.sizeof(SI)
    if not K.CreateProcessW(exe, None, None, None, False, 0x4, None, os.path.dirname(exe), C.byref(si), C.byref(pi)): raise C.WinError()
    try:
        m = MBI()
        def ours(a):
            K.VirtualQueryEx(pi.process, a, C.byref(m), C.sizeof(m)); return m.state == 0x1000 and m.type == 0x1000000 and m.prot & 0x0C != 0
        mine = all(ours(a) for a in (0x5000000, 0x501D4BF, 0x6000000, 0x9000000, 0xDFFFFFF))
        taken = K.VirtualAllocEx(pi.process, 0x7000000, 0x100000, 0x3000, 4) == 0x7000000
        return mine, taken
    finally: K.TerminateProcess(pi.process, 0)


if __name__ == "__main__":
    d = tempfile.mkdtemp(); exe = os.path.join(d, "D3D.exe"); shutil.copyfile(sys.argv[1], exe); out, sys.stdout = sys.stdout, open(os.devnull, "w")
    section = patch_d3d.add_arena_section
    try:
        patch_d3d.add_arena_section = lambda data: None; patch_d3d.build(exe, "16:9", 0); before = probe(exe)
        patch_d3d.add_arena_section = section; patch_d3d.build(exe, "16:9", 0); after = probe(exe)
    finally: sys.stdout = out
    print("without the section: memory ours", before[0], "| something else can take it", before[1])
    print("with the section:    memory ours", after[0], "| something else can take it", after[1])
    C.windll.kernel32.Sleep(300); shutil.rmtree(d, ignore_errors=True)
    assert before == (False, True) and after == (True, False); print("ok")
