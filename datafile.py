"""
Shared helpers for editing the game's data files in place.

Every editor keeps a file's bytes as they are and only swaps the value tokens it
changes, so an unchanged file saves back byte for byte. The first save of a file
makes "<file>.arena_backup", which "Restore original" copies back.
"""

import os
import re
import shutil

from common import DATA, read_text, write_text

# The nine resources in the order the game really uses. The comment header in
# Squads.txt says "Gld Fd Wd BM Cop Tin Hrs Gem Inc", but that is out of date: in
# Buildings.txt the gold mine fills slot 1, farms 2, the iron mine 3, the brick maker 4,
# the horse paddock 5, the marble mine 6, the copper mine 7, the lumber mill 8 and
# the silver mine 9 (the same order as the header in the maps' cities.txt).
RESOURCES = ["Gold", "Food", "Iron", "Build. mat.", "Horses", "Marble", "Copper", "Wood", "Silver"]

# Files the editor can change; mod profiles save and apply these.
MANAGED = ["Squads.txt", "Buildings.txt", "Tweaks.txt", "CombatModifiers.csv", "UnitSpds.txt", "formations.csv"]

# 13 terrain types (UnitSpds.txt header, patches.csv) and 11 unit types (CombatModifiers.csv).
TERRAIN_TYPES = ["Grass", "Mountains", "Wood", "Sand", "Sea", "Swamp", "Desert mnt", "Hills", "Dunes",
                 "Harbour", "Beach", "River", "Coast"]

NUM = re.compile(r"-?\d+(?:\.\d+)?")
TOKEN = re.compile(r"\S+")


def data_path(name):
    return os.path.join(DATA, name)


def backup_path(path):
    return path + ".arena_backup"


def backup_once(path):
    """Copies the file to its .arena_backup the first time it is changed."""
    if os.path.exists(path) and not os.path.exists(backup_path(path)):
        shutil.copy2(path, backup_path(path))


def original_text(path):
    """The game's original text: the backup if there is one, else the file itself."""
    b = backup_path(path)
    return read_text(b if os.path.exists(b) else path)


def save_text(path, text):
    backup_once(path)
    write_text(path, text)


def restore_original(path):
    """Copies the backup back. Returns False if the file was never changed."""
    b = backup_path(path)
    if not os.path.exists(b):
        return False
    shutil.copy2(b, path)
    return True


def split_lines(text):
    """Lines with their own line endings, so "".join() gives the text back."""
    return text.splitlines(keepends=True)


def replace_tokens(line, values, pattern=TOKEN, start=0):
    """Replaces the matches of pattern in line, from match number start on, with values.
    Spacing and anything after the replaced tokens stay as they are."""
    spans = [m.span() for m in pattern.finditer(line)][start:start + len(values)]
    out, last = [], 0
    for (a, b), v in zip(spans, values):
        out.append(line[last:a])
        out.append(str(v))
        last = b
    out.append(line[last:])
    return "".join(out)


def tokens(line, pattern=TOKEN):
    return pattern.findall(line)
