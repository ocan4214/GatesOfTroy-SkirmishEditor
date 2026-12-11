"""
"Buildings" tab: every value of every building in data/Buildings.txt.

A building is the block from its "Name" line to the next one. Every line that is not a
comment is shown as a key with one box per value, so costs, build time, slots, workers,
output, garrison, walls and so on can all be changed. Lists of nine numbers are labelled
with the nine resources.
"""

import re
import tkinter as tk

from common import DIM, GOLD, TEXT
from datafile import RESOURCES, data_path, replace_tokens, split_lines
from ui_common import (CHANGED, GAP, MUTED, PAD, SURFACE, Card, Cell, DataTab, ScrollFrame, SearchEntry, listbox,
                       split, wrap_label)

NAME = re.compile(r"^\s*Name\s+(\S+)")
HELP = {
    "NameID": "text number of the building's name",
    "Type": "what the building counts as",
    "AIWeighting": "how much the computer wants it, per AI type",
    "BuildingSlots": "building slots it adds to the city",
    "PopulationModifier": "population effect",
    "TechLevel": "technology needed",
    "RequiredBuilding": "must be built first",
    "Replaces": "the building this one upgrades",
    "CantBuildIfHave": "cannot be built next to this type",
    "MadeBy": "a culture that can build it",
    "NeedResLevel": "resource level the city needs",
    "CostToBuild": "cost to build",
    "CostPerTurn": "upkeep per turn",
    "SellPrice": "money back when sold",
    "BuildTime": "turns to build",
    "MaxWorkers": "most workers",
    "OutputPerWorker": "produced per worker each turn",
    "PercentageBonus": "% bonus to production",
    "GivesGarrisons": "1 = gives a free garrison",
    "Garrison": "garrison squad",
    "Walls": "wall level in siege battles",
    "ArmourBonusLevel": "armour upgrade level it gives",
    "ShotArmourBonusLevel": "shot armour upgrade level it gives",
    "DamageBonusLevel": "damage upgrade level it gives",
    "MoraleBonusLevel": "morale upgrade level it gives",
}


def parse_buildings(text):
    """Returns (lines, [(name, [line indexes of its value lines])])."""
    lines = split_lines(text)
    out = []
    for i, line in enumerate(lines):
        m = NAME.match(line)
        if m:
            out.append((m.group(1), []))
        elif out and line.strip() and not line.lstrip().startswith("//"):
            out[-1][1].append(i)
    return lines, out


def is_number(s):
    return bool(re.fullmatch(r"-?\d+(\.\d+)?", s))


class BuildingsTab(DataTab):
    FILE = data_path("Buildings.txt")

    def build(self):
        _, left, right = split(self.body, left_width=250)
        tk.Label(left.body, text="Buildings", bg=SURFACE, fg=TEXT, font="Heading", anchor="w").pack(fill="x")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.fill_list())
        SearchEntry(left.body, self.search, "Search buildings").pack(fill="x", pady=(GAP, 0))
        self.list = listbox(left.body)
        self.list.bind("<<ListboxSelect>>", lambda e: self.show())
        card = Card(right, None)
        card.pack(fill="both", expand=True, padx=(PAD, 0))
        self.title = tk.Label(card.body, text="", bg=SURFACE, fg=GOLD, font="Title", anchor="w")
        self.title.pack(fill="x")
        wrap_label(card.body, "Every value line of the building. Lists of nine numbers are in resource order: "
                   + ", ".join(RESOURCES) + ".").pack(fill="x", pady=(2, PAD))
        self.scroll = ScrollFrame(card.body, horizontal=True)
        self.scroll.pack(fill="both", expand=True)
        self.current = None

    def load(self):
        self.lines, self.blocks = parse_buildings(self.text)
        olines, oblocks = parse_buildings(self.orig)
        self.orig_map = {}
        for name, idx in oblocks:
            self.orig_map.setdefault(name, [olines[i].split() for i in idx])
        self.fill_list()

    def fill_list(self):
        q = self.search.get().lower()
        self.shown = [k for k, (name, _) in enumerate(self.blocks) if q in name.lower()]
        self.list.delete(0, "end")
        for n, k in enumerate(self.shown):
            self.list.insert("end", self.blocks[k][0])
            self.paint_item(n, k)
        if self.current in self.shown:
            self.list.selection_set(self.shown.index(self.current))
        elif self.shown:
            self.list.selection_set(0)
        self.show()

    def paint_item(self, n, k):
        self.list.itemconfigure(n, fg=CHANGED if self.changed(k) else TEXT, selectforeground=CHANGED
                                if self.changed(k) else TEXT)

    def changed(self, k):
        name, idx = self.blocks[k]
        return [self.lines[i].split() for i in idx] != self.orig_map.get(name)

    def show(self):
        s = self.list.curselection()
        if not s:
            return
        k = self.current = self.shown[s[0]]
        name, idx = self.blocks[k]
        self.title.config(text=name)
        self.scroll.clear()
        orig = self.orig_map.get(name, [])
        self.cells = []
        for r, i in enumerate(idx):
            toks = self.lines[i].split()
            otoks = orig[r] if r < len(orig) else []
            # a value line starts with its key; a lone file name (the graphic) has none
            keyed = not is_number(toks[0]) and not toks[0].lower().endswith(".pcx")
            key = toks[0] if keyed else ""
            vals = toks[1:] if keyed else toks
            ovals = (otoks[1:] if keyed else otoks)
            name_box = tk.Frame(self.scroll.inner, bg=SURFACE)
            name_box.grid(row=r, column=0, sticky="nw", pady=(0, GAP), padx=(0, PAD))
            tk.Label(name_box, text=key or "Graphic file", bg=SURFACE, fg=TEXT if key else DIM, anchor="w",
                     font="Mono" if key else "TkDefaultFont").pack(anchor="w")
            if key in HELP:
                tk.Label(name_box, text=HELP[key], bg=SURFACE, fg=MUTED, anchor="w", font="Small", justify="left",
                         wraplength=200).pack(anchor="w")
            row = tk.Frame(self.scroll.inner, bg=SURFACE)
            row.grid(row=r, column=1, sticky="nw", pady=(0, GAP))
            label_res = len(vals) == len(RESOURCES) and all(is_number(v) for v in vals)
            for c, v in enumerate(vals):
                ov = ovals[c] if c < len(ovals) else ""
                box = tk.Frame(row, bg=SURFACE)
                box.pack(side="left", padx=(0, 3))
                cell = Cell(box, v, ov, lambda cell, i=i, c=c, keyed=keyed, k=k: self.set(i, c, cell, keyed, k),
                            width=6 if is_number(v) else max(8, len(v) + 1), numeric=is_number(ov or v))
                cell.pack()
                self.cells.append(cell)
                if label_res:
                    tk.Label(box, text=RESOURCES[c], bg=SURFACE, fg=DIM, font="Tiny").pack()

    def set(self, i, c, cell, keyed, k):
        v = cell.var.get().strip()
        if not v or " " in v:
            return
        self.lines[i] = replace_tokens(self.lines[i], [v], start=c + (1 if keyed else 0))
        self.mark()
        s = self.list.curselection()
        if s and self.shown[s[0]] == k:
            self.paint_item(s[0], k)

    def collect(self):
        if any(not c.valid() for c in self.cells):
            return None
        return "".join(self.lines)
