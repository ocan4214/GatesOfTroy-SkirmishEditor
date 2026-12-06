"""
"Tweaks" tab: every setting in data/Tweaks.txt with the comment the developers wrote above it.

A setting is a line "KEY value". A commented-out setting ("// KEY 123") can be switched
on with its tick box, and a setting can be switched off the same way.
"""

import re
import tkinter as tk

from common import DIM, PANEL, TEXT, TWEAKS
from datafile import split_lines
from ui_common import CHANGED, FIELD_BG, DataTab, ScrollFrame, panel

ACTIVE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)([ \t]+)(\S[^\r\n]*?)([ \t]*)(\r?\n?)$")
OFF = re.compile(r"^(\s*)//[ \t]*([A-Za-z_][A-Za-z0-9_]*)([ \t]+)(-?\d[^\r\n]*?)([ \t]*)(\r?\n?)$")


def parse_tweaks(text):
    """Returns (lines, entries). Each entry: key, value, enabled, line index, description."""
    lines = split_lines(text)
    entries, notes = [], []
    for i, line in enumerate(lines):
        m = None if line.lstrip().startswith("//") else ACTIVE.match(line)
        off = None if m else OFF.match(line)
        if m or off:
            g = m or off
            desc = " ".join(notes)
            # settings listed one after another under one comment share it (AILEVEL0-4)
            if not desc and entries and entries[-1]["line"] == i - 1:
                desc = entries[-1]["desc"]
            entries.append({"key": g.group(2), "value": g.group(4), "on": bool(m), "line": i, "desc": desc})
            notes = []
            continue
        s = line.strip()
        if s.startswith("//"):
            notes.append(s.lstrip("/").strip())
        elif not s and notes and len(notes) > 3:
            notes = []  # a long comment block not attached to a setting
    return lines, entries


def build_line(old, value, on):
    m = ACTIVE.match(old) if not old.lstrip().startswith("//") else None
    m = m or OFF.match(old)
    indent, key, sep, _, trail, eol = m.groups()
    return f"{indent}{'' if on else '// '}{key}{sep}{value}{trail}{eol}"


class TweaksTab(DataTab):
    FILE = TWEAKS

    def build(self):
        box = panel(self.body, "Game tweaks (Tweaks.txt)", fill="both", expand=True)
        top = tk.Frame(box, bg=PANEL)
        top.pack(fill="x", pady=(4, 8))
        tk.Label(top, text="Search:", bg=PANEL, fg=TEXT).pack(side="left")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.fill())
        tk.Entry(top, textvariable=self.search, bg=FIELD_BG, fg=TEXT, insertbackground=TEXT, relief="flat",
                 width=24).pack(side="left", padx=6)
        tk.Label(top, bg=PANEL, fg=DIM, text="Tick a setting to switch it on, untick to turn it into a comment. "
                 "Most settings take effect when the game starts.").pack(side="left", padx=10)
        self.scroll = ScrollFrame(box)
        self.scroll.pack(fill="both", expand=True)

    def load(self):
        self.lines, self.entries = parse_tweaks(self.text)
        _, oentries = parse_tweaks(self.orig)
        self.orig_by_key = {}
        for e in oentries:
            self.orig_by_key.setdefault(e["key"], e)
        self.fill()

    def fill(self):
        self.scroll.clear()
        q = self.search.get().lower()
        self.rows = []
        r = 0
        for e in self.entries:
            if q and q not in e["key"].lower() and q not in e["desc"].lower():
                continue
            o = self.orig_by_key.get(e["key"], {})
            on = tk.BooleanVar(value=e["on"])
            val = tk.StringVar(value=e["value"])
            key = tk.Label(self.scroll.inner, text=e["key"], bg=PANEL, anchor="w", width=26,
                           font=("Consolas", 10))
            entry = tk.Entry(self.scroll.inner, textvariable=val, width=16, relief="flat", bg=FIELD_BG,
                             insertbackground=TEXT, font=("Consolas", 10))
            chk = tk.Checkbutton(self.scroll.inner, variable=on, bg=PANEL, activebackground=PANEL,
                                 selectcolor=FIELD_BG)
            chk.grid(row=r, column=0, sticky="w")
            key.grid(row=r, column=1, sticky="w")
            entry.grid(row=r, column=2, sticky="w", padx=6, pady=1)
            tk.Label(self.scroll.inner, text=e["desc"], bg=PANEL, fg=DIM, anchor="w", justify="left",
                     wraplength=640).grid(row=r, column=3, sticky="w")

            def paint(e=e, o=o, on=on, val=val, key=key, entry=entry):
                changed_v = val.get().strip() != o.get("value", val.get().strip())
                changed_on = on.get() != o.get("on", on.get())
                entry.config(fg=CHANGED if changed_v else TEXT)
                key.config(fg=CHANGED if changed_on or changed_v else (TEXT if on.get() else DIM))

            def changed(*_, e=e, on=on, val=val, paint=paint):
                v = val.get().strip()
                if not v:
                    return
                e["value"], e["on"] = v, on.get()
                self.lines[e["line"]] = build_line(self.lines[e["line"]], v, e["on"])
                paint()
                self.mark()

            val.trace_add("write", changed)
            on.trace_add("write", changed)
            paint()
            r += 1
        if not r:
            tk.Label(self.scroll.inner, text="No setting matches.", bg=PANEL, fg=DIM).grid(row=0, column=0)

    def collect(self):
        return "".join(self.lines)

    def save(self):
        super().save()
        if hasattr(self.app, "on_tweaks_saved"):
            self.app.on_tweaks_saved()
