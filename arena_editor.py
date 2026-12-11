"""
Gates of Troy - Battle Arena Editor

Builds two armies and generates a new scenario called "Arena" for the game.
The scenario is copied from the game's Tutorial map, and the two armies are
placed side by side on two adjacent plains tiles. Start the scenario in the
game and attack the enemy army on the first turn to begin the battle.

Unit icons are extracted once from the game's Data.REZ archive and saved
as PNG files in the icons/ folder (this requires Pillow).
"""

import json
import os
import re
import shutil
import struct
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from common import (ARENA, BATTLE_MEN_MAX, BG, BUILD, CARD_H, CARD_W, DIM, ENEMY_POS, ENEMY_SIDE, EVENT_PARTS,
                    GOLD, MAPNAMES, MAPNAMES_LINE, MAX_SQUADS, MEN_MAX, PLAYER_POS, PLAYER_SIDE, PRESET_DIR, SIZE_KEY,
                    SIZE_MAX, SKIP_FILES, TEMPLATE, TEXT, Icons, ensure_icons, load_culture_map, load_proxies,
                    load_side_types, load_squad_stats, pretty, read_text, read_tweak, write_text, write_tweak)
from buildings_editor import BuildingsTab
from profiles import ProfilesTab
from stats_editor import StatsEditor
from tables_editor import CombatTab, FormationTab, SpeedTab
from tweaks_editor import TweaksTab
from ui_common import (BORDER, DANGER, DANGER_BG, ENEMY, FIELD_BG, GAP, PAD, PLAYER, SUNKEN, SURFACE, ActionBar, Card,
                       Flow, ScrollFrame, SearchEntry, Segmented, Tooltip, _autohide, apply_theme, button, field,
                       make_scrollable, split, wrap_label)

# ---------------------------------------------------------------- scenario generation
def build_armies_txt(player, enemy):
    def block(side, pos, squads):
        lines = ["Army ", f"Side              {side} ", f"XYPosition        {pos[0]} {pos[1]} "]
        lines += [f"Squad             {s}" for s in squads]
        return "\r\n".join(lines) + "\r\n\r\n"

    return block(ENEMY_SIDE, ENEMY_POS, enemy) + block(PLAYER_SIDE, PLAYER_POS, player) + "\r\n#END \r\n"


def patch_sides_txt(text, player_type, enemy_type, enemy_passive):
    """Sets the culture of sides 0 and 1, and whether the enemy is passive."""
    lines = text.split("\r\n")
    side = None
    for i, line in enumerate(lines):
        m = re.match(r"\s*SetSide\s+(\d+)\s*$", line)
        if m:
            side = int(m.group(1))
            continue
        if side == PLAYER_SIDE and re.match(r"\s*SetSideType\s", line):
            lines[i] = f"SetSideType\t{player_type}"
        elif side == ENEMY_SIDE and re.match(r"\s*SetSideType\s", line):
            lines[i] = f"SetSideType\t{enemy_type}"
        elif side == ENEMY_SIDE and re.match(r"\s*(//\s*)?SetSideAsPassive\b", line):
            lines[i] = "SetSideAsPassive" if enemy_passive else "// SetSideAsPassive"
    return "\r\n".join(lines)


def ensure_mapnames_entry():
    text = read_text(MAPNAMES)
    if any(l.strip() == MAPNAMES_LINE for l in text.splitlines()):
        return False
    backup = MAPNAMES + ".arena_backup"
    if not os.path.exists(backup):
        shutil.copy2(MAPNAMES, backup)
    if not text.endswith(("\n", "\r")):
        text += "\r\n"
    write_text(MAPNAMES, text + MAPNAMES_LINE + "\r\n")
    return True


def remove_arena():
    text = read_text(MAPNAMES)
    lines = text.split("\r\n")
    kept = [l for l in lines if l.strip() != MAPNAMES_LINE]
    if len(kept) != len(lines):
        write_text(MAPNAMES, "\r\n".join(kept))
    if os.path.isdir(ARENA):
        shutil.rmtree(ARENA)


WALL_LEVELS = ("No walls (field battle)", "Walls 1", "Walls 2", "Walls 3")


def siege_city_block(walls):
    """A walled enemy city on the enemy's tile: attacking an army in it opens a siege battle
    (confirmed in-game 2026-12-06 with WallFort3 + Fort3)."""
    return "\r\n".join([
        "", "", "CityID 4", "EditorString Siege", f"Side {ENEMY_SIDE}",
        f"Position {ENEMY_POS[0]} {ENEMY_POS[1]}", "StringID\t370", "Population\t4",
        "AddBuilding LargeEncampment", f"AddBuilding WallFort{walls}", f"AddBuilding Fort{walls}",
        "// \tgold\tfood\tiron\tbm\thorses\tmarble \tcopper\twood\tsilver",
        "SetResLevel\t0\t3\t0\t3\t0\t0\t0\t0\t0", "",
    ])


