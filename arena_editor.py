"""
Gates of Troy - Battle Arena Editor

Builds two armies and generates a new scenario called "Arena" for the game.
The scenario is copied from the game's Tutorial map, and the two armies are
placed side by side on two adjacent plains tiles. Start the scenario in the
game and attack the enemy army on the first turn to begin the battle.

Unit icons are extracted once from the game's Data.REZ archive and saved
as PNG files in the icons/ folder (this requires Pillow).
"""

import io
import json
import os
import re
import shutil
import struct
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

ENC = "latin-1"  # game files are single-byte text; keep them byte for byte

HERE = os.path.dirname(os.path.abspath(__file__))
GAME_DIR = os.path.dirname(HERE)
DATA = os.path.join(GAME_DIR, "data")
REZ = os.path.join(GAME_DIR, "Data.REZ")
MAPS = os.path.join(DATA, "maps")
TEMPLATE = os.path.join(MAPS, "Tutorial")
ARENA_NAME = "Arena"
ARENA = os.path.join(MAPS, ARENA_NAME)
MAPNAMES = os.path.join(DATA, "MapNames.txt")
MAPNAMES_LINE = "@" + ARENA_NAME + " 0"
PRESET_DIR = os.path.join(HERE, "presets")
ICON_DIR = os.path.join(HERE, "icons")

# Two adjacent plains tiles on the Tutorial map (terrain.dat value 0).
PLAYER_POS = (18, 8)
ENEMY_POS = (19, 8)
PLAYER_SIDE = 0  # the player's side on the Tutorial map (SetSideAsDefault)
ENEMY_SIDE = 1
MAX_SQUADS = 16  # largest army size in the game's own scenarios

SKIP_FILES = {"tutorial.txt", "tutorialdoc.txt", "eventtutorial.txt"}
EVENT_PARTS = ["EventStart.txt", "EventTechnology.txt", "EventHarvest.txt", "EventEnd.txt"]

# Colours that resemble the game's interface
BG = "#1e1a14"
PANEL = "#2b251c"
GOLD = "#c9a24a"
TEXT = "#e8dcc0"
DIM = "#8c7f66"
CARD_W, CARD_H = 39, 104  # UIIcons card (the in-game army strip)
BUILD = 104  # square BuildIcons image


# ---------------------------------------------------------------- reading files
def read_text(path):
    with open(path, "rb") as f:
        return f.read().decode(ENC)


def write_text(path, text):
    with open(path, "wb") as f:
        f.write(text.encode(ENC))


def load_proxies():
    """Squad names that are valid in armies.txt (P_...)."""
    out = []
    for line in read_text(os.path.join(DATA, "ProxySquad.txt")).splitlines():
        line = line.strip()
        if line.startswith("P_"):
            name = line.split()[0]
            if name not in out:
                out.append(name)
    return out


def load_side_types():
    """Cultures known to the template map (AddSideType)."""
    out = []
    for line in read_text(os.path.join(TEMPLATE, "sides.txt")).splitlines():
        m = re.match(r"\s*AddSideType\s+(\w+)", line)
        if m:
            out.append(m.group(1))
    return out


def load_culture_map(side_type):
    """Which real squad each P_ name becomes for a culture."""
    path = os.path.join(DATA, "Sides", side_type, "squadtypes.txt")
    out = {}
    if not os.path.exists(path):
        return out
    for line in read_text(path).splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith("P_"):
            out[parts[0]] = parts[1]
    return out


def load_squad_stats():
    """Squads.txt: squad name -> {Type, Men, Rating, IconID, ...}."""
    stats, cur = {}, None
    for line in read_text(os.path.join(DATA, "Squads.txt")).splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        key, val = parts[0], parts[1]
        if key == "Name":
            cur = stats.setdefault(val, {})
        elif cur is not None and key in ("Type", "Men", "Rating", "BattleRating", "Speed", "IconID") and key not in cur:
            cur[key] = val
    return stats


