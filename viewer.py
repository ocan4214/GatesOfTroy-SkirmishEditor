"""Gates of Troy asset viewer: unit animations and game images.

Units tab: the battle sprites listed in data/Battlegfx.txt. Each sheet is a PCX with
one row per direction (8) and one column per frame. Palette index 0 (magenta) is
transparent and index 1 (cyan) is the shadow.

Images tab: every PCX, TGA and PNG under data/, plus the PCX images inside Data.REZ.
"""

import os
import struct
import tkinter as tk
from collections import OrderedDict
from tkinter import ttk

try:
    from PIL import Image, ImageTk
except ImportError:  # started with pythonw: without this the window just never appears
    from tkinter import messagebox
    tk.Tk().withdraw()
    messagebox.showerror("Asset Viewer", "The viewer needs Pillow. Install it with:\n\n"
                         "python -m pip install pillow")
    raise SystemExit(1)

import common
from common import BG, DATA, DIM, ENC, GOLD, PANEL, REZ, TEXT

UNITS = os.path.join(DATA, "Battle", "Units")
BATTLEGFX = os.path.join(DATA, "Battlegfx.txt")
IMAGE_EXT = (".pcx", ".tga", ".png", ".bmp")
BACKGROUNDS = OrderedDict([("Grass", (92, 104, 58)), ("Sand", (178, 156, 112)),
                           ("Dark", (30, 26, 20)), ("Magenta (raw)", None)])
TRANSPARENT, SHADOW = 0, 1  # palette indexes in the unit sheets
SPEEDS = OrderedDict([("Slow", 140), ("Normal", 70), ("Fast", 35)])


# ---------------------------------------------------------------- decoding
def decode_pcx(b):
    """8-bit PCX -> 'P' image. The game's files let RLE runs cross scan lines and some
    end a few bytes short, which Pillow refuses, so this decodes the stream itself."""
    if len(b) < 128 or b[0] != 0x0A:
        raise ValueError("not a PCX file")
    xmin, ymin, xmax, ymax = struct.unpack_from("<4H", b, 4)
    planes, bpl = b[0x41], struct.unpack_from("<H", b, 0x42)[0]
    if b[3] != 8 or planes != 1:
        raise ValueError("only 8-bit, single-plane PCX is supported")
    w, h = xmax - xmin + 1, ymax - ymin + 1
    has_pal = len(b) > 128 + 769 and b[-769] == 0x0C
    end = len(b) - 769 if has_pal else len(b)
    out = bytearray(bpl * h)
    n, i, o = len(out), 128, 0
    while o < n and i < end:
        c = b[i]
        i += 1
        if c >= 0xC0:
            run = min(c & 0x3F, n - o)
            v = b[i] if i < end else 0
            i += 1
            out[o:o + run] = bytes((v,)) * run
            o += run
        else:
            out[o] = c
            o += 1
    im = Image.frombytes("P", (bpl, h), bytes(out))
    if bpl != w:
        im = im.crop((0, 0, w, h))
    im.putpalette(b[-768:] if has_pal else bytes(v for g in range(256) for v in (g, g, g)))
    return im


def open_image(data, name):
    if name.lower().endswith(".pcx") and data[3:4] == b"\x08" and data[0x41:0x42] == b"\x01":
        return decode_pcx(data)  # 24-bit PCX (3 planes) is standard: Pillow reads it
    import io
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


def flatten(im, bg):
    """Puts a paletted sprite on a background colour: a magenta index 0 is hidden and,
    in sprites that have one, a cyan index 1 is drawn as shadow."""
    if bg is None or im.mode != "P":
        return im.convert("RGBA" if im.mode in ("RGBA", "LA", "PA") else "RGB")
    pal = im.getpalette()[:6]
    if pal[:3] != [255, 0, 255]:
        return im.convert("RGB")  # no colour key in this image
    hidden = {TRANSPARENT}
    shadows = {SHADOW} if pal[3:6] == [0, 255, 255] else set()
    rgb = im.convert("RGB")
    raw = im.tobytes()
    mask = lambda table: Image.frombytes("L", im.size, raw.translate(table))
    shade = bytes(255 if v in shadows else 0 for v in range(256))
    keep = bytes(0 if v in hidden | shadows else 255 for v in range(256))
    base = Image.new("RGB", im.size, bg)
    base.paste(tuple(int(c * 0.55) for c in bg), (0, 0, im.width, im.height), mask(shade))
    base.paste(rgb, (0, 0), mask(keep))
    return base


