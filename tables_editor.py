"""
Tabs for the game's number tables:

- "Combat modifiers" (CombatModifiers.csv): for each unit type, a 13 x 11 table of
  values against the 11 unit types.
- "Unit speeds" (UnitSpds.txt): campaign map movement points each unit type needs to
  cross each terrain type (1000 = cannot cross).
- "Formations" (formations.csv): the depth bonus and the grid of places of each formation.
"""

import tkinter as tk

from common import DIM, GOLD, TEXT
from datafile import TERRAIN_TYPES, data_path, replace_tokens, split_lines
from ui_common import (DANGER, GAP, PAD, SURFACE, Card, Cell, DataTab, Invalid, ScrollFrame, listbox, split,
                       wrap_label)


def strip_eol(line):
    return line.rstrip("\r\n")


def eol(line):
    return line[len(strip_eol(line)):]


def grid(parent, row_labels, col_labels, value, original, on_set, width=5, label_width=11):
    """Draws a table of Cells. value/original(r, c) give the text; on_set(r, c, text) stores it.
    Returns the cells as a dict {(r, c): Cell}."""
    cells = {}
    for c, name in enumerate(col_labels):
        tk.Label(parent, text=name, bg=SURFACE, fg=DIM, font="Caption", wraplength=70,
                 justify="center").grid(row=0, column=c + 1, padx=1, pady=(0, 4), sticky="s")
    for r, name in enumerate(row_labels):
        tk.Label(parent, text=name, bg=SURFACE, fg=TEXT, anchor="w", width=label_width).grid(
            row=r + 1, column=0, sticky="w", padx=(0, GAP))
        for c in range(len(col_labels)):
            v = value(r, c)
            if v is None:
                continue
            cell = Cell(parent, v, original(r, c), lambda cell, r=r, c=c: on_set(r, c, cell), width=width)
            cell.grid(row=r + 1, column=c + 1, padx=1, pady=1, sticky="ew")
            cells[(r, c)] = cell
    return cells


# ---------------------------------------------------------------- combat modifiers
def parse_combat(text):
    """Returns (unit types, {type: [line index of each of its 13 rows]}, lines)."""
    lines = split_lines(text)
    first = [i for i, l in enumerate(lines) if l.strip()]
    n_rows = int(lines[first[0]].split(",")[0])
    n_types = int(lines[first[1]].split(",")[0])
    start = first[2]
    types = [strip_eol(lines[start + k]).split(",")[0].strip() for k in range(n_types)]
    blocks = {}
    i = start + n_types
    for t in types:
        while strip_eol(lines[i]).split(",")[0].strip() != t:
            i += 1
        blocks[t] = list(range(i + 1, i + 1 + n_rows))
        i += 1 + n_rows
    return types, blocks, lines


class CombatTab(DataTab):
    FILE = data_path("CombatModifiers.csv")

    def build(self):
        _, left, right = split(self.body, left_width=200, min_left=150)
        tk.Label(left.body, text="Unit type", bg=SURFACE, fg=TEXT, font="Heading", anchor="w").pack(fill="x")
        self.list = listbox(left.body)
        self.list.bind("<<ListboxSelect>>", lambda e: self.show())
        card = Card(right, None)
        card.pack(fill="both", expand=True, padx=(PAD, 0))
        self.title = tk.Label(card.body, text="", bg=SURFACE, fg=GOLD, font="Title", anchor="w")
        self.title.pack(fill="x")
        wrap_label(card.body, (
            "Each column is the unit type it faces. The game does not document these numbers. The file "
            "declares 13 rows, the same as the 13 terrain types, so the rows carry the terrain names in the "
            "game's order; treat that as a likely reading, not a fact, and test changes in the arena.")
                   ).pack(fill="x", pady=(2, PAD))
        scroll = ScrollFrame(card.body, horizontal=True)
        scroll.pack(fill="both", expand=True)
        self.table = scroll.inner
        self.current = None

    def load(self):
        self.types, self.blocks, self.lines = parse_combat(self.text)
        try:
            _, self.oblocks, self.olines = parse_combat(self.orig)
        except (ValueError, IndexError):
            self.oblocks, self.olines = self.blocks, list(self.lines)
        self.list.delete(0, "end")
        for t in self.types:
            self.list.insert("end", t)
        sel = self.types.index(self.current) if self.current in self.types else 0
        self.list.selection_set(sel)
        self.show()

    def row(self, lines, blocks, t, r):
        return strip_eol(lines[blocks[t][r]]).split(",")

    def show(self):
        s = self.list.curselection()
        if not s:
            return
        t = self.current = self.types[s[0]]
        self.title.config(text=t)
        for w in self.table.winfo_children():
            w.destroy()
        n = len(self.blocks[t])
        labels = TERRAIN_TYPES[:n] + [f"Row {k + 1}" for k in range(len(TERRAIN_TYPES), n)]

        def value(r, c):
            row = self.row(self.lines, self.blocks, t, r)
            return row[c].strip() if c < len(row) else None

        def original(r, c):
            row = self.row(self.olines, self.oblocks, t, r)
            return row[c].strip() if c < len(row) else ""

        self.cells = grid(self.table, labels, self.types, value, original,
                          lambda r, c, cell: self.set(t, r, c, cell))

    def set(self, t, r, c, cell):
        i = self.blocks[t][r]
        row = strip_eol(self.lines[i]).split(",")
        row[c] = cell.var.get().strip()
        self.lines[i] = ",".join(row) + eol(self.lines[i])
        self.mark()

    def collect(self):
        for t in self.types:
            for i in self.blocks[t]:
                for v in strip_eol(self.lines[i]).split(","):
                    if v.strip() and not v.strip().lstrip("-").isdigit():
                        return None
        return "".join(self.lines)


