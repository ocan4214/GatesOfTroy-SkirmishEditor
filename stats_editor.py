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

from common import BG, BUILD, CARD_H, CARD_W, DATA, DIM, GOLD, MEN_MAX, PANEL, TEXT, pretty, read_text
from squads_file import SquadFile

SQUADS = os.path.join(DATA, "Squads.txt")
FIELD_BG = "#3a3226"
CHANGED = "#f0c040"  # value differs from the original game file

RESOURCES = ["Gold", "Food", "Wood", "Build. mat.", "Copper", "Tin", "Horses", "Gems", "Inc"]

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
            self.widget = tk.Checkbutton(parent, variable=self.var, bg=PANEL, fg=TEXT, selectcolor=FIELD_BG,
                                         activebackground=PANEL)
        elif self.kind in ("type", "building"):
            self.widget = ttk.Combobox(parent, textvariable=self.var, values=values or [], width=width)
        else:
            self.widget = tk.Entry(parent, textvariable=self.var, width=width, bg=FIELD_BG, fg=TEXT,
                                   insertbackground=TEXT, relief="flat", justify="right",
                                   disabledbackground="#241f17")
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
                self.widget.configure(bg="#6a2a20")
                return
            if self.key == "Men" and not 1 <= int(v) <= MEN_MAX:
                self.widget.configure(bg="#6a2a20")
                ed.status.config(text=f"Men must be 1-{MEN_MAX}: bigger squads can crash the game.", fg=CHANGED)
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
        else:  # ttk.Combobox has no colour options; mark the change with a font
            self.widget.configure(font=("Segoe UI", 9, "bold") if changed else ("Segoe UI", 9))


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

        # ---- left: unit list
        left = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=GOLD, padx=8, pady=8)
        left.pack(side="left", fill="y")
        tk.Label(left, text="Units", bg=PANEL, fg=GOLD, font=("Georgia", 13, "bold")).pack(anchor="w")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.fill_list())
        tk.Entry(left, textvariable=self.search, bg=FIELD_BG, fg=TEXT, insertbackground=TEXT,
                 relief="flat").pack(fill="x", pady=6)
        style = ttk.Style(self)
        style.configure("Units.Treeview", background="#0f0d0a", fieldbackground="#0f0d0a", foreground=TEXT,
                        rowheight=56, borderwidth=0)
        style.map("Units.Treeview", background=[("selected", "#5a4520")])
        holder = tk.Frame(left, bg=PANEL)
        holder.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(holder, show="tree", style="Units.Treeview", selectmode="browse")
        self.tree.column("#0", width=250)
        sb = tk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.select(self.tree.selection()[0]
                                                                   if self.tree.selection() else None))

        # ---- right: header + form
        right = tk.Frame(self, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))

        head = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=GOLD, padx=10, pady=8)
        head.pack(fill="x")
        self.head_canvas = tk.Canvas(head, width=CARD_W + BUILD + 8, height=CARD_H, bg=PANEL, highlightthickness=0)
        self.head_canvas.pack(side="left")
        info = tk.Frame(head, bg=PANEL)
        info.pack(side="left", fill="both", expand=True, padx=12)
        self.title = tk.Label(info, text="", bg=PANEL, fg=GOLD, font=("Georgia", 16, "bold"), anchor="w")
        self.title.pack(fill="x")
        self.subtitle = tk.Label(info, text="", bg=PANEL, fg=DIM, anchor="w", justify="left", wraplength=760)
        self.subtitle.pack(fill="x", pady=(4, 0))

        form = tk.Frame(right, bg=BG)
        form.pack(fill="both", expand=True, pady=(10, 0))
        cols = [tk.Frame(form, bg=BG) for _ in range(4)]
        for i, c in enumerate(cols):
            c.pack(side="left", fill="both", expand=True, padx=(0 if i == 0 else 8, 0))

        def group(parent, title):
            g = tk.LabelFrame(parent, text=" " + title + " ", bg=PANEL, fg=GOLD, font=("Georgia", 11, "bold"),
                              bd=1, relief="solid", padx=8, pady=6)
            g.pack(fill="x", pady=(0, 8))
            return g

        def simple_group(parent, title, items):
            g = group(parent, title)
            for r, (key, label, kind) in enumerate(items):
                tk.Label(g, text=label, bg=PANEL, fg=TEXT, anchor="w").grid(row=r, column=0, sticky="w", pady=1)
                f = Field(self, key, kind=kind)
                f.make(g, width=12 if kind == "type" else 7, values=types).grid(row=r, column=1, sticky="e", padx=(8, 0))
                self.fields.append(f)
            g.columnconfigure(0, weight=1)

        groups = dict(GROUPS)
        simple_group(cols[0], "General", groups["General"])

        g = group(cols[0], "Cost / upkeep per turn")
        tk.Label(g, text="", bg=PANEL).grid(row=0, column=0)
        tk.Label(g, text="Cost", bg=PANEL, fg=DIM).grid(row=0, column=1)
        tk.Label(g, text="Upkeep", bg=PANEL, fg=DIM).grid(row=0, column=2)
        for r, res in enumerate(RESOURCES, start=1):
            tk.Label(g, text=res, bg=PANEL, fg=TEXT, anchor="w").grid(row=r, column=0, sticky="w")
            for c, key in ((1, "Cost"), (2, "Maintenance")):
                f = Field(self, key, index=r - 1, count=len(RESOURCES))
                f.make(g, width=6).grid(row=r, column=c, padx=(6, 0), pady=1)
                self.fields.append(f)
        g.columnconfigure(0, weight=1)

        simple_group(cols[1], "Melee", groups["Melee"])
        simple_group(cols[1], "Missile", groups["Missile"])
        simple_group(cols[2], "Morale", groups["Morale"])
        simple_group(cols[2], "Leader", groups["Leader"])

        g = group(cols[3], "Buildings")
        tk.Label(g, text="Required to recruit", bg=PANEL, fg=TEXT, anchor="w").grid(row=0, column=0, columnspan=5,
                                                                                    sticky="w")
        f = Field(self, "RequiredBuilding", kind="building")
        f.make(g, width=26, values=buildings).grid(row=1, column=0, columnspan=5, sticky="we", pady=(0, 8))
        self.fields.append(f)
        row = 2
        for label, bkey, lkey in UPGRADES:
            tk.Label(g, text=label + " upgrades from", bg=PANEL, fg=TEXT, anchor="w").grid(
                row=row, column=0, columnspan=5, sticky="w")
            f = Field(self, bkey, kind="building")
            f.make(g, width=26, values=families).grid(row=row + 1, column=0, columnspan=5, sticky="we")
            self.fields.append(f)
            tk.Label(g, text="Lv 1-4", bg=PANEL, fg=DIM).grid(row=row + 2, column=0, sticky="w")
            for lv in range(1, 5):
                f = Field(self, f"{lkey} {lv}")
                f.make(g, width=5).grid(row=row + 2, column=lv, padx=(4, 0), pady=(2, 8))
                self.fields.append(f)
            row += 3
        g.columnconfigure(0, weight=1)

        # ---- bottom bar
        bottom = tk.Frame(right, bg=BG)
        bottom.pack(side="bottom", fill="x")
        self.status = tk.Label(bottom, text="", bg=BG, fg=TEXT, anchor="w")
        self.status.pack(side="left")

        def btn(text, cmd, primary=False):
            b = tk.Button(bottom, text=text, command=cmd, relief="flat", padx=12, pady=6,
                          bg=GOLD if primary else FIELD_BG, fg="#1e1a14" if primary else TEXT,
                          activebackground="#e0bb63", font=("Segoe UI", 10, "bold" if primary else "normal"))
            b.pack(side="right", padx=3)

        btn("Save to game", self.save, primary=True)
        btn("Discard unsaved changes", self.discard)
        btn("Restore original Squads.txt", self.restore)
        btn("Reset this unit", self.reset_unit)
        btn("Scale men...", self.scale_men_dialog)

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
        mark = "  ●" if self.unit_changed(name) else ""
        return f"  {pretty(name)}{mark}\n  {t}"

    def fill_list(self):
        f = self.search.get().lower()
        self.tree.delete(*self.tree.get_children())
        for name in self.sf.order:
            if f and f not in name.lower() and f not in pretty(name).lower():
                continue
            img = self.thumb(name)
            kw = {"image": img} if img else {}
            self.tree.insert("", "end", iid=name, text=self.label_for(name), **kw)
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
        self.subtitle.config(text=f"Squad ID {sid}   ·   internal name {name}\n"
                                  f"Recruited by: {', '.join(made_by) if made_by else '(only by events / scenarios)'}")

    def after_edit(self):
        if self.tree.exists(self.current):
            self.tree.item(self.current, text=self.label_for(self.current))
        self.update_status()

    def update_status(self):
        n = sum(1 for name in self.sf.order if self.unit_changed(name))
        unsaved = "   ·   unsaved changes" if self.sf.dirty else ""
        self.status.config(text=f"{n} unit(s) differ from the original game file{unsaved}",
                           fg=CHANGED if self.sf.dirty else TEXT)

    # ------------------------------------------------------------ actions
    def save(self):
        if not self.sf.dirty:
            self.status.config(text="Nothing to save.")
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
        win = tk.Toplevel(self, bg=PANEL, padx=16, pady=12)
        win.title("Scale men per squad")
        win.transient(self.winfo_toplevel())
        win.resizable(False, False)
        tk.Label(win, text="Multiply the number of men in each squad", bg=PANEL, fg=GOLD,
                 font=("Georgia", 12, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        tk.Label(win, text="Factor:", bg=PANEL, fg=TEXT).grid(row=1, column=0, sticky="w", pady=(10, 4))
        factor = tk.StringVar(value="2")
        tk.Entry(win, textvariable=factor, width=6, bg=FIELD_BG, fg=TEXT, insertbackground=TEXT,
                 relief="flat", justify="right").grid(row=1, column=1, sticky="w", pady=(10, 4))
        tk.Label(win, text="e.g. 2 = double, 1.5 = +50%, 0.5 = half", bg=PANEL, fg=DIM).grid(
            row=1, column=2, sticky="w", padx=8, pady=(10, 4))
        scope = tk.StringVar(value="all")
        tk.Radiobutton(win, text="All units", value="all", variable=scope, bg=PANEL, fg=TEXT,
                       selectcolor=FIELD_BG, activebackground=PANEL).grid(row=2, column=0, columnspan=3, sticky="w")
        tk.Radiobutton(win, text=f"Only {pretty(self.current or '')}", value="one", variable=scope, bg=PANEL,
                       fg=TEXT, selectcolor=FIELD_BG, activebackground=PANEL).grid(row=3, column=0, columnspan=3,
                                                                                  sticky="w")
        skip = tk.BooleanVar(value=True)
        tk.Checkbutton(win, text="Skip heroes and leaders (Type Hero, 2 men)", variable=skip, bg=PANEL, fg=TEXT,
                       selectcolor=FIELD_BG, activebackground=PANEL).grid(row=4, column=0, columnspan=3, sticky="w")
        tk.Label(win, text=f"Squads are capped at {MEN_MAX} men; more can crash the game.\n"
                           "Bigger squads mean more soldiers on screen: very large battles may run slowly.\n"
                           "Changes are not written until you press \"Save to game\".",
                 bg=PANEL, fg=DIM, justify="left").grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 8))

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
            self.status.config(text=f"Men changed for {n} unit(s). Press \"Save to game\" to write Squads.txt.",
                               fg=CHANGED)

        tk.Button(win, text="Apply", command=apply, relief="flat", padx=14, pady=4, bg=GOLD, fg="#1e1a14",
                  font=("Segoe UI", 10, "bold")).grid(row=6, column=2, sticky="e")
        tk.Button(win, text="Cancel", command=win.destroy, relief="flat", padx=14, pady=4, bg=FIELD_BG,
                  fg=TEXT).grid(row=6, column=1, sticky="e")
        # centre the dialog over the main window
        top = self.winfo_toplevel()
        win.update_idletasks()
        x = top.winfo_rootx() + (top.winfo_width() - win.winfo_width()) // 2
        y = top.winfo_rooty() + (top.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
        win.grab_set()

    def has_unsaved(self):
        return self.sf.dirty