# Battlefield terrain: codes of terrain.dat (from the Spartan Map Editor source, globalDefs.h).
# Only passable land types; mountains, sea and rivers cost 1000 movement in UnitSpds.txt.
TERRAINS = (("Map default", None), ("Grass", 0), ("Forest", 2), ("Desert", 3), ("Swamp", 5),
            ("Hills", 7), ("Dunes", 8))
TERRAIN_NAMES = tuple(n for n, _ in TERRAINS)
LAND = {0, 2, 3, 5, 7, 8, 10}  # tiles that may be repainted (never water, mountains, rivers)
TERRAIN_AREA = 2  # repaint this many tiles around both armies


def paint_terrain(data, code):
    """Returns terrain.dat bytes with the land around both armies set to code."""
    w, h = struct.unpack_from("<ii", data)
    out = bytearray(data)
    xs = [PLAYER_POS[0], ENEMY_POS[0]]
    ys = [PLAYER_POS[1], ENEMY_POS[1]]
    for y in range(max(0, min(ys) - TERRAIN_AREA), min(h, max(ys) + TERRAIN_AREA + 1)):
        for x in range(max(0, min(xs) - TERRAIN_AREA), min(w, max(xs) + TERRAIN_AREA + 1)):
            i = 8 + y * w + x
            if out[i] in LAND:
                out[i] = code
    return bytes(out)


def paint_tile_zones(map_res, zones, code):
    """Returns TileZones.res bytes with the map tiles around both armies set to code.

    Map.res: u2 width, u2 height, then a u2 map-tile index per cell. TileZones.res: u4 count,
    then a u4 terrain code per map tile. A map tile can be shared with other cells, which then
    change too; that is harmless on the arena map as only land tiles are touched."""
    w, h = struct.unpack_from("<HH", map_res)
    cells = struct.unpack_from(f"<{w * h}H", map_res, 4)
    count = struct.unpack_from("<I", zones)[0]
    tz = list(struct.unpack_from(f"<{count}I", zones, 4))
    xs = [PLAYER_POS[0], ENEMY_POS[0]]
    ys = [PLAYER_POS[1], ENEMY_POS[1]]
    for y in range(max(0, min(ys) - TERRAIN_AREA), min(h, max(ys) + TERRAIN_AREA + 1)):
        for x in range(max(0, min(xs) - TERRAIN_AREA), min(w, max(xs) + TERRAIN_AREA + 1)):
            t = cells[y * w + x]
            if t < count and tz[t] in LAND:
                tz[t] = code
    return struct.pack(f"<I{count}I", count, *tz) + zones[4 + 4 * count:]


def generate(player, enemy, player_type, enemy_type, enemy_passive, walls=0, terrain=None):
    if not os.path.isdir(TEMPLATE):
        raise RuntimeError(f"Template map not found: {TEMPLATE}")
    if os.path.isdir(ARENA):
        shutil.rmtree(ARENA)
    os.makedirs(ARENA)
    for name in os.listdir(TEMPLATE):
        src = os.path.join(TEMPLATE, name)
        if os.path.isfile(src) and name.lower() not in SKIP_FILES:
            shutil.copy2(src, os.path.join(ARENA, name))

    write_text(os.path.join(ARENA, "armies.txt"), build_armies_txt(player, enemy))

    if terrain is not None:
        tpath = os.path.join(ARENA, "terrain.dat")
        with open(tpath, "rb") as f:
            data = f.read()
        with open(tpath, "wb") as f:
            f.write(paint_terrain(data, terrain))
        zpath = os.path.join(ARENA, "TileZones.res")
        with open(os.path.join(ARENA, "Map.res"), "rb") as f:
            map_res = f.read()
        with open(zpath, "rb") as f:
            zones = f.read()
        with open(zpath, "wb") as f:
            f.write(paint_tile_zones(map_res, zones, terrain))

    if walls:
        cities_path = os.path.join(ARENA, "cities.txt")
        write_text(cities_path, read_text(cities_path).rstrip("\r\n") + siege_city_block(walls))

    sides_path = os.path.join(ARENA, "sides.txt")
    write_text(sides_path, patch_sides_txt(read_text(sides_path), player_type, enemy_type, enemy_passive))

    events = "".join(read_text(os.path.join(ARENA, p)) for p in EVENT_PARTS)
    write_text(os.path.join(ARENA, "events.txt"), events)
    write_text(
        os.path.join(ARENA, "Events.bat"),
        'del events.txt\r\ncopy ' + " + ".join(f'"{p}"' for p in EVENT_PARTS) + " events.txt\r\n",
    )
    return ensure_mapnames_entry()