# ---------------------------------------------------------------- unit speeds
def parse_speeds(text):
    """Returns (lines, [(line index, unit type)]) for the table rows of UnitSpds.txt."""
    lines = split_lines(text)
    rows = []
    for i, l in enumerate(lines):
        parts = l.split()
        if len(parts) > 2 and not l.lstrip().startswith("//") and all(p.lstrip("-").isdigit() for p in parts[1:]):
            rows.append((i, parts[0]))
    return lines, rows


class SpeedTab(DataTab):
    FILE = data_path("UnitSpds.txt")

    def build(self):
        card = Card(self.body, "Unit speeds on the campaign map")
        card.pack(fill="both", expand=True)
        wrap_label(card.body, (
            "Movement points a unit type needs to cross one tile of each terrain: lower is faster, and 1000 "
            "means it cannot cross. An army moves at the pace of its slowest unit type.")).pack(fill="x",
                                                                                              pady=(0, PAD))
        scroll = ScrollFrame(card.body, horizontal=True)
        scroll.pack(fill="both", expand=True)
        self.table = scroll.inner

    def load(self):
        self.lines, self.rows = parse_speeds(self.text)
        olines, orows = parse_speeds(self.orig)
        omap = {name: olines[i].split()[1:] for i, name in orows}
        for w in self.table.winfo_children():
            w.destroy()
        n = max((len(self.lines[i].split()) - 1 for i, _ in self.rows), default=0)
        cols = TERRAIN_TYPES[:n] + [f"Col {k + 1}" for k in range(len(TERRAIN_TYPES), n)]

        def value(r, c):
            v = self.lines[self.rows[r][0]].split()[1:]
            return v[c] if c < len(v) else None

        def original(r, c):
            v = omap.get(self.rows[r][1], [])
            return v[c] if c < len(v) else ""

        self.cells = grid(self.table, [name for _, name in self.rows], cols, value, original, self.set)

    def set(self, r, c, cell):
        i = self.rows[r][0]
        v = cell.var.get().strip()
        if v:
            self.lines[i] = replace_tokens(self.lines[i], [v], start=c + 1)
        self.mark()

    def collect(self):
        if any(not cell.valid() for cell in self.cells.values()):
            return None
        return "".join(self.lines)


# ---------------------------------------------------------------- formations
def parse_formations(text):
    """Returns (lines, [formation dict]) with the line numbers of each formation's parts."""
    lines = split_lines(text)
    out = []
    for i, l in enumerate(lines):
        low = l.lower()
        if "// width" in low and l.split(",")[0].strip().isdigit():
            try:
                w = int(l.split(",")[0])
                h = int(lines[i + 1].split(",")[0])
                comment = strip_eol(lines[i - 1]).strip().lstrip("/").split(",")[0].strip() if i else ""
                name = strip_eol(lines[i + 4]).split(",")[0].strip().strip("()") or comment
                out.append({"name": name, "comment": comment, "width": w, "height": h,
                            "depth": i + 2, "tooltip": i + 3, "rows": list(range(i + 5, i + 5 + h))})
            except (ValueError, IndexError):
                continue
    return lines, out