# ---------------------------------------------------------------- game data
def load_battlegfx():
    """SquadName -> OrderedDict(anim -> dict(file, rot, frames, w, h))."""
    squads = OrderedDict()
    cur = None
    for line in common.read_text(BATTLEGFX).splitlines():
        line = line.split("//")[0]
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "SquadName" and len(parts) > 1:
            cur = squads.setdefault(parts[1], OrderedDict())
        elif cur is not None and len(parts) >= 6:
            try:
                rot, frames, w, h = (int(p) for p in parts[2:6])
            except ValueError:
                continue
            cur[parts[0]] = dict(file=parts[1], rot=rot, frames=frames, w=w, h=h)
    return squads


def unit_files():
    return {f.lower(): os.path.join(UNITS, f) for f in os.listdir(UNITS)}


def rez_index():
    """[(name, offset, size)] of the images in Data.REZ, without reading their data."""
    with open(REZ, "rb") as f:
        head = f.read(12)
        count = struct.unpack_from("<I", head, 4)[0]
        table = f.read(count * 24)
        names = f.read(count * 256)
    out, prev = [], 0
    for i in range(count):
        off, size, _z, _a, _c, end = struct.unpack_from("<6I", table, i * 24)
        name = names[prev:end].rstrip(b"\0").decode(ENC)
        prev = end
        if name.lower().endswith(IMAGE_EXT):
            out.append((name.replace("\\\\", "\\"), off, size))
    return out


def read_rez_entry(off, size):
    with open(REZ, "rb") as f:
        f.seek(off)
        return f.read(size)


class SheetCache:
    def __init__(self, limit=12):
        self.limit, self.items = limit, OrderedDict()

    def get(self, path):
        if path in self.items:
            self.items.move_to_end(path)
            return self.items[path]
        with open(path, "rb") as f:
            im = open_image(f.read(), path)
        self.items[path] = im
        if len(self.items) > self.limit:
            self.items.popitem(last=False)
        return im


# ---------------------------------------------------------------- widgets
def styled_list(parent):
    frame = tk.Frame(parent, bg=PANEL)
    lb = tk.Listbox(frame, bg="#3a3226", fg=TEXT, selectbackground=GOLD, selectforeground=BG,
                    highlightthickness=0, borderwidth=0, activestyle="none", exportselection=False,
                    width=30)
    sb = ttk.Scrollbar(frame, command=lb.yview)
    lb.configure(yscrollcommand=sb.set)
    lb.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, lb


def label(parent, text, **kw):
    return tk.Label(parent, text=text, bg=PANEL, fg=kw.pop("fg", TEXT), **kw)


