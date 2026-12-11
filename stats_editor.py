"""
"Unit stats" tab: edit each squad's numbers in data/Squads.txt.

Covers the general values, cost and upkeep, melee, missile, morale, leader
values, the building that unlocks the unit, and the four building upgrade
lines (armour, shot armour, damage, morale) with their level 1-4 bonuses.
Changes are kept in memory until "Save to game"; the first save makes a
backup (Squads.txt.arena_backup) that "Restore original" copies back.
"""

import os
import re
import tkinter as tk
from tkinter import messagebox, ttk

from common import BG, BUILD, CARD_H, CARD_W, DATA, DIM, GOLD, MEN_MAX, TEXT, pretty, read_text
from squads_file import SquadFile
from ui_common import (BAD, CHANGED, FIELD_BG, GAP, PAD, SUNKEN, SURFACE, ActionBar, Card, Masonry, ScrollFrame,
                       SearchEntry, button, entry, split, wrap_label)

SQUADS = os.path.join(DATA, "Squads.txt")

from datafile import RESOURCES  # noqa: E402  (the order the game really uses)

# (key, label, kind) - kind: int, type, building, flag
GROUPS = [
    ("General", [
        ("Type", "Unit type", "type"),
        ("Men", "Men", "int"),
        ("Rating", "Rating (AI value)", "int"),
        ("BattleRating", "Battle rating", "int"),
        ("Speed", "Speed", "int"),
        ("SpeedVariance", "Speed variance", "int"),
        ("ScoutValue", "Scout value", "int"),
        ("Training", "Training", "int"),
    ]),
    ("Melee", [
        ("ChanceToHit", "Chance to hit", "int"),
        ("Damage", "Damage", "int"),
        ("Agility", "Agility", "int"),
        ("Armour", "Armour", "int"),
        ("ShotArmour", "Shot armour (vs missiles)", "int"),
        ("DisorderPenalty", "Disorder penalty", "int"),
        ("TrampleScale", "Trample scale", "int"),
    ]),
    ("Missile", [
        ("CanShoot", "Can shoot", "flag"),
        ("FireRate", "Fire rate", "int"),
        ("NumShots", "Number of shots", "int"),
        ("MinRange", "Min range", "int"),
        ("MaxRange", "Max range", "int"),
        ("ShotDamage", "Shot damage", "int"),
    ]),
    ("Morale", [
        ("Discipline", "Discipline", "int"),
        ("PanicEffector", "Panic effector", "int"),
        ("PanicLimit", "Panic limit", "int"),
        ("KillEqualizer", "Kill equalizer", "int"),
        ("RunFactor", "Run factor", "int"),
        ("RoutFactor", "Rout factor", "int"),
        ("Retreating", "Retreating", "int"),
    ]),
    ("Leader", [
        ("LeaderRadius", "Leader radius", "int"),
        ("LeaderBonus", "Leader bonus", "int"),
    ]),
]

# (label, building key, bonus key)
UPGRADES = [
    ("Armour", "ArmourBonusBuilding", "ARMOURBONUS"),
    ("Shot armour", "ShotArmourBonusBuilding", "SHOTARMOURBONUS"),
    ("Damage", "DamageBonusBuilding", "DAMAGEBONUS"),
    ("Morale", "MoraleBonusBuilding", "MORALEBONUS"),
]


def building_names():
    """Building names from Buildings.txt, plus their families without the level digit."""
    names = set()
    for line in read_text(os.path.join(DATA, "Buildings.txt")).splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "Name":
            names.add(parts[1])
            names.add(re.sub(r"\d+$", "", parts[1]))
    return names


