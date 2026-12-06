"""
Reads and edits the game's data/Squads.txt without disturbing its layout.

Each squad is a block that starts with an "ID" line and ends with "ENDDEF".
Only existing lines are changed: the key and the tabs after it are kept,
and only the value tokens are replaced. Flags such as CanShoot are switched
on and off by adding or removing the "// " in front of them, which is how
the game's own file does it.
"""

import os
import re
import shutil

ENC = "latin-1"
EOL = "\r\n"


class SquadFile:
    def __init__(self, path):
        self.path = path
        self.backup = path + ".arena_backup"
        self.reload()

    # ------------------------------------------------------------ loading
    def reload(self):
        with open(self.path, "rb") as f:
            self.lines = f.read().decode(ENC).split(EOL)
        self.blocks = {}  # name -> (start, end) line indices, end inclusive (ENDDEF)
        self.order = []
        start = name = None
        for i, line in enumerate(self.lines):
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "ID" and start is None:
                start = i
            elif parts[0] == "Name" and start is not None and len(parts) > 1:
                name = parts[1]
            elif parts[0] == "ENDDEF" and start is not None:
                if name:
                    self.blocks[name] = (start, i)
                    self.order.append(name)
                start = name = None
        self.dirty = False

    # ------------------------------------------------------------ lookup
    def _find(self, name, key):
        """Index of the line whose leading tokens equal key (e.g. 'ARMOURBONUS 1')."""
        start, end = self.blocks[name]
        kt = key.split()
        for i in range(start, end + 1):
            parts = self.lines[i].split()
            if parts[: len(kt)] == kt:
                return i
        return None

    def get(self, name, key, count=1):
        i = self._find(name, key)
        if i is None:
            return None
        vals = self.lines[i].split()[len(key.split()):]
        vals = (vals + [""] * count)[:count]
        return vals

    def set(self, name, key, values):
        """Replaces the values after key, keeping the original spacing."""
        i = self._find(name, key)
        if i is None:
            raise KeyError(f"{name}: no '{key}' line")
        line = self.lines[i]
        spans = [m.span() for m in re.finditer(r"\S+", line)]
        nk = len(key.split())
        values = [str(v) for v in values]
        value_spans = spans[nk: nk + len(values)]
        out = line
        # values beyond the existing tokens are appended, separated by a tab
        extra = values[len(value_spans):]
        if extra:
            cut = spans[-1][1]
            out = out[:cut] + "".join("\t" + v for v in extra) + out[cut:]
        # replace from the right so earlier offsets stay valid
        for (a, b), v in reversed(list(zip(value_spans, values))):
            out = out[:a] + v + out[b:]
        if out != line:
            self.lines[i] = out
            self.dirty = True

    def get_flag(self, name, flag):
        """True if on, False if commented out, None if the squad has no such line."""
        start, end = self.blocks[name]
        for i in range(start, end + 1):
            m = re.match(r"\s*(//\s*)?" + re.escape(flag) + r"\b", self.lines[i])
            if m:
                return m.group(1) is None
        return None

    def set_flag(self, name, flag, on):
        start, end = self.blocks[name]
        for i in range(start, end + 1):
            m = re.match(r"(\s*)(//\s*)?(" + re.escape(flag) + r"\b.*)$", self.lines[i])
            if m:
                new = m.group(1) + ("" if on else "// ") + m.group(3)
                if new != self.lines[i]:
                    self.lines[i] = new
                    self.dirty = True
                return
        raise KeyError(f"{name}: no '{flag}' line")

    def values_of(self, key):
        """All distinct first values used for a key across every squad."""
        out = set()
        for name in self.order:
            v = self.get(name, key)
            if v and v[0]:
                out.add(v[0])
        return sorted(out)

    # ------------------------------------------------------------ saving
    def save(self):
        if not os.path.exists(self.backup):
            shutil.copy2(self.path, self.backup)
        with open(self.path, "wb") as f:
            f.write(EOL.join(self.lines).encode(ENC))
        self.dirty = False

    def has_backup(self):
        return os.path.exists(self.backup)

    def restore_original(self):
        if not self.has_backup():
            return False
        shutil.copy2(self.backup, self.path)
        self.reload()
        return True