class UnitsTab(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=BG)
        self.app = app
        self.squads = load_battlegfx()
        self.files = unit_files()
        self.anim = None
        self.frame_no = 0
        self.after_id = None
        self.photo = None

        left = tk.Frame(self, bg=PANEL, padx=8, pady=8)
        left.pack(side="left", fill="y", padx=(8, 4), pady=8)
        label(left, "Search").pack(anchor="w")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.fill_squads())
        tk.Entry(left, textvariable=self.search, bg="#3a3226", fg=TEXT, insertbackground=TEXT,
                 relief="flat").pack(fill="x", pady=(0, 6))
        label(left, "Units", fg=GOLD).pack(anchor="w")
        f, self.squad_lb = styled_list(left)
        f.pack(fill="both", expand=True)
        self.squad_lb.bind("<<ListboxSelect>>", lambda e: self.on_squad())
        label(left, "Animation", fg=GOLD).pack(anchor="w", pady=(8, 0))
        f, self.anim_lb = styled_list(left)
        self.anim_lb.configure(height=10)
        f.pack(fill="x")
        self.anim_lb.bind("<<ListboxSelect>>", lambda e: self.on_anim())

        right = tk.Frame(self, bg=PANEL, padx=8, pady=8)
        right.pack(side="left", fill="both", expand=True, padx=(4, 8), pady=8)
        bar = tk.Frame(right, bg=PANEL)
        bar.pack(fill="x")
        self.play_btn = tk.Button(bar, text="Pause", width=7, command=self.toggle_play,
                                  bg=GOLD, fg=BG, relief="flat")
        self.play_btn.pack(side="left")
        tk.Button(bar, text="<", width=3, command=lambda: self.step(-1), bg=PANEL, fg=TEXT,
                  relief="flat").pack(side="left", padx=(6, 0))
        tk.Button(bar, text=">", width=3, command=lambda: self.step(1), bg=PANEL, fg=TEXT,
                  relief="flat").pack(side="left")
        label(bar, "  Direction").pack(side="left")
        self.direction = tk.IntVar(value=0)
        self.dir_scale = tk.Scale(bar, from_=0, to=7, orient="horizontal", variable=self.direction,
                                  command=lambda v: self.draw(), bg=PANEL, fg=TEXT, length=140,
                                  highlightthickness=0, troughcolor="#3a3226", showvalue=True)
        self.dir_scale.pack(side="left")
        self.all_dirs = tk.BooleanVar(value=False)
        tk.Checkbutton(bar, text="All 8", variable=self.all_dirs, command=self.draw, bg=PANEL,
                       fg=TEXT, selectcolor="#3a3226", activebackground=PANEL).pack(side="left")
        label(bar, "  Speed").pack(side="left")
        self.speed = tk.StringVar(value="Normal")
        ttk.Combobox(bar, textvariable=self.speed, values=list(SPEEDS), width=7,
                     state="readonly").pack(side="left")
        label(bar, "  Zoom").pack(side="left")
        self.zoom = tk.IntVar(value=3)
        tk.Scale(bar, from_=1, to=6, orient="horizontal", variable=self.zoom,
                 command=lambda v: self.draw(), bg=PANEL, fg=TEXT, length=100,
                 highlightthickness=0, troughcolor="#3a3226").pack(side="left")

        self.canvas = tk.Canvas(right, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=(8, 0))
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.info = label(right, "", fg=DIM, anchor="w")
        self.info.pack(fill="x")

        self.playing = True
        self.fill_squads()
        if self.squad_lb.size():
            self.squad_lb.selection_set(0)
            self.on_squad()

    # ---- lists
    def fill_squads(self):
        q = self.search.get().lower()
        self.shown = [s for s in self.squads if q in s.lower()]
        self.squad_lb.delete(0, "end")
        for s in self.shown:
            self.squad_lb.insert("end", common.pretty(s))

    def on_squad(self):
        sel = self.squad_lb.curselection()
        if not sel:
            return
        self.anims = self.squads[self.shown[sel[0]]]
        self.anim_lb.delete(0, "end")
        for name in self.anims:
            self.anim_lb.insert("end", name.title())
        pick = list(self.anims).index("WALK") if "WALK" in self.anims else 0
        self.anim_lb.selection_set(pick)
        self.on_anim()

    def on_anim(self):
        sel = self.anim_lb.curselection()
        if not sel:
            return
        a = dict(list(self.anims.values())[sel[0]])
        path = self.files.get(a["file"].lower())
        a["path"] = path
        try:
            a["sheet"] = self.app.cache.get(path) if path else None
        except (OSError, ValueError) as e:
            a["sheet"], a["error"] = None, str(e)
        self.anim = a
        self.frame_no = 0
        self.draw()
        self.schedule()

    # ---- playback
    def schedule(self):
        if self.after_id:
            self.after_cancel(self.after_id)
            self.after_id = None
        if self.playing and self.anim and self.anim.get("sheet") and self.anim["frames"] > 1:
            self.after_id = self.after(SPEEDS[self.speed.get()], self.tick)

    def tick(self):
        self.after_id = None
        self.step(1)
        self.schedule()

    def step(self, d):
        if self.anim:
            self.frame_no = (self.frame_no + d) % max(1, self.anim["frames"])
            self.draw()

    def toggle_play(self):
        self.playing = not self.playing
        self.play_btn.configure(text="Pause" if self.playing else "Play")
        self.schedule()

    def rotate(self, d):
        self.direction.set((self.direction.get() + d) % 8)
        self.draw()

    # ---- drawing
    def cell(self, sheet, a, row, col):
        w, h = a["w"], a["h"]
        box = (col * w, row * h, col * w + w, row * h + h)
        return flatten(sheet.crop(box), self.app.bg())

    def draw(self):
        c = self.canvas
        c.delete("all")
        a = self.anim
        if not a:
            return
        if not a.get("sheet"):
            c.create_text(20, 20, anchor="nw", fill=TEXT,
                          text="Cannot open %s: %s" % (a["file"], a.get("error", "file not found")))
            return
        sheet, z = a["sheet"], self.zoom.get()
        rows = min(a["rot"], sheet.height // a["h"])
        dirs = range(rows) if self.all_dirs.get() else [min(self.direction.get(), rows - 1)]
        col = min(self.frame_no, sheet.width // a["w"] - 1)
        frames = [self.cell(sheet, a, r, col) for r in dirs]
        w, h = a["w"] * z, a["h"] * z
        per_row = max(1, min(len(frames), c.winfo_width() // max(1, w)))
        bg = self.app.bg() or (255, 0, 255)
        out = Image.new("RGB", (w * per_row, h * ((len(frames) + per_row - 1) // per_row)), bg)
        for i, im in enumerate(frames):
            out.paste(im.resize((w, h), Image.NEAREST), ((i % per_row) * w, (i // per_row) * h))
        self.photo = ImageTk.PhotoImage(out)
        c.create_image(max(0, (c.winfo_width() - out.width) // 2),
                       max(0, (c.winfo_height() - out.height) // 2), anchor="nw", image=self.photo)
        self.info.configure(text="%s   %dx%d cells, %d directions x %d frames   frame %d/%d" % (
            os.path.basename(a["path"]), a["w"], a["h"], rows, a["frames"],
            self.frame_no + 1, a["frames"]))


class ImagesTab(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=BG)
        self.app = app
        self.photo = None
        self.current = None

        left = tk.Frame(self, bg=PANEL, padx=8, pady=8)
        left.pack(side="left", fill="y", padx=(8, 4), pady=8)
        label(left, "Search").pack(anchor="w")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.fill())
        tk.Entry(left, textvariable=self.search, bg="#3a3226", fg=TEXT, insertbackground=TEXT,
                 relief="flat").pack(fill="x", pady=(0, 6))
        tf = tk.Frame(left, bg=PANEL)
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, show="tree", selectmode="browse", height=30)
        self.tree.column("#0", width=300)
        sb = ttk.Scrollbar(tf, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())

        right = tk.Frame(self, bg=PANEL, padx=8, pady=8)
        right.pack(side="left", fill="both", expand=True, padx=(4, 8), pady=8)
        bar = tk.Frame(right, bg=PANEL)
        bar.pack(fill="x")
        label(bar, "Zoom").pack(side="left")
        self.zoom = tk.StringVar(value="Fit")
        z = ttk.Combobox(bar, textvariable=self.zoom, values=["Fit", "1x", "2x", "3x", "4x"],
                         width=5, state="readonly")
        z.pack(side="left")
        z.bind("<<ComboboxSelected>>", lambda e: self.draw())
        self.canvas = tk.Canvas(right, bg=BG, highlightthickness=0)
        xs = ttk.Scrollbar(right, orient="horizontal", command=self.canvas.xview)
        ys = ttk.Scrollbar(right, command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        self.info = label(right, "", fg=DIM, anchor="w")
        self.info.pack(side="bottom", fill="x")
        xs.pack(side="bottom", fill="x")
        ys.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True, pady=(8, 0))
        self.canvas.bind("<Configure>", lambda e: self.zoom.get() == "Fit" and self.draw())

        self.items = self.collect()
        self.fill()

    def collect(self):
        """[(group, relative name, source)] where source is a path or (offset, size)."""
        items = []
        for root, _dirs, files in os.walk(DATA):
            for f in files:
                if f.lower().endswith(IMAGE_EXT):
                    rel = os.path.relpath(os.path.join(root, f), DATA)
                    items.append(("data", rel, os.path.join(root, f)))
        try:
            for name, off, size in rez_index():
                rel = name[5:] if name.lower().startswith("data\\") else name
                items.append(("Data.REZ", rel, (off, size)))
        except OSError:
            pass
        return items

    def fill(self):
        q = self.search.get().lower()
        t = self.tree
        t.delete(*t.get_children())
        self.sources = {}
        folders = {}
        for group, rel, src in self.items:
            if q and q not in rel.lower():
                continue
            parent = folders.get(group)
            if parent is None:
                parent = folders[group] = t.insert("", "end", text=group, open=bool(q))
            path = ""
            parts = rel.replace("/", "\\").split("\\")
            for part in parts[:-1]:
                path += "\\" + part.lower()
                key = (group, path)
                if key not in folders:
                    folders[key] = t.insert(parent, "end", text=part, open=bool(q))
                parent = folders[key]
            iid = t.insert(parent, "end", text=parts[-1])
            self.sources[iid] = (group, rel, src)

    def on_select(self):
        sel = self.tree.selection()
        if not sel or sel[0] not in self.sources:
            return
        group, rel, src = self.sources[sel[0]]
        try:
            if isinstance(src, tuple):
                im = open_image(read_rez_entry(*src), rel)
            else:
                im = self.app.cache.get(src)
            self.current = (rel, im, None)
        except Exception as e:  # unknown or broken image: show why
            self.current = (rel, None, str(e))
        self.draw()

    def draw(self):
        c = self.canvas
        c.delete("all")
        if not self.current:
            return
        rel, im, err = self.current
        if im is None:
            c.create_text(20, 20, anchor="nw", fill=TEXT, text="Cannot open %s: %s" % (rel, err))
            self.info.configure(text=rel)
            return
        shown = flatten(im, self.app.bg()) if im.mode == "P" else im.convert("RGBA")
        z = self.zoom.get()
        if z == "Fit":
            cw, ch = max(1, c.winfo_width()), max(1, c.winfo_height())
            scale = min(cw / im.width, ch / im.height, 4)
            scale = int(scale) if scale >= 1 else scale
        else:
            scale = int(z[:-1])
        size = (max(1, int(im.width * scale)), max(1, int(im.height * scale)))
        shown = shown.resize(size, Image.NEAREST if scale >= 1 else Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(shown)
        c.create_image(0, 0, anchor="nw", image=self.photo)
        c.configure(scrollregion=(0, 0, size[0], size[1]))
        self.info.configure(text="%s   %dx%d %s" % (rel, im.width, im.height, im.mode))


class Viewer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Gates of Troy - Asset Viewer")
        self.geometry("1200x780")
        self.configure(bg=BG)
        self.cache = SheetCache()
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=PANEL, foreground=TEXT, padding=(16, 6))
        style.map("TNotebook.Tab", background=[("selected", GOLD)], foreground=[("selected", BG)])
        style.configure("Treeview", background="#3a3226", fieldbackground="#3a3226", foreground=TEXT,
                        borderwidth=0)
        style.map("Treeview", background=[("selected", GOLD)], foreground=[("selected", BG)])
        style.configure("TCombobox", fieldbackground="#3a3226", background=PANEL, foreground=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", "#3a3226")],
                  foreground=[("readonly", TEXT)])

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=8, pady=(8, 0))
        self.bg_name = tk.StringVar(value="Grass")
        bgc = ttk.Combobox(top, textvariable=self.bg_name, values=list(BACKGROUNDS), width=14,
                           state="readonly")
        bgc.pack(side="right")
        tk.Label(top, text="Background", bg=BG, fg=TEXT).pack(side="right", padx=(0, 4))
        bgc.bind("<<ComboboxSelected>>", lambda e: self.redraw())

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.units = UnitsTab(self.tabs, self)
        self.images = ImagesTab(self.tabs, self)
        self.tabs.add(self.units, text="Units")
        self.tabs.add(self.images, text="Images")

        self.bind("<space>", lambda e: self.units.toggle_play() if self.on_units(e) else None)
        self.bind("<Left>", lambda e: self.units.rotate(-1) if self.on_units(e) else None)
        self.bind("<Right>", lambda e: self.units.rotate(1) if self.on_units(e) else None)

    def on_units(self, event):
        return (self.tabs.select() == str(self.units)
                and not isinstance(event.widget, (tk.Entry, tk.Listbox)))

    def bg(self):
        return BACKGROUNDS[self.bg_name.get()]

    def redraw(self):
        self.units.draw()
        self.images.draw()


ERROR_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "viewer_error.log")


def report_error(*exc):
    """pythonw has no console, so errors go to viewer_error.log and a message box."""
    import traceback
    from tkinter import messagebox
    text = "".join(traceback.format_exception(*exc))
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError:
        pass
    try:
        messagebox.showerror("Asset Viewer error", text[-1500:])
    except tk.TclError:
        pass


if __name__ == "__main__":
    import sys
    try:
        app = Viewer()
        app.report_callback_exception = report_error
        app.mainloop()
    except Exception:
        report_error(*sys.exc_info())
