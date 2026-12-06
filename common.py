"""Shared paths, theme, game-file readers and unit icons for the Arena editor."""

import io
import os
import re
import struct
import tkinter as tk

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


# ---------------------------------------------------------------- Tweaks.txt
TWEAKS = os.path.join(DATA, "Tweaks.txt")


def read_tweak(key, default=None):
    """First value of an active (not commented out) Tweaks.txt line."""
    for line in read_text(TWEAKS).splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].lower() == key.lower():
            return parts[1]
    return default


def write_tweak(key, value):
    """Replaces the value of an existing Tweaks.txt line; backs the file up once first."""
    text = read_text(TWEAKS)
    pattern = re.compile(r"^(\s*" + re.escape(key) + r"\s+)(\S+)", re.IGNORECASE | re.MULTILINE)
    if not pattern.search(text):
        raise KeyError(f"Tweaks.txt has no '{key}' line")
    backup = TWEAKS + ".arena_backup"
    if not os.path.exists(backup):
        with open(backup, "wb") as f:
            f.write(text.encode(ENC))
    write_text(TWEAKS, pattern.sub(lambda m: m.group(1) + str(value), text, count=1))


# StartingArmySize: the upgrade level armies start with. In-game tests on 2026-12-06 fit
# "squad gets (5 + level) tenths of its Squads.txt Men, rounded down": level 0 -> 50%,
# level 4 -> 90% (64 men -> 57), level 5 -> 100%. Levels 1-3 follow the same line but
# were not checked one by one. The Supply Depot buildings have SquadScale 1-5.
# Men per squad: the user found 232 to be the most a squad will take, and an arena
# with 1000-man squads crashed the game on load (2026-12-06).
MEN_MAX = 232
# Most men in one battle (both sides, in-game numbers). In-game tests on 2026-12-06 with
# 16 vs 16 squads: 3104 men opened the battle, 3136 crashed while opening it (as did 3168,
# 3200 and more). Raising BATTLESIZE in Tweaks.txt to 8192 did not help.
BATTLE_MEN_MAX = 3104

SIZE_KEY = "StartingArmySize"
SIZE_MAX = 5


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


