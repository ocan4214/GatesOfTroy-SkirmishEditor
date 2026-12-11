"""
"Tweaks" tab: every setting in data/Tweaks.txt with the comment the developers wrote above it.

A setting is a line "KEY value". A commented-out setting ("// KEY 123") can be switched
on with its tick box, and a setting can be switched off the same way.
"""

import re
import tkinter as tk

from tkinter import ttk

from common import DIM, TEXT, TWEAKS
from datafile import split_lines
from ui_common import BORDER, CHANGED, GAP, MUTED, PAD, SURFACE, Card, DataTab, ScrollFrame, SearchEntry, entry, wrap_label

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
        card = Card(self.body, "Game tweaks (Tweaks.txt)")
        card.pack(fill="both", expand=True)
        top = tk.Frame(card.body, bg=SURFACE)
        top.pack(fill="x", pady=(0, PAD))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.fill())
        SearchEntry(top, self.search, "Search settings", width=28).pack(side="left")
        wrap_label(top, "Tick a setting to switch it on, untick to turn it into a comment. Most settings take "
                   "effect when the game starts.", font="Small").pack(side="left", fill="x", expand=True,
                                                                     padx=(PAD, 0))
        self.scroll = ScrollFrame(card.body)
        self.scroll.pack(fill="both", expand=True)
        self.scroll.inner.columnconfigure(1, weight=1)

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
            inner = self.scroll.inner
            if r:
                tk.Frame(inner, bg=BORDER, height=1).grid(row=2 * r - 1, column=0, columnspan=3, sticky="ew")
            chk = ttk.Checkbutton(inner, variable=on, style="Card.TCheckbutton", takefocus=False)
            chk.grid(row=2 * r, column=0, sticky="nw", pady=GAP)
            text = tk.Frame(inner, bg=SURFACE)
            text.grid(row=2 * r, column=1, sticky="ew", pady=GAP)
            key = tk.Label(text, text=e["key"], bg=SURFACE, anchor="w", font="Mono")
            key.pack(fill="x")
            if e["desc"]:
                wrap_label(text, e["desc"], fg=MUTED, font="Small").pack(fill="x")
            box = entry(inner, val, width=14, justify="left", font="Mono")
            box.grid(row=2 * r, column=2, sticky="ne", padx=(PAD, 2), pady=GAP)

            def paint(e=e, o=o, on=on, val=val, key=key, box=box):
                changed_v = val.get().strip() != o.get("value", val.get().strip())
                changed_on = on.get() != o.get("on", on.get())
                box.config(fg=CHANGED if changed_v else TEXT)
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
            tk.Label(self.scroll.inner, text="No setting matches.", bg=SURFACE, fg=DIM).grid(row=0, column=1,
                                                                                         sticky="w")

    def collect(self):
        return "".join(self.lines)

    def save(self):
        super().save()
        if hasattr(self.app, "on_tweaks_saved"):
            self.app.on_tweaks_saved()