class Field:
    """One editable value: an Entry (or Combobox / Checkbutton) bound to a line of Squads.txt."""

    def __init__(self, editor, key, index=0, count=1, kind="int"):
        self.editor, self.key, self.index, self.count, self.kind = editor, key, index, count, kind
        self.var = tk.BooleanVar() if kind == "flag" else tk.StringVar()
        self.var.trace_add("write", self.on_change)
        self.widget = None
        self.present = False
        self.original = None

    def make(self, parent, width=7, values=None):
        if self.kind == "flag":
            self.widget = ttk.Checkbutton(parent, variable=self.var, style="Card.TCheckbutton", takefocus=False)
        elif self.kind in ("type", "building"):
            self.widget = ttk.Combobox(parent, textvariable=self.var, values=values or [], width=width)
        else:
            self.widget = entry(parent, self.var, width=width)
        return self.widget

    # -- file <-> widget
    def read(self, sf, name):
        if self.kind == "flag":
            return sf.get_flag(name, self.key)
        vals = sf.get(name, self.key, self.count)
        return None if vals is None else vals[self.index]

    def load(self, name):
        value = self.read(self.editor.sf, name)
        self.original = self.read(self.editor.base, name) if name in self.editor.base.blocks else value
        self.present = value is not None
        if self.kind == "flag":
            self.var.set(bool(value))
        else:
            self.var.set("" if value is None else value)
        self.widget.configure(state="normal" if self.present else "disabled")
        self.paint()

    def on_change(self, *_):
        ed = self.editor
        if ed.loading or not ed.current or not self.present:
            return
        if self.kind == "flag":
            ed.sf.set_flag(ed.current, self.key, self.var.get())
        else:
            v = self.var.get().strip()
            if self.kind == "int" and not re.fullmatch(r"-?\d+", v):
                self.widget.configure(bg=BAD)
                return
            if self.key == "Men" and not 1 <= int(v) <= MEN_MAX:
                self.widget.configure(bg=BAD)
                ed.bar.set(f"Men must be 1-{MEN_MAX}: bigger squads can crash the game.", CHANGED)
                return
            if not v or " " in v:
                return
            vals = ed.sf.get(ed.current, self.key, self.count)
            vals[self.index] = v
            ed.sf.set(ed.current, self.key, vals)
        self.paint()
        ed.after_edit()

    def paint(self):
        if self.kind == "flag" or not self.present:
            return
        changed = str(self.var.get()).strip() != str(self.original)
        if self.kind == "int":
            self.widget.configure(bg=FIELD_BG, fg=CHANGED if changed else TEXT)
        else:
            self.widget.configure(style="Changed.TCombobox" if changed else "TCombobox")


