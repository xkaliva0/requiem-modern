"""Frame pacing choices for different monitors: py test_fps.py (no game or window needed)."""
import os, sys, tempfile
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mod")]
import requiem_modern as R


def ini(fps, mode="borderless"):
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, R.INI), "w").write("PresentDelay = off\nFpsLimiter = flipend(77)\nMine = kept\n")   # old lines go
        R.write_ini(d, dict(aa="off", tex="app", menu="point", fps=str(fps), mode=mode))
        lines = [l.split(" = ") for l in open(os.path.join(d, R.INI)).read().splitlines() if " = " in l]
        keys = [k for k, _ in lines]; assert len(keys) == len(set(keys)), keys
        v = dict(lines); assert v["Mine"] == "kept"
        return tuple(v.get(k) for k in ("FullscreenMode", "SupportedRefreshRates", "VSync", "FpsLimiter", "PresentDelay"))


def screen(hz, rates): R.DHZ, R.RATES = hz, rates


screen(180, [60, 120, 144, 165, 180])
assert R.frame_rates() == [60, 90, 120, 144, 165, 180] and R.default_fps() == "180"
assert ini(180) == ("borderless", "desktop", None, None, None)
assert ini(90) == ("borderless", "desktop", "on(2)", None, None)
assert ini(60) == ("borderless", "desktop", "on(3)", None, None)
assert ini(120) == ("borderless", "120", "off", "flipend(120)", None)
assert ini(120, "exclusive") == ("exclusive(0)", "120", "off", "flipstart(120)", "off")
assert ini(180, "exclusive") == ("exclusive", "desktop", None, None, None)
assert ini("unlimited") == ("borderless", "desktop", "off", None, None)
screen(143, [60, 120, 143, 144]); assert R.frame_rates() == [60, 72, 120, 143] and R.default_fps() == "143"   # no 144
screen(60, [60]); assert R.frame_rates() == [60] and R.default_fps() == "60"
screen(59, []); assert R.frame_rates() == [59] and R.default_fps() == "59"
screen(240, [60, 120, 144, 240]); assert R.default_fps() == "120" and ini(120)[2] == "on(2)"
screen(360, [60, 120, 144, 240, 360]); assert 240 not in R.frame_rates() and R.default_fps() == "180"         # limiter stops at 200
R.gsync_on = lambda: True    # NVIDIA's driver crashes in exclusive fullscreen with G-Sync
assert R.display_mode({"mode": "exclusive"}) == "borderless" and R.display_mode({"mode": "borderless"}) == "borderless"
R.gsync_on = lambda: False
assert R.display_mode({"mode": "exclusive"}) == "exclusive" and R.display_mode({}) == "borderless"
print("ok")