class FormationTab(DataTab):
    FILE = data_path("formations.csv")

    def build(self):
        _, left, right = split(self.body, left_width=230, min_left=160)
        tk.Label(left.body, text="Formation", bg=SURFACE, fg=TEXT, font="Heading", anchor="w").pack(fill="x")
        self.list = listbox(left.body)
        self.list.bind("<<ListboxSelect>>", lambda e: self.show())
        card = Card(right, None)
        card.pack(fill="both", expand=True, padx=(PAD, 0))
        right = card.body
        self.title = tk.Label(right, text="", bg=SURFACE, fg=GOLD, font="Title", anchor="w")
        self.title.pack(fill="x")
        self.sub = tk.Label(right, text="", bg=SURFACE, fg=DIM, anchor="w")
        self.sub.pack(fill="x")
        row = tk.Frame(right, bg=SURFACE)
        row.pack(anchor="w", pady=PAD)
        tk.Label(row, text="Depth bonus", bg=SURFACE, fg=TEXT).pack(side="left")
        self.depth_holder = tk.Frame(row, bg=SURFACE)
        self.depth_holder.pack(side="left", padx=GAP)
        tk.Label(row, text="extra punch for deep formations", bg=SURFACE, fg=DIM, font="Small").pack(side="left")
        wrap_label(right, (
            "The grid is the formation seen from above. Each number is a place for one man, filled in "
            "order from 0; -1 is an empty spot. Every number from 0 up must be used once.")
                   ).pack(fill="x", pady=(0, GAP))
        self.check = tk.Label(right, text="", bg=SURFACE, fg=DIM, anchor="w")
        self.check.pack(side="bottom", fill="x", pady=(GAP, 0))
        self.scroll = ScrollFrame(right, horizontal=True)
        self.scroll.pack(fill="both", expand=True)
        self.current = None

    def load(self):
        self.lines, self.forms = parse_formations(self.text)
        olines, oforms = parse_formations(self.orig)
        self.olines = olines
        self.oforms = oforms if len(oforms) == len(self.forms) else []
        self.list.delete(0, "end")
        names = [f["name"] for f in self.forms]
        for f in self.forms:
            self.list.insert("end", f["name"] if f["name"] != "Crescent" else f["comment"])
        sel = names.index(self.current) if self.current in names else 0
        self.list.selection_set(sel)
        self.show()

    def show(self):
        s = self.list.curselection()
        if not s:
            return
        f = self.forms[s[0]]
        self.current = f["name"]
        o = self.oforms[s[0]] if self.oforms else None
        self.title.config(text=f["name"])
        self.sub.config(text=f"{f['comment']}, {f['width']} wide and {f['height']} deep")
        for w in self.depth_holder.winfo_children():
            w.destroy()
        od = strip_eol(self.olines[o["depth"]]).split(",")[0].strip() if o else ""
        self.depth = Cell(self.depth_holder, strip_eol(self.lines[f["depth"]]).split(",")[0].strip(), od,
                          lambda cell: self.set_depth(f, cell))
        self.depth.pack()
        self.scroll.clear()

        def value(r, c):
            row = strip_eol(self.lines[f["rows"][r]]).split(",")
            return row[c].strip() if c < len(row) and row[c].strip() else None

        def original(r, c):
            if not o or r >= len(o["rows"]):
                return ""
            row = strip_eol(self.olines[o["rows"][r]]).split(",")
            return row[c].strip() if c < len(row) else ""

        self.cells = grid(self.scroll.inner, [f"{r + 1}" for r in range(f["height"])],
                          [str(c + 1) for c in range(f["width"])], value, original,
                          lambda r, c, cell: self.set_cell(f, r, c, cell), width=4, label_width=3)
        self.recheck(f)

    def set_depth(self, f, cell):
        i = f["depth"]
        row = strip_eol(self.lines[i]).split(",")
        row[0] = cell.var.get().strip()
        self.lines[i] = ",".join(row) + eol(self.lines[i])
        self.mark()

    def set_cell(self, f, r, c, cell):
        i = f["rows"][r]
        row = strip_eol(self.lines[i]).split(",")
        row[c] = cell.var.get().strip()
        self.lines[i] = ",".join(row) + eol(self.lines[i])
        self.mark()
        self.recheck(f)

    def slots(self, f):
        out = []
        for i in f["rows"]:
            for v in strip_eol(self.lines[i]).split(",")[:f["width"]]:
                v = v.strip()
                if v.lstrip("-").isdigit() and int(v) >= 0:
                    out.append(int(v))
        return out

    def problem(self, f):
        s = self.slots(f)
        if len(s) != len(set(s)):
            return "some place numbers are used twice"
        if s and sorted(s) != list(range(len(s))):
            return f"place numbers should run from 0 to {len(s) - 1} with no gaps"
        return None

    def recheck(self, f):
        p = self.problem(f)
        n = len(self.slots(f))
        if p and self.unchanged(self.forms.index(f), f):
            self.check.config(text=f"{n} places.  Note: {p}, as in the game's original file.", fg=DIM)
            return
        self.check.config(text=f"{n} places." + (f"  Problem: {p}." if p else ""),
                          fg=DANGER if p else DIM)

    def unchanged(self, k, f):
        if not self.oforms:
            return False
        o = self.oforms[k]
        return [self.lines[i] for i in f["rows"]] == [self.olines[i] for i in o["rows"]]

    def collect(self):
        for k, f in enumerate(self.forms):
            p = None if self.unchanged(k, f) else self.problem(f)  # some originals break the rule
            if p:
                raise Invalid(f"Formation {f['name']}: {p}.")
        if not self.depth.valid() or any(not c.valid() for c in self.cells.values()):
            return None
        return "".join(self.lines)
