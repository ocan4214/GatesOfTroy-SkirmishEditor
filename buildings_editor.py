"""
"Buildings" tab: every value of every building in data/Buildings.txt.

A building is the block from its "Name" line to the next one. Every line that is not a
comment is shown as a key with one box per value, so costs, build time, slots, workers,
output, garrison, walls and so on can all be changed. Lists of nine numbers are labelled
with the nine resources.
"""

import re
import tkinter as tk

from common import DIM, GOLD, PANEL, TEXT
from datafile import RESOURCES, data_path, replace_tokens, split_lines
from ui_common import FIELD_BG, Cell, DataTab, ScrollFrame, listbox, panel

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
        left = panel(self.body, "Buildings", side="left", fill="y")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.fill_list())
        tk.Entry(left, textvariable=self.search, bg=FIELD_BG, fg=TEXT, insertbackground=TEXT,
                 relief="flat").pack(fill="x", pady=(6, 0))
        self.list = listbox(left, width=26)
        self.list.bind("<<ListboxSelect>>", lambda e: self.show())
        right = panel(self.body, None, side="left", fill="both", expand=True, padx=(10, 0))
        self.title = tk.Label(right, text="", bg=PANEL, fg=GOLD, font=("Georgia", 15, "bold"))
        self.title.pack(anchor="w")
        tk.Label(right, bg=PANEL, fg=DIM, anchor="w", text=(
            "Every value line of the building. Lists of nine numbers are in resource order: "
            + ", ".join(RESOURCES) + ".")).pack(anchor="w", pady=(0, 8))
        self.scroll = ScrollFrame(right)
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
        for k in self.shown:
            name = self.blocks[k][0]
            self.list.insert("end", ("● " if self.changed(k) else "   ") + name)
        if self.current in self.shown:
            self.list.selection_set(self.shown.index(self.current))
        elif self.shown:
            self.list.selection_set(0)
        self.show()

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
            tk.Label(self.scroll.inner, text=key or "(file)", bg=PANEL, fg=TEXT if key else DIM, anchor="w",
                     width=20, font=("Consolas", 10)).grid(row=2 * r, column=0, sticky="nw", pady=(4, 0))
            row = tk.Frame(self.scroll.inner, bg=PANEL)
            row.grid(row=2 * r, column=1, sticky="w", pady=(4, 0))
            label_res = len(vals) == len(RESOURCES) and all(is_number(v) for v in vals)
            for c, v in enumerate(vals):
                ov = ovals[c] if c < len(ovals) else ""
                box = tk.Frame(row, bg=PANEL)
                box.pack(side="left", padx=1)
                cell = Cell(box, v, ov, lambda cell, i=i, c=c, keyed=keyed, k=k: self.set(i, c, cell, keyed, k),
                            width=6 if is_number(v) else max(8, len(v) + 1), numeric=is_number(ov or v))
                cell.pack()
                self.cells.append(cell)
                if label_res:
                    tk.Label(box, text=RESOURCES[c], bg=PANEL, fg=DIM, font=("Segoe UI", 7)).pack()
            if key in HELP:
                tk.Label(self.scroll.inner, text=HELP[key], bg=PANEL, fg=DIM, anchor="w").grid(
                    row=2 * r, column=2, sticky="nw", padx=8, pady=(4, 0))

    def set(self, i, c, cell, keyed, k):
        v = cell.var.get().strip()
        if not v or " " in v:
            return
        self.lines[i] = replace_tokens(self.lines[i], [v], start=c + (1 if keyed else 0))
        self.mark()
        s = self.list.curselection()
        if s and self.shown[s[0]] == k:
            name = self.blocks[k][0]
            self.list.delete(s[0])
            self.list.insert(s[0], ("● " if self.changed(k) else "   ") + name)
            self.list.selection_set(s[0])

    def collect(self):
        if any(not c.valid() for c in self.cells):
            return None
        return "".join(self.lines)