def pretty(name):
    """'LeatherTunicHoplite' -> 'Leather Tunic Hoplite'."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)


# ---------------------------------------------------------------- icons
def read_rez(path, wanted):
    """Data.REZ: [4 bytes ?][4-byte count][4 bytes ?] + 24-byte entries + name table.
    Entry: data offset, size, 0, ?, ?, end offset of the name in the name table."""
    with open(path, "rb") as f:
        b = f.read()
    count = struct.unpack_from("<I", b, 4)[0]
    names_base = 12 + count * 24
    prev = 0
    for i in range(count):
        off, size, _z, _a, _c, name_end = struct.unpack_from("<6I", b, 12 + i * 24)
        name = b[names_base + prev: names_base + name_end].rstrip(b"\0").decode(ENC)
        prev = name_end
        if wanted(name):
            yield name, b[off: off + size]


def ensure_icons():
    """Extracts the cards into icons/ once. Returns True on success."""
    marker = os.path.join(ICON_DIR, ".done")
    if os.path.exists(marker):
        return True
    try:
        from PIL import Image
    except ImportError:
        return False
    for sub in ("card", "card_red", "build"):
        os.makedirs(os.path.join(ICON_DIR, sub), exist_ok=True)

    def wanted(n):
        n = n.lower()
        return n.endswith(".pcx") and ("\\uiicons\\" in n or "\\buildicons\\" in n)

    for name, data in read_rez(REZ, wanted):
        key = os.path.basename(name.replace("\\", "/"))[:-4].upper()
        im = Image.open(io.BytesIO(data)).convert("RGB")
        if "\\buildicons\\" in name.lower():
            im.save(os.path.join(ICON_DIR, "build", key + ".png"))
        elif im.size == (CARD_W, CARD_H * 2):  # top: normal, bottom: red (selected)
            im.crop((0, 0, CARD_W, CARD_H)).save(os.path.join(ICON_DIR, "card", key + ".png"))
            im.crop((0, CARD_H, CARD_W, CARD_H * 2)).save(os.path.join(ICON_DIR, "card_red", key + ".png"))
    open(marker, "w").close()
    return True


class Icons:
    """PhotoImage cache (Tk images disappear unless a reference is kept)."""

    def __init__(self, enabled):
        self.enabled = enabled
        self.cache = {}

    def get(self, kind, icon_id):
        if not self.enabled or not icon_id:
            return None
        key = (kind, icon_id.upper())
        if key not in self.cache:
            path = os.path.join(ICON_DIR, kind, icon_id.upper() + ".png")
            self.cache[key] = tk.PhotoImage(file=path) if os.path.exists(path) else None
        return self.cache[key]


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


def generate(player, enemy, player_type, enemy_type, enemy_passive):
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

        w = MAX_SQUADS * (CARD_W + self.PAD) + self.PAD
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
        room = MAX_SQUADS - len(self.squads)
        if room <= 0:
            self.app.status(f"Army is full: at most {MAX_SQUADS} squads.")
            return
        self.squads += [proxy] * min(n, room)
        self.redraw()

    def clear(self):
        self.squads = []
        self.redraw()

    # -- drawing
    def slot_at(self, x):
        i = int((x - self.PAD) // (CARD_W + self.PAD))
        return i if 0 <= i < len(self.squads) else None

    def redraw(self):
        c = self.canvas
        c.delete("all")
        for i in range(MAX_SQUADS):
            x = self.PAD + i * (CARD_W + self.PAD)
            y = self.PAD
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

        men = [int(self.app.stats.get(self.real(p), {}).get("Men", "0") or 0) for p in self.squads]
        self.count.config(text=f"{len(self.squads)}/{MAX_SQUADS} squads   ·   {sum(men)} men")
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
        self.set_hover(self.slot_at(e.x))

    def on_click(self, e):
        i = self.slot_at(e.x)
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
        self.geometry("1260x720")
        self.minsize(1200, 660)

        self.proxies = load_proxies()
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

        root = tk.Frame(self, bg=BG, padx=10, pady=10)
        root.pack(fill="both", expand=True)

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

        self.info = tk.Label(right, text="", bg=BG, fg=TEXT, anchor="w", justify="left",
                             font=("Segoe UI", 10))
        self.info.pack(fill="x", pady=(12, 0))

        bottom = tk.Frame(right, bg=BG)
        bottom.pack(side="bottom", fill="x")
        self.passive = tk.BooleanVar(value=True)
        tk.Checkbutton(bottom, text="Enemy holds position (passive)", variable=self.passive, bg=BG, fg=TEXT,
                       selectcolor="#3a3226", activebackground=BG, activeforeground=TEXT).pack(side="left")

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

        if not self.icons.enabled:
            self.status("Icons could not be loaded (Pillow may be missing: pip install pillow). Using text cards.")
        self.fill_catalog()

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
    def on_generate(self):
        if not self.player.squads or not self.enemy.squads:
            messagebox.showwarning("Missing units", "Add at least one squad to each army.")
            return
        try:
            generate(self.player.squads, self.enemy.squads, self.player.side_type.get(),
                     self.enemy.side_type.get(), self.passive.get())
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
        messagebox.showinfo(
            "Ready",
            "The Arena scenario has been created.\n\n"
            "In the game, start the map called \"0. Battle Test\" from the scenario list. "
            f"Your army is on tile {PLAYER_POS}, with the enemy right next to it on {ENEMY_POS}. "
            "Select your army and right-click the enemy to attack.",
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
