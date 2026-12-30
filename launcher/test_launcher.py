"""Launcher checks without showing a window or touching a game: py test_launcher.py
- the "is the game running?" check works whatever language Windows answers in (GitHub issue 1)
- an unexpected error is shown, never swallowed (issue 1)
- every page's text sits in the same place at 100 % and 150 % Windows text scaling (issue 2)
- the "changes not applied" line and the Apply / Discard buttons are clear of each other (issue 2)
- the key list scrolls with the mouse: wheel, and clicking or dragging its scroll bar (issue 4)"""
import os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.environ.get("LAUNCHER_DIR") or HERE, os.path.join(HERE, "..", "mod")]
os.environ["REQUIEM_MODERN_CONF"] = tempfile.mkdtemp()
import tkinter as tk
import requiem_modern as R

failed = []
def check(name, fn):
    try: r = fn(); ok = r is None or r is True
    except Exception as e: ok, r = False, f"{type(e).__name__}: {e}"
    print("ok  " if ok else "FAIL", name, "" if ok else f"-> {r}")
    if not ok: failed.append(name)


ANSWERS = {"German": ("cp850", "INFORMATION: Es werden keine Aufgaben mit den angegebenen Kriterien ausgeführt."),
           "French": ("cp850", "Information : aucune tâche en service ne correspond aux critères spécifiés."),
           "Russian": ("cp866", "Информация: Задачи, отвечающие заданным критериям, отсутствуют. Ш"),
           "Japanese": ("cp932", "情報: 指定された条件に一致するタスクは実行されていません。")}
real_run = subprocess.run
def answered(cp, msg):
    """game_running() with tasklist's answer replaced by this one (same bytes Windows would send)."""
    code = f"import sys; sys.stdout.buffer.write({(msg + chr(13) + chr(10)).encode(cp)!r})"
    subprocess.run = lambda args, **kw: real_run([sys.executable, "-c", code], **kw)
    try: return R.game_running()
    finally: subprocess.run = real_run
for lang, (cp, msg) in ANSWERS.items(): check(f"game not running, {lang} Windows", lambda: answered(cp, msg) is False)
me = os.getpid()
check("game running is still noticed", lambda: answered("cp850", f'"D3D.exe","{me}","Console","1","100.000 K"') is True)

real_tk = tk.Tk
def app(scale):
    """The launcher on a hidden window, as if Windows text scaling were `scale` (Tk's scaling follows the DPI)."""
    def hidden(*a, **k):
        r = real_tk(*a, **k); r.withdraw(); r.tk.call("tk", "scaling", 96 * scale / 72); return r
    tk.Tk = hidden
    try: return R.App()
    finally: tk.Tk = real_tk
def layout(a):
    out = {}
    pages = [("main", 0), ("setup", 0)] + [("settings", t) for t in range(len(R.TABS))]
    for page, tab in pages:
        a.page, a.tab, a.row, a.msg = page, tab, 0, None; a.draw()
        out[page, tab] = [(a.c.itemcget(i, "text")[:24], a.c.bbox(i)) for i in a.c.find_all() if a.c.type(i) == "text"]
    return out
def same_at_150():
    a = app(1.0); one = layout(a); a.root.destroy(); b = app(1.5); two = layout(b); b.root.destroy()
    moved = [(k, x, y) for k in one for x, y in zip(one[k], two[k]) if x != y]
    return True if one and not moved else f"{len(moved)} texts differ, e.g. {moved[0]}"
check("text layout at 150 % scaling", same_at_150)

def apply_bar_clear():
    a = app(1.0); a.page, a.tab, a.row, a.msg = "settings", 0, 0, None
    a.pending = dict(a.pending, res="800x600", hud="480"); a.draw(); c = a.c
    items = [(c.type(i), c.itemcget(i, "text") if c.type(i) == "text" else "", c.bbox(i)) for i in c.find_all()]
    label = next(b for t, s, b in items if "NOT APPLIED" in s)
    boxes = [b for t, _, b in items if t in ("rectangle", "text") and b != label and b[2] - b[0] < R.W / 2]
    hit = [b for b in boxes if b[0] < label[2] and label[0] < b[2] and b[1] < label[3] and label[1] < b[3]]
    a.root.destroy(); return True if not hit else f"the label {label} touches {hit[0]}"
check("the 'changes not applied' line touches nothing", apply_bar_clear)

def keys_mouse():
    a = app(1.0); a.page, a.msg = "keys", None; a.draw(); last = len(R.game_cfg.ACTIONS) - 12
    # a hidden window gets no mouse events: run what they are bound to
    def fire(w, seq, **v): w.tk.eval(re.sub(r"%(.)", lambda m: str(v.get(m[1], 0)), w.bind(seq)))
    wheel = lambda d: fire(a.root, "<MouseWheel>", D=d)
    press, move, up = (lambda x, y, q=q: fire(a.c, q, x=x, y=y) for q in ("<Button-1>", "<B1-Motion>", "<ButtonRelease-1>"))
    shown = lambda: [i for _, (k, i) in a.hits if k == "key"]
    try:
        for _ in range(40): wheel(-120)
        if shown() != list(range(last, last + 12)): return f"wheel down ends at rows {shown()}"
        for _ in range(40): wheel(120)
        if shown()[0] != 0: return f"wheel up ends at row {shown()[0]}"
        press(915, 90)
        for y in range(90, 720, 5): move(915, y)
        if shown()[0] != last: return f"dragging the bar ends at row {shown()[0]}, not {last}"
        up(915, 719); press(915, 100); up(915, 100)
        if shown()[0] != 0 or a.capture: return f"a click at the top of the bar shows row {shown()[0]}"
        press(300, 86 + 44 * 3 + 10)
        return True if a.capture and a.keys_row == 3 else "clicking a row no longer picks it"
    finally: a.root.destroy()
check("the key list scrolls with the mouse", keys_mouse)

def error_shown():
    a = app(1.0); a.root.after(0, lambda: 1 / 0); a.root.update(); msg = a.msg; a.root.destroy()
    return True if msg and "ZeroDivisionError" in msg[1] else f"nothing shown ({msg})"
check("an unexpected error is shown", error_shown)
sys.exit(f"{len(failed)} failed" if failed else print("all ok"))