class StatsEditor(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=BG, padx=10, pady=10)
        self.app = app
        self.sf = SquadFile(SQUADS)
        self.base = SquadFile(self.sf.backup) if self.sf.has_backup() else SquadFile(SQUADS)
        self.loading = False
        self.current = None
        self.fields = []
        self.thumbs = {}

        types = sorted(set(self.sf.values_of("Type")))
        buildings = sorted(building_names() | set(self.sf.values_of("RequiredBuilding")))
        families = sorted(set(self.sf.values_of("ArmourBonusBuilding") + self.sf.values_of("DamageBonusBuilding") +
                              self.sf.values_of("ShotArmourBonusBuilding") + self.sf.values_of("MoraleBonusBuilding"))
                          | {re.sub(r"\d+$", "", b) for b in buildings})

        _, left, right = split(self, left_width=290, min_left=220, min_right=420)

        # ---- left: unit list
        tk.Label(left.body, text="Units", bg=SURFACE, fg=TEXT, font="Heading", anchor="w").pack(fill="x")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.fill_list())
        SearchEntry(left.body, self.search, "Search units").pack(fill="x", pady=(GAP, 0))
        style = ttk.Style(self)
        style.configure("Units.Treeview", rowheight=56)
        holder = tk.Frame(left.body, bg=SUNKEN, highlightthickness=1, highlightbackground="#3b3427")
        holder.pack(fill="both", expand=True, pady=(GAP, 0))
        self.tree = ttk.Treeview(holder, show="tree", style="Units.Treeview", selectmode="browse")
        self.tree.column("#0", width=200)
        self.tree.tag_configure("changed", foreground=CHANGED)
        sb = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.select(self.tree.selection()[0]
                                                                   if self.tree.selection() else None))

        # ---- bottom bar
        self.bar = ActionBar(right)
        self.bar.pack(side="bottom", fill="x", pady=(PAD, 0))
        self.bar.button("Save to game", self.save, primary=True)
        self.bar.button("Discard changes", self.discard)
        self.bar.button("Restore original Squads.txt", self.restore, style="Danger.TButton")

        # ---- right: header + form
        head = Card(right, None)
        head.pack(fill="x", padx=(PAD, 0))
        self.head_canvas = tk.Canvas(head.body, width=CARD_W + BUILD + GAP, height=CARD_H, bg=SURFACE,
                                     highlightthickness=0)
        self.head_canvas.pack(side="left")
        info = tk.Frame(head.body, bg=SURFACE)
        info.pack(side="left", fill="both", expand=True, padx=(PAD, 0))
        self.title = tk.Label(info, text="", bg=SURFACE, fg=GOLD, font="Title", anchor="w")
        self.title.pack(fill="x")
        self.subtitle = wrap_label(info, "", fg=DIM)
        self.subtitle.pack(fill="x", pady=(2, 0))
        unit_tools = tk.Frame(info, bg=SURFACE)
        unit_tools.pack(fill="x", pady=(GAP, 0))
        button(unit_tools, "Reset this unit", self.reset_unit).pack(side="left")
        button(unit_tools, "Scale men...", self.scale_men_dialog).pack(side="left", padx=(GAP // 2, 0))

        scroll = ScrollFrame(right, bg=BG)
        scroll.pack(fill="both", expand=True, pady=(PAD, 0))
        form = Masonry(scroll.inner, min_col=275, max_cols=4)
        form.pack(fill="x", padx=(PAD, 2))

        def group(title):
            g = Card(form, title)
            form.add(g)
            g.body.columnconfigure(0, weight=1)
            return g.body

        def simple_group(title, items):
            g = group(title)
            for r, (key, label, kind) in enumerate(items):
                tk.Label(g, text=label, bg=SURFACE, fg=TEXT, anchor="w").grid(row=r, column=0, sticky="w", pady=2)
                f = Field(self, key, kind=kind)
                f.make(g, width=11 if kind == "type" else 7, values=types).grid(row=r, column=1, sticky="e",
                                                                                padx=(GAP, 0), pady=2)
                self.fields.append(f)

        groups = dict(GROUPS)
        simple_group("General", groups["General"])
        simple_group("Melee", groups["Melee"])
        simple_group("Morale", groups["Morale"])

        g = group("Buildings")
        for c in range(4):
            g.columnconfigure(c, weight=1, uniform="lv")
        tk.Label(g, text="Required to recruit", bg=SURFACE, fg=DIM, font="Small", anchor="w").grid(
            row=0, column=0, columnspan=4, sticky="w")
        f = Field(self, "RequiredBuilding", kind="building")
        f.make(g, width=20, values=buildings).grid(row=1, column=0, columnspan=4, sticky="we", pady=(2, PAD))
        self.fields.append(f)
        row = 2
        for label, bkey, lkey in UPGRADES:
            tk.Label(g, text=label + " upgrade, levels 1-4", bg=SURFACE, fg=DIM, font="Small",
                     anchor="w").grid(row=row, column=0, columnspan=4, sticky="w")
            f = Field(self, bkey, kind="building")
            f.make(g, width=20, values=families).grid(row=row + 1, column=0, columnspan=4, sticky="we", pady=(2, 0))
            self.fields.append(f)
            for lv in range(1, 5):
                f = Field(self, f"{lkey} {lv}")
                f.make(g, width=4).grid(row=row + 2, column=lv - 1, sticky="we", padx=(0 if lv == 1 else 4, 0),
                                        pady=(4, PAD))
                self.fields.append(f)
            row += 3

        simple_group("Missile", groups["Missile"])

        g = group("Cost and upkeep per turn")
        tk.Label(g, text="Cost", bg=SURFACE, fg=DIM, font="Small").grid(row=0, column=1, sticky="e")
        tk.Label(g, text="Upkeep", bg=SURFACE, fg=DIM, font="Small").grid(row=0, column=2, sticky="e")
        for r, res in enumerate(RESOURCES, start=1):
            tk.Label(g, text=res, bg=SURFACE, fg=TEXT, anchor="w").grid(row=r, column=0, sticky="w", pady=2)
            for c, key in ((1, "Cost"), (2, "Maintenance")):
                f = Field(self, key, index=r - 1, count=len(RESOURCES))
                f.make(g, width=6).grid(row=r, column=c, padx=(GAP, 0), pady=2, sticky="e")
                self.fields.append(f)

        simple_group("Leader", groups["Leader"])

        self.fill_list()
        first = self.tree.get_children()
        if first:
            self.tree.selection_set(first[0])

    # ------------------------------------------------------------ list
    def thumb(self, name):
        if name not in self.thumbs:
            icon_id = (self.sf.get(name, "IconID") or [""])[0]
            img = self.app.icons.get("build", icon_id)
            self.thumbs[name] = img.subsample(2) if img else None
        return self.thumbs[name]

    def unit_changed(self, name):
        if name not in self.base.blocks:
            return True
        a, b = self.sf.blocks[name]
        c, d = self.base.blocks[name]
        return self.sf.lines[a:b + 1] != self.base.lines[c:d + 1]

    def label_for(self, name):
        t = (self.sf.get(name, "Type") or ["?"])[0]
        return f"  {pretty(name)}\n  {t}"

    def tags_for(self, name):
        return ("changed",) if self.unit_changed(name) else ()

    def fill_list(self):
        f = self.search.get().lower()
        self.tree.delete(*self.tree.get_children())
        for name in self.sf.order:
            if f and f not in name.lower() and f not in pretty(name).lower():
                continue
            img = self.thumb(name)
            kw = {"image": img} if img else {}
            self.tree.insert("", "end", iid=name, text=self.label_for(name), tags=self.tags_for(name), **kw)
        if self.current and self.tree.exists(self.current):
            self.tree.selection_set(self.current)

    # ------------------------------------------------------------ editing
    def select(self, name):
        if not name:
            return
        self.current = name
        self.loading = True
        try:
            for f in self.fields:
                f.load(name)
        finally:
            self.loading = False
        self.draw_header()
        self.update_status()

    def draw_header(self):
        name = self.current
        c = self.head_canvas
        c.delete("all")
        icon_id = (self.sf.get(name, "IconID") or [""])[0]
        card = self.app.icons.get("card", icon_id)
        build = self.app.icons.get("build", icon_id)
        if card:
            c.create_image(0, 0, image=card, anchor="nw")
        if build:
            c.create_image(CARD_W + 8, 0, image=build, anchor="nw")
        self.title.config(text=pretty(name))
        a, b = self.sf.blocks[name]
        made_by = [l.split()[1] for l in self.sf.lines[a:b + 1] if l.split()[:1] == ["MadeBy"] and len(l.split()) > 1]
        sid = (self.sf.get(name, "ID") or ["?"])[0]
        self.subtitle.config(text=f"Squad ID {sid}, internal name {name}\n"
                                  f"Recruited by {', '.join(made_by) if made_by else 'no culture (events and scenarios only)'}")

    def after_edit(self):
        if self.tree.exists(self.current):
            self.tree.item(self.current, text=self.label_for(self.current), tags=self.tags_for(self.current))
        self.update_status()

    def update_status(self):
        n = sum(1 for name in self.sf.order if self.unit_changed(name))
        changed = {0: "All units match the original game file.", 1: "1 unit differs from the original game file."}
        text = changed.get(n, f"{n} units differ from the original game file.")
        self.bar.set(("Unsaved changes. " if self.sf.dirty else "") + text, CHANGED if self.sf.dirty else DIM)

    # ------------------------------------------------------------ actions
    def save(self):
        if not self.sf.dirty:
            self.bar.set("Nothing to save.")
            return
        self.sf.save()
        self.app.on_stats_saved()
        self.update_status()
        messagebox.showinfo("Saved", "Squads.txt has been saved.\n\n"
                                     "Restart the game for the changes to take effect. "
                                     "They apply to every map and campaign, not only the arena.")

    def discard(self):
        self.sf.reload()
        self.fill_list()
        self.select(self.current)

    def reset_unit(self):
        name = self.current
        if not name or name not in self.base.blocks:
            return
        a, b = self.sf.blocks[name]
        c, d = self.base.blocks[name]
        if b - a != d - c:
            messagebox.showwarning("Cannot reset", "This unit's block has a different shape in the original file.")
            return
        if self.sf.lines[a:b + 1] != self.base.lines[c:d + 1]:
            self.sf.lines[a:b + 1] = self.base.lines[c:d + 1]
            self.sf.dirty = True
        self.select(name)
        self.after_edit()

    def restore(self):
        if not self.sf.has_backup():
            messagebox.showinfo("Restore", "Squads.txt has not been changed by this editor yet.")
            return
        if not messagebox.askyesno("Restore original",
                                   "Copy the original Squads.txt back over the game file? "
                                   "All saved stat changes will be lost."):
            return
        self.sf.restore_original()
        self.app.on_stats_saved()
        self.fill_list()
        self.select(self.current)

    def scale_men(self, factor, names, skip_heroes=True):
        """Multiplies Men for the given units; returns how many were changed."""
        changed = 0
        for name in names:
            men = self.sf.get(name, "Men")
            if not men or not men[0].isdigit():
                continue
            if skip_heroes and (self.sf.get(name, "Type") or [""])[0] == "Hero":
                continue
            new = max(1, min(MEN_MAX, round(int(men[0]) * factor)))
            if new != int(men[0]):
                self.sf.set(name, "Men", [str(new)])
                changed += 1
        return changed

    def scale_men_dialog(self):
        win = tk.Toplevel(self, bg=SURFACE, padx=PAD * 2, pady=PAD * 2)
        win.title("Scale men per squad")
        win.transient(self.winfo_toplevel())
        win.resizable(False, False)
        tk.Label(win, text="Scale men per squad", bg=SURFACE, fg=TEXT, font="Heading").pack(anchor="w")
        tk.Label(win, text="Multiplies Men in Squads.txt. Nothing is written until you press Save to game.",
                 bg=SURFACE, fg=DIM, font="Small").pack(anchor="w", pady=(2, PAD))

        row = tk.Frame(win, bg=SURFACE)
        row.pack(anchor="w")
        tk.Label(row, text="Factor", bg=SURFACE, fg=TEXT).pack(side="left")
        factor = tk.StringVar(value="2")
        e = entry(row, factor, width=6)
        e.pack(side="left", padx=GAP)
        tk.Label(row, text="2 doubles, 1.5 adds half, 0.5 halves", bg=SURFACE, fg=DIM, font="Small").pack(side="left")

        scope = tk.StringVar(value="all")
        opts = tk.Frame(win, bg=SURFACE)
        opts.pack(anchor="w", pady=(PAD, 0))
        ttk.Radiobutton(opts, text="All units", value="all", variable=scope, style="Card.TRadiobutton").pack(
            anchor="w", pady=2)
        ttk.Radiobutton(opts, text=f"Only {pretty(self.current or '')}", value="one", variable=scope,
                        style="Card.TRadiobutton").pack(anchor="w", pady=2)
        skip = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Skip heroes and leaders (type Hero)", variable=skip,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(GAP, 2))
        tk.Label(win, text=f"Squads are capped at {MEN_MAX} men, because bigger ones can crash the game. "
                           "More soldiers on screen can also make large battles slow.",
                 bg=SURFACE, fg=DIM, font="Small", justify="left", wraplength=380).pack(anchor="w", pady=(PAD, 0))

        def apply():
            try:
                f = float(factor.get().replace(",", "."))
                if f <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Invalid factor", "Enter a number greater than 0, such as 2 or 1.5.",
                                       parent=win)
                return
            names = self.sf.order if scope.get() == "all" else [self.current]
            n = self.scale_men(f, names, skip.get())
            win.destroy()
            self.fill_list()
            self.select(self.current)
            self.bar.set(f"Men changed for {n} unit(s). Press \"Save to game\" to write Squads.txt.", CHANGED)

        buttons = tk.Frame(win, bg=SURFACE)
        buttons.pack(fill="x", pady=(PAD * 2, 0))
        button(buttons, "Apply", apply, primary=True).pack(side="right")
        button(buttons, "Cancel", win.destroy).pack(side="right", padx=(0, GAP // 2))
        win.bind("<Return>", lambda ev: apply())
        win.bind("<Escape>", lambda ev: win.destroy())
        e.focus_set()
        e.select_range(0, "end")
        # centre the dialog over the main window
        top = self.winfo_toplevel()
        win.update_idletasks()
        x = top.winfo_rootx() + (top.winfo_width() - win.winfo_width()) // 2
        y = top.winfo_rooty() + (top.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
        win.grab_set()

    def has_unsaved(self):
        return self.sf.dirty
