# gui.py
import tkinter as tk
from tkinter import ttk
import json, os

CFG_PATH = os.path.join(os.getenv("APPDATA", "."), "menu_cfg.json")

DEFAULT = {
    "aimbot":     {"enabled": False, "fov": 90,  "smooth": 5,  "bone": "head",  "key": "mouse4"},
    "esp":        {"enabled": False, "boxes": True, "skeletons": False, "distance": True, "health": True, "names": True},
    "misc":       {"enabled": False, "no_recoil": False, "no_spread": False, "bhop": False},
    "triggerbot": {"enabled": False, "delay_ms": 80, "key": "mouse5"},
}

BG, PANEL, ACCENT, ACCENT2 = "#0d0d0d", "#141414", "#7c3aed", "#a855f7"
FG, FG_DIM, BORDER          = "#e2e2e2", "#555555", "#2a2a2a"


def load():
    if os.path.exists(CFG_PATH):
        try:
            with open(CFG_PATH) as f: s = json.load(f)
            for sec, vals in DEFAULT.items():
                s.setdefault(sec, {})
                for k, v in vals.items(): s[sec].setdefault(k, v)
            return s
        except: pass
    return {s: dict(v) for s, v in DEFAULT.items()}


def save(cfg):
    try:
        with open(CFG_PATH, "w") as f: json.dump(cfg, f, indent=2)
    except: pass


# ── widgets ───────────────────────────────────────────────────────────────────

class Toggle(tk.Canvas):
    W, H = 44, 22
    def __init__(self, master, var: tk.BooleanVar, cmd=None, **kw):
        super().__init__(master, width=self.W, height=self.H,
                         bg=PANEL, highlightthickness=0, cursor="hand2", **kw)
        self.var, self.cmd = var, cmd
        self._draw()
        self.bind("<Button-1>", self._toggle)
        var.trace_add("write", lambda *_: self._draw())

    def _rr(self, x1, y1, x2, y2, r, **kw):
        pts = [x1+r,y1, x2-r,y1, x2,y1, x2,y1+r, x2,y2-r, x2,y2,
               x2-r,y2, x1+r,y2, x1,y2, x1,y2-r, x1,y1+r, x1,y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _draw(self):
        self.delete("all")
        on = self.var.get()
        self._rr(1, 1, self.W-1, self.H-1, 11, fill=ACCENT if on else "#2e2e2e")
        cx = self.W-13 if on else 13
        self.create_oval(cx-9, 2, cx+9, self.H-2, fill=FG, outline="")

    def _toggle(self, _=None):
        self.var.set(not self.var.get())
        if self.cmd: self.cmd(self.var.get())


class Slider(tk.Frame):
    def __init__(self, master, label, var: tk.DoubleVar,
                 lo=0, hi=100, fmt="{:.0f}", **kw):
        super().__init__(master, bg=PANEL, **kw)
        tk.Label(self, text=label, bg=PANEL, fg=FG_DIM,
                 font=("Consolas", 8)).pack(side="left", padx=(0, 6))
        self.lbl = tk.Label(self, text=fmt.format(var.get()), bg=PANEL,
                            fg=ACCENT2, font=("Consolas", 8), width=5)
        self.lbl.pack(side="right")
        tk.Scale(self, variable=var, from_=lo, to=hi, orient="horizontal",
                 bg=PANEL, fg=FG, troughcolor=BORDER, activebackground=ACCENT,
                 highlightthickness=0, sliderrelief="flat", bd=0,
                 length=170, showvalue=False,
                 command=lambda v: self.lbl.config(text=fmt.format(float(v)))
                 ).pack(side="left", fill="x", expand=True)


def row_toggle(parent, label, var, cmd):
    f = tk.Frame(parent, bg=PANEL); f.pack(fill="x", pady=2)
    tk.Label(f, text=label, bg=PANEL, fg=FG, font=("Consolas", 9)).pack(side="left")
    Toggle(f, var, cmd).pack(side="right")
    return f


def row_combo(parent, label, var, choices):
    f = tk.Frame(parent, bg=PANEL); f.pack(fill="x", pady=2)
    tk.Label(f, text=label, bg=PANEL, fg=FG_DIM, font=("Consolas", 8)).pack(side="left")
    cb = ttk.Combobox(f, textvariable=var, values=choices, width=10, state="readonly")
    cb.pack(side="right")
    return cb


def section_header(parent, title, enabled_var, on_toggle):
    hdr = tk.Frame(parent, bg=PANEL); hdr.pack(fill="x", padx=16, pady=(14, 4))
    tk.Label(hdr, text=title, bg=PANEL, fg=FG,
             font=("Consolas", 11, "bold")).pack(side="left")
    Toggle(hdr, enabled_var, on_toggle).pack(side="right")
    sep = tk.Frame(parent, bg=BORDER, height=1); sep.pack(fill="x", padx=16)


# ── pages ─────────────────────────────────────────────────────────────────────

def build_aimbot(parent, cfg, sv):
    c = cfg["aimbot"]
    enabled = tk.BooleanVar(value=c["enabled"])
    fov     = tk.DoubleVar(value=c["fov"])
    smooth  = tk.DoubleVar(value=c["smooth"])
    bone    = tk.StringVar(value=c["bone"])
    key     = tk.StringVar(value=c["key"])

    def sync(*_):
        c["enabled"] = enabled.get()
        c["fov"]     = fov.get()
        c["smooth"]  = smooth.get()
        c["bone"]    = bone.get()
        c["key"]     = key.get()
        sv()

    section_header(parent, "AIMBOT", enabled, lambda v: sync())
    body = tk.Frame(parent, bg=PANEL); body.pack(fill="x", padx=20, pady=6)
    Slider(body, "FOV",    fov,    1, 180).pack(fill="x", pady=3)
    Slider(body, "Smooth", smooth, 1, 20, fmt="{:.1f}").pack(fill="x", pady=3)
    row_combo(body, "Bone", bone, ["head", "neck", "chest", "pelvis"])
    row_combo(body, "Key",  key,  ["mouse4", "mouse5", "rshift", "rctrl"])
    for v in [fov, smooth, bone, key, enabled]:
        v.trace_add("write", sync)


def build_esp(parent, cfg, sv):
    c = cfg["esp"]
    enabled = tk.BooleanVar(value=c["enabled"])

    section_header(parent, "ESP", enabled,
                   lambda v: (c.__setitem__("enabled", v), sv()))
    body = tk.Frame(parent, bg=PANEL); body.pack(fill="x", padx=20, pady=6)
    for label, field in [("Boxes",     "boxes"),
                         ("Skeletons", "skeletons"),
                         ("Distance",