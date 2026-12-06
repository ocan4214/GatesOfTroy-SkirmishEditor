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

from common import (ARENA, BG, BUILD, CARD_H, CARD_W, DIM, ENEMY_POS, ENEMY_SIDE, EVENT_PARTS, GOLD, MAPNAMES,
                    MAPNAMES_LINE, MAX_SQUADS, PANEL, PLAYER_POS, PLAYER_SIDE, PRESET_DIR, SKIP_FILES, TEMPLATE, TEXT,
                    BATTLE_MEN_MAX, MEN_MAX, SIZE_KEY, SIZE_MAX, Icons, ensure_icons, read_tweak, write_tweak, load_culture_map, load_proxies, load_side_types, load_squad_stats, pretty,
                    read_text, write_text)
from buildings_editor import BuildingsTab
from profiles import ProfilesTab
from stats_editor import StatsEditor
from tables_editor import CombatTab, FormationTab, SpeedTab
from tweaks_editor import TweaksTab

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
class ArmyStrip(tk.Frame):
    """An army strip of unit cards side by side, as in the game."""

    PAD = 3
    PER_ROW = 16  # cards per row; a larger army limit adds rows

    def __init__(self, master, app, title, default_type, accent):
        super().__init__(master, bg=PANEL, highlightthickness=1, highlightbackground=GOLD, padx=10, pady=8)
        self.app = app
        self.squads = []
        self.hover = None

        head = tk.Frame(self, bg=PANEL)
        head.pack(fill="x")
        tk.Label(head, text=title, bg=PANEL, fg=accent, font=("Georgia", 13, "bold")).pack(side="left")
        tk.Label(head, text="   Culture:", bg=PANEL, fg=TEXT).pack(side="left")
        self.side_type = tk.StringVar(value=default_type)
        cb = ttk.Combobox(head, textvariable=self.side_type, values=app.side_types, state="readonly", width=14)
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: (self.redraw(), app.on_culture_change(self)))
        self.count = tk.Label(head, text="", bg=PANEL, fg=TEXT)
        self.count.pack(side="right")

        w = self.PER_ROW * (CARD_W + self.PAD) + self.PAD
        self.canvas = tk.Canvas(self, width=w, height=CARD_H + 2 * self.PAD, bg="#0f0d0a", highlightthickness=0)
        self.canvas.pack(pady=(8, 4), anchor="w")
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", lambda e: self.set_hover(None))
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Button-3>", self.on_click)

        self.summary = tk.Label(self, text="", bg=PANEL, fg=DIM, anchor="w", justify="left")
        self.summary.pack(fill="x")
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
    def slot_xy(self, i):
        row, col = divmod(i, self.PER_ROW)
        return self.PAD + col * (CARD_W + self.PAD), self.PAD + row * (CARD_H + self.PAD)

    def slot_at(self, x, y):
        col = int((x - self.PAD) // (CARD_W + self.PAD))
        row = int((y - self.PAD) // (CARD_H + self.PAD))
        i = row * self.PER_ROW + col
        return i if 0 <= col < self.PER_ROW and 0 <= i < len(self.squads) else None

    def redraw(self):
        c = self.canvas
        c.delete("all")
        limit = self.app.limit()
        rows = max(1, -(-max(limit, len(self.squads)) // self.PER_ROW))
        c.configure(height=rows * (CARD_H + self.PAD) + self.PAD)
        for i in range(max(limit, len(self.squads))):
            x, y = self.slot_xy(i)
            if i < len(self.squads):
                real = self.real(self.squads[i])
                icon_id = self.app.stats.get(real, {}).get("IconID")
                kind = "card_red" if i == self.hover else "card"
                img = self.app.icons.get(kind, icon_id)
                if img:
                    c.create_image(x, y, image=img, anchor="nw")
                else:
                    c.create_rectangle(x, y, x + CARD_W, y + CARD_H, fill="#4a3b26", outline=GOLD)
                    c.create_text(x + CARD_W / 2, y + CARD_H / 2, text=pretty(real)[:10], fill=TEXT,
                                  width=CARD_W - 2, font=("Segoe UI", 7))
            else:
                c.create_rectangle(x, y, x + CARD_W, y + CARD_H, fill="#14110d", outline="#3a3226")
            if i >= MAX_SQUADS and i < len(self.squads):  # beyond the game's own 16: mark as experimental
                c.create_rectangle(x, y, x + CARD_W, y + CARD_H, outline="#e0603a", width=2)

        men = [int(self.app.stats.get(self.real(p), {}).get("Men", "0") or 0) for p in self.squads]
        in_game = f"{sum(self.app.men_in_game(m) for m in men)} men in game"
        self.app.check_limits()
        self.count.config(text=f"{len(self.squads)}/{self.app.limit()} squads   ·   {sum(men)} men in file   ·   {in_game}")
        types = {}
        for p in self.squads:
            t = self.app.stats.get(self.real(p), {}).get("Type", "?")
            types[t] = types.get(t, 0) + 1
        self.summary.config(text="  ".join(f"{t}: {n}" for t, n in sorted(types.items())) or
                            "Empty army. Click a unit on the left to add it.")

    # -- mouse
    def set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self.redraw()
        if i is not None:
            self.app.describe(self.real(self.squads[i]), "Click: remove")

    def on_motion(self, e):
        self.set_hover(self.slot_at(e.x, e.y))

    def on_click(self, e):
        i = self.slot_at(e.x, e.y)
        if i is not None:
            del self.squads[i]
            self.hover = None
            self.redraw()


class App(tk.Tk):
    COLS = 4

    def __init__(self):
        super().__init__()
        self.title("Gates of Troy - Battle Arena Editor")
        self.configure(bg=BG)
        self.geometry("1300x800")
        self.minsize(1240, 760)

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

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground="#3a3226", background=PANEL, foreground=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", "#3a3226")], foreground=[("readonly", TEXT)])

        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=PANEL, foreground=TEXT, padding=(16, 6),
                        font=("Georgia", 11, "bold"))
        style.map("TNotebook.Tab", background=[("selected", GOLD)], foreground=[("selected", "#1e1a14")])
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)

        root = tk.Frame(self.tabs, bg=BG, padx=10, pady=10)
        self.tabs.add(root, text="Arena")

        # ---- left: unit catalogue
        left = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground=GOLD, padx=8, pady=8)
        left.pack(side="left", fill="y")
        tk.Label(left, text="Units", bg=PANEL, fg=GOLD, font=("Georgia", 13, "bold")).pack(anchor="w")

        f1 = tk.Frame(left, bg=PANEL)
        f1.pack(fill="x", pady=(6, 2))
        tk.Label(f1, text="Search:", bg=PANEL, fg=TEXT).pack(side="left")
        self.filter = tk.StringVar()
        self.filter.trace_add("write", lambda *a: self.fill_catalog())
        tk.Entry(f1, textvariable=self.filter, bg="#3a3226", fg=TEXT, insertbackground=TEXT,
                 relief="flat", width=16).pack(side="left", padx=4)
        tk.Label(f1, text="Type:", bg=PANEL, fg=TEXT).pack(side="left")
        self.type_filter = tk.StringVar(value="All")
        types = ["All"] + sorted({s.get("Type", "?") for s in self.stats.values()})
        cb = ttk.Combobox(f1, textvariable=self.type_filter, values=types, state="readonly", width=11)
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.fill_catalog())

        f2 = tk.Frame(left, bg=PANEL)
        f2.pack(fill="x", pady=2)
        tk.Label(f2, text="Add to:", bg=PANEL, fg=TEXT).pack(side="left")
        self.target = tk.StringVar(value="player")
        for val, txt in (("player", "My army"), ("enemy", "Enemy")):
            tk.Radiobutton(f2, text=txt, value=val, variable=self.target, command=self.fill_catalog,
                           bg=PANEL, fg=TEXT, selectcolor="#3a3226", activebackground=PANEL,
                           activeforeground=TEXT).pack(side="left")
        tk.Label(f2, text="  Count:", bg=PANEL, fg=TEXT).pack(side="left")
        self.qty = tk.IntVar(value=1)
        tk.Spinbox(f2, from_=1, to=MAX_SQUADS, textvariable=self.qty, width=3, bg="#3a3226", fg=TEXT,
                   buttonbackground=PANEL, relief="flat").pack(side="left", padx=4)

        cat_w = self.COLS * (BUILD + 8) + 4
        holder = tk.Frame(left, bg=PANEL)
        holder.pack(fill="both", expand=True, pady=(6, 0))
        self.cat = tk.Canvas(holder, width=cat_w, bg="#0f0d0a", highlightthickness=0)
        sb = tk.Scrollbar(holder, orient="vertical", command=self.cat.yview)
        self.cat.configure(yscrollcommand=sb.set)
        self.cat.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.cat.bind("<Button-1>", self.on_catalog_click)
        self.cat.bind("<Motion>", self.on_catalog_motion)
        self.cat.bind_all("<MouseWheel>", lambda e: self.cat.yview_scroll(-e.delta // 120, "units"))
        self.cat_items = []  # (x0, y0, x1, y1, real)

        # ---- right: armies
        right = tk.Frame(root, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self.player = ArmyStrip(right, self, "My army", "Spartan", "#e06b5b")
        self.player.pack(fill="x")
        vs = tk.Label(right, text="⚔  versus  ⚔", bg=BG, fg=GOLD, font=("Georgia", 14, "bold"))
        vs.pack(pady=8)
        self.enemy = ArmyStrip(right, self, "Enemy army", "Persian", "#6b8fe0")
        self.enemy.pack(fill="x")

        self.warning = tk.Label(right, text="", bg=BG, fg="#e0603a", anchor="w", justify="left",
                                wraplength=760, font=("Segoe UI", 10, "bold"))
        self.warning.pack(fill="x", pady=(12, 0))
        self.info = tk.Label(right, text="", bg=BG, fg=TEXT, anchor="w", justify="left",
                             font=("Segoe UI", 10))
        self.info.pack(fill="x", pady=(12, 0))

        bottom = tk.Frame(right, bg=BG)
        bottom.pack(side="bottom", fill="x")
        opts = tk.Frame(right, bg=BG)  # options row above the buttons
        opts.pack(side="bottom", fill="x", pady=(0, 8))
        self.passive = tk.BooleanVar(value=True)
        lim = tk.Frame(opts, bg=BG)
        lim.pack(side="left", padx=(0, 16))
        tk.Label(lim, text="Squads per army:", bg=BG, fg=TEXT).pack(side="left")
        tk.Spinbox(lim, from_=1, to=MAX_SQUADS, textvariable=self.max_squads, width=3, bg="#3a3226", fg=TEXT,
                   buttonbackground=PANEL, relief="flat", command=self.on_limit_change).pack(side="left", padx=4)
        tk.Label(lim, text=f"(max {MAX_SQUADS})", bg=BG, fg=DIM).pack(side="left")
        size = tk.Frame(opts, bg=BG)
        size.pack(side="left", padx=(0, 16))
        tk.Label(size, text="Starting squad size:", bg=BG, fg=TEXT).pack(side="left")
        tk.Spinbox(size, from_=0, to=SIZE_MAX, textvariable=self.size_level, width=2, bg="#3a3226", fg=TEXT,
                   buttonbackground=PANEL, relief="flat", state="readonly", readonlybackground="#3a3226",
                   command=self.on_size_change).pack(side="left", padx=4)
        tk.Label(size, text=f"(0 = 50% ... {SIZE_MAX} = 100% of Men)", bg=BG, fg=DIM).pack(side="left")
        tk.Checkbutton(opts, text="Enemy holds position (passive)", variable=self.passive, bg=BG, fg=TEXT,
                       selectcolor="#3a3226", activebackground=BG, activeforeground=TEXT).pack(side="left")
        opts2 = tk.Frame(right, bg=BG)  # battlefield row above the options
        opts2.pack(side="bottom", fill="x", pady=(0, 6))
        self.walls = tk.StringVar(value=WALL_LEVELS[0])
        wl = tk.Frame(opts2, bg=BG)
        wl.pack(side="left", padx=(0, 16))
        tk.Label(wl, text="Enemy city:", bg=BG, fg=TEXT).pack(side="left")
        ttk.Combobox(wl, textvariable=self.walls, values=WALL_LEVELS, state="readonly",
                     width=20).pack(side="left", padx=4)
        self.terrain = tk.StringVar(value=TERRAIN_NAMES[0])
        tl = tk.Frame(opts2, bg=BG)
        tl.pack(side="left")
        tk.Label(tl, text="Terrain:", bg=BG, fg=TEXT).pack(side="left")
        ttk.Combobox(tl, textvariable=self.terrain, values=TERRAIN_NAMES, state="readonly",
                     width=11).pack(side="left", padx=4)

        def btn(text, cmd, primary=False):
            b = tk.Button(bottom, text=text, command=cmd, relief="flat", padx=12, pady=6,
                          bg=GOLD if primary else "#3a3226", fg="#1e1a14" if primary else TEXT,
                          activebackground="#e0bb63", font=("Segoe UI", 10, "bold" if primary else "normal"))
            b.pack(side="right", padx=3)

        btn("Create arena", self.on_generate, primary=True)
        btn("Remove arena", self.on_remove)
        btn("Save", self.on_save)
        btn("Load", self.on_load)
        btn("Clear armies", lambda: (self.player.clear(), self.enemy.clear()))
        btn("Random battle", self.random_battle)

        if not self.icons.enabled:
            self.status("Icons could not be loaded (Pillow may be missing: pip install pillow). Using text cards.")
        self.fill_catalog()

        self.stats_tab = StatsEditor(self.tabs, self)
        self.tabs.add(self.stats_tab, text="Unit stats")
        self.buildings_tab = BuildingsTab(self.tabs, self)
        self.tabs.add(self.buildings_tab, text="Buildings")
        self.combat_tab = CombatTab(self.tabs, self)
        self.tabs.add(self.combat_tab, text="Combat modifiers")
        self.speed_tab = SpeedTab(self.tabs, self)
        self.tabs.add(self.speed_tab, text="Unit speeds")
        self.formation_tab = FormationTab(self.tabs, self)
        self.tabs.add(self.formation_tab, text="Formations")
        self.tweaks_tab = TweaksTab(self.tabs, self)
        self.tabs.add(self.tweaks_tab, text="Tweaks")
        self.data_tabs = [self.buildings_tab, self.combat_tab, self.speed_tab, self.formation_tab,
                          self.tweaks_tab]
        self.profiles_tab = ProfilesTab(self.tabs, self)
        self.tabs.add(self.profiles_tab, text="Mod profiles")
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
        self.warning.config(text=("\u26a0 May crash: " + "; ".join(problems)) if problems else "")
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
        self.player.redraw()
        self.enemy.redraw()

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
                                        ("Combat modifiers", self.combat_tab), ("Unit speeds", self.speed_tab),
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

    def status(self, text):
        self.info.config(text=text)

    def describe(self, real, hint=""):
        s = self.stats.get(real, {})
        self.status(f"{pretty(real)}    Type: {s.get('Type', '?')}    Men: {s.get('Men', '?')}    "
                    f"Rating: {s.get('Rating', '?')}    Battle rating: {s.get('BattleRating', '?')}    "
                    f"Speed: {s.get('Speed', '?')}" + (f"      ({hint})" if hint else ""))

    def on_culture_change(self, panel):
        if panel is self.target_panel():
            self.fill_catalog()

    # -- catalogue
    def fill_catalog(self):
        panel = self.target_panel()
        cmap = self.culture(panel.side_type.get())
        f = self.filter.get().lower()
        tf = self.type_filter.get()
        reals = sorted(set(cmap.values()) & set(self.stats),
                       key=lambda r: int(re.match(r"\d*", self.stats[r].get("IconID", "")).group() or 999))
        c = self.cat
        c.delete("all")
        self.cat_items = []
        n = 0
        for real in reals:
            if f and f not in real.lower() and f not in pretty(real).lower():
                continue
            if tf != "All" and self.stats[real].get("Type") != tf:
                continue
            col, row = n % self.COLS, n // self.COLS
            x, y = 4 + col * (BUILD + 8), 4 + row * (BUILD + 26)
            img = self.icons.get("build", self.stats[real].get("IconID"))
            if img:
                c.create_image(x, y, image=img, anchor="nw")
            else:
                c.create_rectangle(x, y, x + BUILD, y + BUILD, fill="#4a3b26", outline=GOLD)
            c.create_text(x + BUILD / 2, y + BUILD + 10, text=pretty(real), fill=TEXT, width=BUILD + 6,
                          font=("Segoe UI", 7))
            self.cat_items.append((x, y, x + BUILD, y + BUILD + 22, real))
            n += 1
        rows = (n + self.COLS - 1) // self.COLS
        c.configure(scrollregion=(0, 0, self.COLS * (BUILD + 8), rows * (BUILD + 26) + 8))
        c.yview_moveto(0)

    def catalog_hit(self, e):
        x, y = self.cat.canvasx(e.x), self.cat.canvasy(e.y)
        for x0, y0, x1, y1, real in self.cat_items:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return real
        return None

    def on_catalog_motion(self, e):
        real = self.catalog_hit(e)
        if real:
            who = "my army" if self.target.get() == "player" else "the enemy"
            self.describe(real, f"Click: add to {who}")

    def on_catalog_click(self, e):
        real = self.catalog_hit(e)
        if not real:
            return
        panel = self.target_panel()
        proxy = self.proxy_for(panel, real)
        if proxy:
            panel.add(proxy, max(1, self.qty.get()))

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