# ---------------------------------------------------------------- interface
class ArmyStrip(Card):
    """An army strip of unit cards side by side, as in the game. The cards wrap onto more
    rows when the window is narrow."""

    PAD = 3

    def __init__(self, master, app, title, default_type, accent):
        super().__init__(master, title, title_fg=accent)
        self.app = app
        self.squads = []
        self.hover = None
        self.per_row = 16

        tk.Label(self.tools, text="Culture", bg=SURFACE, fg=DIM, font="Small").pack(side="left", padx=(0, 6))
        self.side_type = tk.StringVar(value=default_type)
        cb = ttk.Combobox(self.tools, textvariable=self.side_type, values=app.side_types, state="readonly",
                          width=13)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: (self.redraw(), app.on_culture_change(self)))

        self.canvas = tk.Canvas(self.body, width=CARD_W + 2 * self.PAD, height=CARD_H + 2 * self.PAD, bg=SUNKEN,
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="x")
        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", lambda e: self.set_hover(None))
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Button-3>", self.on_click)

        info = tk.Frame(self.body, bg=SURFACE)
        info.pack(fill="x", pady=(GAP, 0))
        self.count = tk.Label(info, text="", bg=SURFACE, fg=TEXT, anchor="w")
        self.count.pack(side="left")
        self.summary = wrap_label(self.body, "", fg=DIM, font="Small")
        self.summary.pack(fill="x", pady=(2, 0))
        self.redraw()

    # -- data
    def real(self, proxy):
        return self.app.culture(self.side_type.get()).get(proxy, proxy[2:])

    def add(self, proxy, n=1):
        room = self.app.limit() - len(self.squads)
        if room <= 0:
            self.app.status(f"Army is full: at most {self.app.limit()} squads.")
            return
        self.squads += [proxy] * min(n, room)
        self.redraw()

    def clear(self):
        self.squads = []
        self.redraw()

    # -- drawing
    def on_resize(self, e):
        per_row = max(1, (e.width - self.PAD) // (CARD_W + self.PAD))
        if per_row != self.per_row:
            self.per_row = per_row
            self.redraw()

    def slot_xy(self, i):
        row, col = divmod(i, self.per_row)
        return self.PAD + col * (CARD_W + self.PAD), self.PAD + row * (CARD_H + self.PAD)

    def slot_at(self, x, y):
        col = int((x - self.PAD) // (CARD_W + self.PAD))
        row = int((y - self.PAD) // (CARD_H + self.PAD))
        i = row * self.per_row + col
        return i if 0 <= col < self.per_row and 0 <= i < len(self.squads) else None

    def redraw(self):
        c = self.canvas
        c.delete("all")
        slots = max(self.app.limit(), len(self.squads))
        rows = max(1, -(-slots // self.per_row))
        c.configure(height=rows * (CARD_H + self.PAD) + self.PAD)
        for i in range(slots):
            x, y = self.slot_xy(i)
            if i < len(self.squads):
                real = self.real(self.squads[i])
                icon_id = self.app.stats.get(real, {}).get("IconID")
                kind = "card_red" if i == self.hover else "card"
                img = self.app.icons.get(kind, icon_id)
                if img:
                    c.create_image(x, y, image=img, anchor="nw")
                else:
                    c.create_rectangle(x, y, x + CARD_W, y + CARD_H, fill=FIELD_BG,
                                       outline=GOLD if i == self.hover else BORDER)
                    c.create_text(x + CARD_W / 2, y + CARD_H / 2, text=pretty(real), fill=TEXT,
                                  width=CARD_W - 4, font="Tiny")
            else:
                c.create_rectangle(x, y, x + CARD_W - 1, y + CARD_H - 1, fill="#1a1611", outline="#2a251d")

        men = [int(self.app.stats.get(self.real(p), {}).get("Men", "0") or 0) for p in self.squads]
        in_game = sum(self.app.men_in_game(m) for m in men)
        listed = f"  ({sum(men)} listed in Squads.txt)" if sum(men) != in_game else ""
        self.app.check_limits()
        self.count.config(text=f"{len(self.squads)} of {self.app.limit()} squads   {in_game} men{listed}")
        types = {}
        for p in self.squads:
            t = self.app.stats.get(self.real(p), {}).get("Type", "?")
            types[t] = types.get(t, 0) + 1
        self.summary.config(text=", ".join(f"{n} {t}" for t, n in sorted(types.items(), key=lambda kv: -kv[1]))
                            or "Empty. Click a unit in the list to add it; click a card here to remove it.")

    # -- mouse
    def set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self.redraw()
            self.canvas.configure(cursor="hand2" if i is not None else "")
        if i is not None:
            self.app.describe(self.real(self.squads[i]), "click to remove")

    def on_motion(self, e):
        self.set_hover(self.slot_at(e.x, e.y))

    def on_click(self, e):
        i = self.slot_at(e.x, e.y)
        if i is not None:
            del self.squads[i]
            self.hover = None
            self.redraw()


class App(tk.Tk):
    CELL_W, CELL_H = BUILD + GAP, BUILD + 38  # one unit in the catalogue

    def __init__(self):
        super().__init__()
        self.title("Gates of Troy - Battle Arena Editor")
        apply_theme(self)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1360, sw - 60), min(860, sh - 100)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.minsize(820, 560)

        self.proxies = load_proxies()
        self.max_squads = tk.IntVar(value=MAX_SQUADS)
        try:
            level = int(read_tweak(SIZE_KEY, "0"))
        except ValueError:
            level = 0
        self.size_level = tk.IntVar(value=max(0, min(SIZE_MAX, level)))
        self.side_types = load_side_types()
        self.stats = load_squad_stats()
        self._cultures = {}
        try:
            ok = ensure_icons()
        except Exception as e:  # if the archive cannot be read, fall back to text cards
            print("Could not extract icons:", e)
            ok = False
        self.icons = Icons(ok)

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)

        root = tk.Frame(self.tabs, bg=BG, padx=PAD, pady=PAD)
        self.tabs.add(root, text="Arena")

        self.bar = ActionBar(root)
        self.bar.pack(side="bottom", fill="x", pady=(PAD, 0))
        self.bar.button("Create arena", self.on_generate, primary=True)
        self.bar.button("Remove arena", self.on_remove, style="Danger.TButton")

        _, left, right = split(root, left_width=4 * self.CELL_W + 60, min_left=self.CELL_W + 60, min_right=420)

        # ---- left: unit catalogue
        left.title = tk.Label(left.body, text="Units", bg=SURFACE, fg=TEXT, font="Heading", anchor="w")
        left.title.pack(fill="x")
        self.filter = tk.StringVar()
        self.filter.trace_add("write", lambda *a: self.fill_catalog())
        SearchEntry(left.body, self.filter, "Search units").pack(fill="x", pady=(GAP, 0))

        opts = Flow(left.body, gap=PAD, row_gap=GAP)
        opts.pack(fill="x", pady=(GAP, 0))
        self.type_filter = tk.StringVar(value="All")
        types = ["All"] + sorted({s.get("Type", "?") for s in self.stats.values()})

        def type_box(p):
            cb = ttk.Combobox(p, textvariable=self.type_filter, values=types, state="readonly", width=11)
            cb.bind("<<ComboboxSelected>>", lambda e: self.fill_catalog())
            return cb

        self.target = tk.StringVar(value="player")
        self.qty = tk.IntVar(value=1)
        opts.add(field(opts, "Add to", lambda p: Segmented(
                     p, self.target, (("player", "My army"), ("enemy", "Enemy")), command=self.fill_catalog,
                     colors={"player": PLAYER, "enemy": ENEMY})),
                 field(opts, "Type", type_box),
                 field(opts, "Count", lambda p: ttk.Spinbox(p, from_=1, to=MAX_SQUADS, textvariable=self.qty,
                                                            width=3)))

        holder = tk.Frame(left.body, bg=SUNKEN, highlightthickness=1, highlightbackground=BORDER)
        holder.pack(fill="both", expand=True, pady=(GAP, 0))
        self.cat = tk.Canvas(holder, width=self.CELL_W, bg=SUNKEN, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(holder, orient="vertical", command=self.cat.yview)
        self.cat.configure(yscrollcommand=lambda lo, hi: _autohide(sb, lo, hi, side="right", fill="y"))
        self.cat.pack(side="left", fill="both", expand=True)
        make_scrollable(self.cat)
        self.cat.bind("<Configure>", lambda e: self.fill_catalog(keep_view=True) if self.cat_cols() != self._cols
                      else None)
        self.cat.bind("<Button-1>", self.on_catalog_click)
        self.cat.bind("<Motion>", self.on_catalog_motion)
        self.cat.bind("<Leave>", lambda e: self.cat.delete("hover"))
        self.cat_items = []  # (x0, y0, x1, y1, real)
        self._cols = 0

        # ---- right: armies and battle settings, scrolling when the window is short
        scroll = ScrollFrame(right, bg=BG)
        scroll.pack(fill="both", expand=True)
        page = tk.Frame(scroll.inner, bg=BG)
        page.pack(fill="x", padx=(PAD, 2))

        head = tk.Frame(page, bg=BG)
        head.pack(fill="x", pady=(0, GAP))
        tools = Flow(head, bg=BG, gap=GAP // 2, row_gap=GAP // 2, align="right")
        tools.pack(fill="x")
        tools.add(*[button(tools, t, c, style="TButton") for t, c in (
            ("Random battle", self.random_battle),
            ("Clear armies", lambda: (self.player.clear(), self.enemy.clear())),
            ("Load setup...", self.on_load),
            ("Save setup...", self.on_save))])

        self.player = ArmyStrip(page, self, "My army", "Spartan", PLAYER)
        self.player.pack(fill="x")
        vs = tk.Frame(page, bg=BG)
        vs.pack(fill="x", pady=GAP)
        tk.Frame(vs, bg=BORDER, height=1).place(relx=0, rely=0.5, relwidth=1)
        tk.Label(vs, text="VS", bg=BG, fg=DIM, font="Caption", padx=GAP).pack()
        self.enemy = ArmyStrip(page, self, "Enemy army", "Persian", ENEMY)
        self.enemy.pack(fill="x")

        self.warning = tk.Frame(page, bg=DANGER_BG, highlightthickness=1, highlightbackground="#5a3020")
        self.warning_text = wrap_label(self.warning, "", fg=DANGER, bg=DANGER_BG, pad=4)
        self.warning_text.pack(fill="x", padx=PAD, pady=GAP)
        self.warning_after = self.enemy

        settings = Card(page, "Battle")
        settings.pack(fill="x", pady=(PAD, 0))
        self.settings = settings
        flow = Flow(settings.body, gap=PAD * 2, row_gap=PAD)
        flow.pack(fill="x")
        self.walls = tk.StringVar(value=WALL_LEVELS[0])
        self.terrain = tk.StringVar(value=TERRAIN_NAMES[0])
        self.passive = tk.BooleanVar(value=True)

        def limit_box(p):
            s = ttk.Spinbox(p, from_=1, to=MAX_SQUADS, textvariable=self.max_squads, width=3,
                            command=self.on_limit_change)
            s.bind("<KeyRelease>", lambda e: self.on_limit_change())
            return s

        size = field(flow, "Starting squad size",
                     lambda p: ttk.Spinbox(p, from_=0, to=SIZE_MAX, textvariable=self.size_level, width=3,
                                           state="readonly", command=self.on_size_change),
                     hint="")
        self.size_hint = size.hint
        Tooltip(size, "StartingArmySize in Tweaks.txt. Each squad fields (5 + level) tenths of its Men: "
                      "0 = 50%, 5 = 100%. This setting applies to every map, not only the arena.")
        passive = tk.Frame(flow, bg=SURFACE)
        tk.Label(passive, text=" ", bg=SURFACE, font="Small").pack(anchor="w")
        ttk.Checkbutton(passive, text="Enemy holds position", variable=self.passive,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(2, 0))
        Tooltip(passive, "The enemy side is passive and waits for your attack.")
        flow.add(field(flow, "Enemy city (siege)",
                       lambda p: ttk.Combobox(p, textvariable=self.walls, values=WALL_LEVELS, state="readonly",
                                              width=20)),
                 field(flow, "Terrain", lambda p: ttk.Combobox(p, textvariable=self.terrain, values=TERRAIN_NAMES,
                                                               state="readonly", width=12)),
                 field(flow, "Squads per army", limit_box, hint=f"max {MAX_SQUADS}"),
                 size, passive)
        self.update_size_hint()

        if not self.icons.enabled:
            self.status("Icons could not be loaded (Pillow may be missing: pip install pillow). Using text cards.")
        else:
            self.status("Point at a unit to see its stats.")
        self.fill_catalog()

        self.stats_tab = StatsEditor(self.tabs, self)
        self.tabs.add(self.stats_tab, text="Unit stats")
        self.buildings_tab = BuildingsTab(self.tabs, self)
        self.tabs.add(self.buildings_tab, text="Buildings")
        self.combat_tab = CombatTab(self.tabs, self)
        self.tabs.add(self.combat_tab, text="Combat")
        self.speed_tab = SpeedTab(self.tabs, self)
        self.tabs.add(self.speed_tab, text="Speeds")
        self.formation_tab = FormationTab(self.tabs, self)
        self.tabs.add(self.formation_tab, text="Formations")
        self.tweaks_tab = TweaksTab(self.tabs, self)
        self.tabs.add(self.tweaks_tab, text="Tweaks")
        self.data_tabs = [self.buildings_tab, self.combat_tab, self.speed_tab, self.formation_tab,
                          self.tweaks_tab]
        self.profiles_tab = ProfilesTab(self.tabs, self)
        self.tabs.add(self.profiles_tab, text="Profiles")
        self.tabs.bind("<<NotebookTabChanged>>", lambda e: self.on_tab_change())
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def limit(self):
        """Squads allowed per army, from the spinbox (1-16: the game drops any beyond 16)."""
        try:
            return max(1, min(MAX_SQUADS, int(self.max_squads.get())))
        except (tk.TclError, ValueError):
            return MAX_SQUADS

    def men_in_game(self, men):
        """Men a squad gets in the game at the current starting size level.
        Matches every in-game test so far: (5 + level) tenths of Men, rounded down
        (level 0: 60 -> 30, level 4: 64 -> 57, level 5: 60 -> 60)."""
        return men * (5 + self.size_level.get()) // 10

    def check_limits(self):
        """Warns about setups that crashed or may crash the game."""
        if not hasattr(self, "warning"):
            return []  # still building the window
        problems = []
        total = 0
        for panel in (self.player, self.enemy):
            for p in panel.squads:
                real = panel.real(p)
                m = int(self.stats.get(real, {}).get("Men", "0") or 0)
                total += self.men_in_game(m)
                if m > MEN_MAX:
                    problems.append(f"{pretty(real)} has {m} men (max {MEN_MAX})")
        if total > BATTLE_MEN_MAX:
            problems.append(f"{total} men in this battle (battles over about {BATTLE_MEN_MAX} men crash)")
        problems = list(dict.fromkeys(problems))
        if problems:
            self.warning_text.config(text="This battle may crash the game: " + "; ".join(problems) + ".")
            if not self.warning.winfo_manager():
                self.warning.pack(fill="x", pady=(PAD, 0), after=self.warning_after)
        elif self.warning.winfo_manager():
            self.warning.pack_forget()
        return problems

    def on_size_change(self):
        level = self.size_level.get()
        try:
            write_tweak(SIZE_KEY, level)
        except Exception as e:
            messagebox.showerror("Error", f"Could not update Tweaks.txt: {e}")
            return
        self.status(f"Tweaks.txt: {SIZE_KEY} = {level} ({50 + 10 * level}% of Men). "
                    "Restart the game to apply; this affects every map.")
        self.update_size_hint()
        self.player.redraw()
        self.enemy.redraw()

    def update_size_hint(self):
        self.size_hint.config(text=f"{50 + 10 * self.size_level.get()}% of Men")

    def on_limit_change(self):
        self.player.redraw()
        self.enemy.redraw()

    def on_stats_saved(self):
        """Squads.txt changed on disk: refresh the numbers the arena tab shows."""
        self.stats = load_squad_stats()
        self.fill_catalog()
        self.player.redraw()
        self.enemy.redraw()

    def any_unsaved(self):
        return self.stats_tab.has_unsaved() or any(t.has_unsaved() for t in self.data_tabs)

    def reload_data(self):
        """Game files changed on disk (a profile was applied): reload every tab."""
        self.stats_tab.discard()
        self.on_stats_saved()
        for t in self.data_tabs:
            t.reload()
        self.on_tweaks_saved()

    def on_tweaks_saved(self):
        try:
            level = int(read_tweak(SIZE_KEY, 0))
        except (TypeError, ValueError):
            level = 0
        self.size_level.set(max(0, min(SIZE_MAX, level)))
        self.update_size_hint()
        self.player.redraw()
        self.enemy.redraw()

    def on_tab_change(self):
        tab = self.nametowidget(self.tabs.select())
        if tab is self.profiles_tab:
            self.profiles_tab.refresh(select=self.profiles_tab.selected())
        elif tab is self.tweaks_tab and not self.tweaks_tab.has_unsaved():
            self.tweaks_tab.reload()  # the arena tab may have changed StartingArmySize

    def on_close(self):
        unsaved = [name for name, t in (("Unit stats", self.stats_tab), ("Buildings", self.buildings_tab),
                                        ("Combat", self.combat_tab), ("Speeds", self.speed_tab),
                                        ("Formations", self.formation_tab), ("Tweaks", self.tweaks_tab))
                   if t.has_unsaved()]
        if unsaved and not messagebox.askyesno(
                "Unsaved changes", f"Unsaved changes in: {', '.join(unsaved)}. Quit without saving?"):
            return
        self.destroy()

    # -- random battle
    def pool(self, panel):
        """(proxy, battle rating, men) for every non-hero unit the panel's culture can field."""
        out = []
        for real in sorted(set(self.culture(panel.side_type.get()).values()) & set(self.stats)):
            s = self.stats[real]
            if s.get("Type") == "Hero":
                continue
            try:
                rating, men = int(s.get("BattleRating", 0)), int(s.get("Men", 0))
            except ValueError:
                continue
            proxy = self.proxy_for(panel, real)
            if proxy and rating > 0 and men > 0:
                out.append((proxy, rating, men))
        return out

    def random_battle(self):
        """Fills both armies with random units of their cultures, with close total battle ratings
        and a battle size the game can open."""
        import random
        n = self.limit()
        mine, theirs = self.pool(self.player), self.pool(self.enemy)
        if not mine or not theirs:
            messagebox.showwarning("Random battle", "One of the cultures has no units to choose from.")
            return
        best = None
        for _ in range(60):
            a = [random.choice(mine) for _ in range(n)]
            ra = sum(u[1] for u in a)
            ma = sum(self.men_in_game(u[2]) for u in a)
            for _ in range(200):
                b = [random.choice(theirs) for _ in range(n)]
                if ma + sum(self.men_in_game(u[2]) for u in b) > BATTLE_MEN_MAX:
                    continue
                diff = abs(ra - sum(u[1] for u in b)) / max(ra, 1)
                if best is None or diff < best[0]:
                    best = (diff, a, b)
            if best and best[0] < 0.01:
                break
        if best is None:
            messagebox.showwarning("Random battle", f"Could not find armies under {BATTLE_MEN_MAX} men. "
                                   "Lower 'Squads per army' and try again.")
            return
        _, a, b = best
        for panel, units in ((self.player, a), (self.enemy, b)):
            panel.squads = [u[0] for u in sorted(units, key=lambda u: -u[1])]
            panel.redraw()
        self.status(f"Random battle: battle rating {sum(u[1] for u in a)} vs {sum(u[1] for u in b)} "
                    f"({best[0] * 100:.1f}% apart). Click again for another draw.")

    # -- helpers
    def culture(self, side_type):
        if side_type not in self._cultures:
            self._cultures[side_type] = load_culture_map(side_type)
        return self._cultures[side_type]

    def target_panel(self):
        return self.player if self.target.get() == "player" else self.enemy

    def proxy_for(self, panel, real):
        """The P_ name to write into armies.txt for a real squad."""
        cmap = self.culture(panel.side_type.get())
        direct = "P_" + real
        if cmap.get(direct) == real:
            return direct
        for p in self.proxies:
            if cmap.get(p) == real:
                return p
        return None

    def status(self, text, fg=DIM):
        self.bar.set(text, fg)

    def describe(self, real, hint=""):
        s = self.stats.get(real, {})
        self.status(f"{pretty(real)}:  {s.get('Type', '?')},  {s.get('Men', '?')} men,  "
                    f"rating {s.get('Rating', '?')},  battle rating {s.get('BattleRating', '?')},  "
                    f"speed {s.get('Speed', '?')}" + (f"   ({hint})" if hint else ""), TEXT)

    def on_culture_change(self, panel):
        if panel is self.target_panel():
            self.fill_catalog()

    # -- catalogue
    def cat_cols(self):
        return max(1, (self.cat.winfo_width() - GAP) // self.CELL_W)

    def fill_catalog(self, keep_view=False):
        panel = self.target_panel()
        cmap = self.culture(panel.side_type.get())
        f = self.filter.get().lower()
        tf = self.type_filter.get()
        reals = sorted(set(cmap.values()) & set(self.stats),
                       key=lambda r: int(re.match(r"\d*", self.stats[r].get("IconID", "")).group() or 999))
        reals = [r for r in reals if (not f or f in r.lower() or f in pretty(r).lower())
                 and (tf == "All" or self.stats[r].get("Type") == tf)]
        c = self.cat
        c.delete("all")
        self.cat_items = []
        self._cols = cols = self.cat_cols()
        width = max(c.winfo_width(), self.CELL_W)
        x0 = max(GAP // 2, (width - cols * self.CELL_W + GAP) // 2)
        for n, real in enumerate(reals):
            col, row = n % cols, n // cols
            x, y = x0 + col * self.CELL_W, GAP + row * self.CELL_H
            img = self.icons.get("build", self.stats[real].get("IconID"))
            if img:
                c.create_image(x, y, image=img, anchor="nw")
            else:
                c.create_rectangle(x, y, x + BUILD, y + BUILD, fill=FIELD_BG, outline=BORDER)
            c.create_text(x + BUILD / 2, y + BUILD + 5, text=pretty(real), fill=TEXT, width=BUILD + 4,
                          font="Tiny", anchor="n", justify="center")
            self.cat_items.append((x, y, x + BUILD, y + BUILD, real))
        if not reals:
            c.create_text(width / 2, 40, text="No unit matches.", fill=DIM, font="TkDefaultFont")
        rows = -(-len(reals) // cols)
        c.configure(scrollregion=(0, 0, width, rows * self.CELL_H + GAP))
        if not keep_view:
            c.yview_moveto(0)

    def catalog_hit(self, e):
        x, y = self.cat.canvasx(e.x), self.cat.canvasy(e.y)
        for item in self.cat_items:
            x0, y0, x1, y1, real = item
            if x0 <= x <= x1 and y0 <= y <= y1 + 26:
                return item
        return None

    def on_catalog_motion(self, e):
        hit = self.catalog_hit(e)
        self.cat.delete("hover")
        self.cat.configure(cursor="hand2" if hit else "")
        if hit:
            x0, y0, x1, y1, real = hit
            self.cat.create_rectangle(x0 - 2, y0 - 2, x1 + 1, y1 + 1, outline=GOLD, width=2, tags="hover")
            who = "my army" if self.target.get() == "player" else "the enemy"
            self.describe(real, f"click to add to {who}")

    def on_catalog_click(self, e):
        hit = self.catalog_hit(e)
        if not hit:
            return
        panel = self.target_panel()
        proxy = self.proxy_for(panel, hit[4])
        try:
            n = int(self.qty.get())
        except (tk.TclError, ValueError):
            n = 1
        if proxy:
            panel.add(proxy, max(1, n))

    # -- actions
    def wall_level(self):
        v = self.walls.get()
        return WALL_LEVELS.index(v) if v in WALL_LEVELS else 0

    def on_generate(self):
        if not self.player.squads or not self.enemy.squads:
            messagebox.showwarning("Missing units", "Add at least one squad to each army.")
            return
        problems = self.check_limits()
        if problems and not messagebox.askyesno(
                "This arena may crash the game", "\n".join(problems) + "\n\nCreate it anyway?"):
            return
        try:
            generate(self.player.squads, self.enemy.squads, self.player.side_type.get(),
                     self.enemy.side_type.get(), self.passive.get(), self.wall_level(),
                     dict(TERRAINS).get(self.terrain.get()))
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
        messagebox.showinfo(
            "Ready",
            "The Arena scenario has been created.\n\n"
            "In the game, start the map called \"0. Battle Test\" from the scenario list. "
            f"Your army is on tile {PLAYER_POS}, with the enemy right next to it on {ENEMY_POS}. "
            "Select your army and right-click the enemy to attack."
            + ("\n\nThe enemy stands in a walled city, so the attack opens a siege battle."
               if self.wall_level() else ""),
        )

    def on_remove(self):
        if messagebox.askyesno("Remove arena", "Delete the Arena map and its MapNames.txt entry?"):
            remove_arena()
            messagebox.showinfo("Done", "The arena has been removed.")

    def on_save(self):
        os.makedirs(PRESET_DIR, exist_ok=True)
        path = filedialog.asksaveasfilename(initialdir=PRESET_DIR, defaultextension=".json",
                                            filetypes=[("Arena setup", "*.json")])
        if not path:
            return
        data = {
            "player": {"type": self.player.side_type.get(), "squads": self.player.squads},
            "enemy": {"type": self.enemy.side_type.get(), "squads": self.enemy.squads},
            "enemy_passive": self.passive.get(),
            "squads_per_army": self.limit(),
            "walls": self.wall_level(),
            "terrain": self.terrain.get(),
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def on_load(self):
        path = filedialog.askopenfilename(initialdir=PRESET_DIR, filetypes=[("Arena setup", "*.json")])
        if not path:
            return
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for panel, key in ((self.player, "player"), (self.enemy, "enemy")):
            panel.side_type.set(data[key]["type"])
            panel.squads = [s for s in data[key]["squads"] if s in self.proxies][:MAX_SQUADS]
            panel.redraw()
        self.passive.set(data.get("enemy_passive", True))
        self.max_squads.set(min(MAX_SQUADS, data.get("squads_per_army", MAX_SQUADS)))
        w = data.get("walls", 0)
        self.walls.set(WALL_LEVELS[w if 0 <= w < len(WALL_LEVELS) else 0])
        t = data.get("terrain", TERRAIN_NAMES[0])
        self.terrain.set(t if t in TERRAIN_NAMES else TERRAIN_NAMES[0])
        self.on_limit_change()
        self.fill_catalog()


def enable_dpi_awareness():
    """Stops Windows display scaling (125%, 150%) from blurring the icons."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


if __name__ == "__main__":
    enable_dpi_awareness()
    App().mainloop()
