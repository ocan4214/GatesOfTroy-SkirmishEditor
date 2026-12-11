"""Theme and widgets shared by every tab: colours, fonts, ttk styles, layouts that follow the
window size (Flow, Masonry, ActionBar, ScrollFrame), and the base class of the data tabs."""

import os
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

from common import BG, DIM, GOLD, PANEL, TEXT
from datafile import backup_path, restore_original

# ---------------------------------------------------------------- palette
SURFACE = PANEL          # cards
FIELD_BG = "#302a20"     # entries, comboboxes
BORDER = "#3b3427"       # 1px lines around cards and fields
HOVER = "#3a3327"        # hovered buttons and rows
SUNKEN = "#120f0b"       # canvases behind unit artwork
MUTED = "#6f6552"        # placeholders, empty slots
GOLD_HI = "#ddb85f"
CHANGED = "#f0c040"      # value differs from the original game file
BAD = "#5e2a20"          # entry background for a value that is not valid
DANGER = "#e2704d"
DANGER_BG = "#3a1f16"
PLAYER = "#e07a66"
ENEMY = "#7d9ee6"

GAP = 8   # base spacing; everything is a multiple of it
PAD = 12  # inside cards


# ---------------------------------------------------------------- fonts
def _family(root, wanted):
    have = {f.lower() for f in tkfont.families(root)}
    for f in wanted:
        if f.lower() in have:
            return f
    return "TkDefaultFont"


_FONTS = {}  # tkinter deletes a named font when its Font object is garbage collected


def setup_fonts(root):
    ui = _family(root, ["Segoe UI", "Noto Sans", "DejaVu Sans", "Helvetica"])
    mono = _family(root, ["Consolas", "Cascadia Mono", "DejaVu Sans Mono", "Courier New"])
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
        tkfont.nametofont(name).configure(family=ui, size=10)
    tkfont.nametofont("TkFixedFont").configure(family=mono, size=10)
    tkfont.nametofont("TkSmallCaptionFont").configure(family=ui, size=9)
    fonts = {
        "Title": dict(family=ui, size=15, weight="bold"),
        "Heading": dict(family=ui, size=11, weight="bold"),
        "Caption": dict(family=ui, size=8, weight="bold"),
        "Small": dict(family=ui, size=9),
        "Tiny": dict(family=ui, size=8),
        "Strong": dict(family=ui, size=10, weight="bold"),
        "Mono": dict(family=mono, size=10),
    }
    for name, spec in fonts.items():
        if name in _FONTS:
            _FONTS[name].configure(**spec)
        else:
            _FONTS[name] = tkfont.Font(root, name=name, **spec)


# ---------------------------------------------------------------- ttk theme
def apply_theme(root):
    setup_fonts(root)
    root.configure(bg=BG)
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD_BG, bordercolor=BORDER,
                lightcolor=BORDER, darkcolor=BORDER, troughcolor=BG, focuscolor=GOLD,
                selectbackground=GOLD, selectforeground=BG, insertcolor=TEXT, arrowcolor=DIM,
                font="TkDefaultFont")
    s.map(".", foreground=[("disabled", MUTED)])

    # tabs: flat, the selected one joins the page below it
    s.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(GAP, GAP, GAP, 0))
    s.configure("TNotebook.Tab", background=BG, foreground=DIM, padding=(14, 7), borderwidth=0,
                lightcolor=BG, bordercolor=BG, font="Strong")
    s.map("TNotebook.Tab", background=[("selected", SURFACE), ("active", HOVER)],
          foreground=[("selected", GOLD), ("active", TEXT)],
          lightcolor=[("selected", GOLD)], expand=[("selected", (0, 0, 0, 0))])

    # buttons
    s.configure("TButton", background=FIELD_BG, foreground=TEXT, bordercolor=BORDER, lightcolor=FIELD_BG,
                darkcolor=FIELD_BG, padding=(12, 6), focusthickness=0, relief="flat")
    s.map("TButton", background=[("pressed", BORDER), ("active", HOVER)],
          lightcolor=[("active", HOVER)], darkcolor=[("active", HOVER)],
          foreground=[("disabled", MUTED)])
    s.configure("Primary.TButton", background=GOLD, foreground=BG, bordercolor=GOLD, lightcolor=GOLD,
                darkcolor=GOLD, font="Strong")
    s.map("Primary.TButton", background=[("pressed", "#b08b3a"), ("active", GOLD_HI)],
          lightcolor=[("active", GOLD_HI)], darkcolor=[("active", GOLD_HI)], bordercolor=[("active", GOLD_HI)])
    s.configure("Ghost.TButton", background=SURFACE, bordercolor=SURFACE, lightcolor=SURFACE,
                darkcolor=SURFACE, foreground=DIM, padding=(8, 4))
    s.map("Ghost.TButton", background=[("active", HOVER)], foreground=[("active", TEXT)],
          bordercolor=[("active", HOVER)], lightcolor=[("active", HOVER)], darkcolor=[("active", HOVER)])
    s.configure("Danger.TButton", foreground=DANGER)
    s.map("Danger.TButton", background=[("active", DANGER_BG)], lightcolor=[("active", DANGER_BG)],
          darkcolor=[("active", DANGER_BG)])

    # fields
    for w in ("TEntry", "TCombobox", "TSpinbox"):
        s.configure(w, fieldbackground=FIELD_BG, foreground=TEXT, bordercolor=BORDER, lightcolor=FIELD_BG,
                    darkcolor=FIELD_BG, padding=(6, 3), arrowsize=12, insertcolor=TEXT)
        s.map(w, bordercolor=[("focus", GOLD)], lightcolor=[("focus", FIELD_BG)],
              fieldbackground=[("readonly", FIELD_BG), ("disabled", SURFACE)],
              foreground=[("readonly", TEXT), ("disabled", MUTED)],
              background=[("active", HOVER), ("!active", FIELD_BG)], arrowcolor=[("active", TEXT)])
    s.configure("Changed.TCombobox", foreground=CHANGED)
    s.map("Changed.TCombobox", foreground=[("readonly", CHANGED), ("!disabled", CHANGED)])
    root.option_add("*TCombobox*Listbox.background", FIELD_BG)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", GOLD)
    root.option_add("*TCombobox*Listbox.selectForeground", BG)
    root.option_add("*TCombobox*Listbox.font", "TkDefaultFont")

    for w, bg in (("TCheckbutton", BG), ("TRadiobutton", BG), ("Card.TCheckbutton", SURFACE),
                  ("Card.TRadiobutton", SURFACE)):
        s.configure(w, background=bg, foreground=TEXT, indicatorbackground=FIELD_BG,
                    indicatorforeground=GOLD, indicatormargin=(0, 0, 6, 0), focusthickness=0)
        s.map(w, background=[("active", bg)], indicatorbackground=[("pressed", BORDER), ("selected", FIELD_BG)])

    # scrollbars: thin, dark, no arrows
    for orient in ("Vertical", "Horizontal"):
        name = f"{orient}.TScrollbar"
        s.layout(name, [(f"{orient}.Scrollbar.trough", {"sticky": "nsew", "children": [
            (f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nsew"})]})])
        s.configure(name, troughcolor=SURFACE, background=BORDER, bordercolor=SURFACE, lightcolor=BORDER,
                    darkcolor=BORDER, gripcount=0, arrowsize=10)
        s.map(name, background=[("pressed", MUTED), ("active", MUTED)],
              lightcolor=[("active", MUTED)], darkcolor=[("active", MUTED)])

    s.configure("Treeview", background=SUNKEN, fieldbackground=SUNKEN, foreground=TEXT, borderwidth=0,
                bordercolor=SUNKEN, lightcolor=SUNKEN, darkcolor=SUNKEN)
    s.map("Treeview", background=[("selected", "#4a3a1c")], foreground=[("selected", TEXT)])
    s.configure("TPanedwindow", background=BG)

    # The mouse wheel scrolls the panel under the pointer; it never changes a combobox or spinbox
    # value by accident while the page is being scrolled.
    for cls in ("TCombobox", "TSpinbox"):
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            root.unbind_class(cls, seq)
    root.bind_all("<MouseWheel>", _wheel, add="+")
    root.bind_all("<Shift-MouseWheel>", lambda e: _wheel(e, horizontal=True), add="+")
    root.bind_all("<Button-4>", _wheel, add="+")
    root.bind_all("<Button-5>", _wheel, add="+")


NATIVE_WHEEL = {"Listbox", "Treeview", "Text"}


def _wheel(e, horizontal=False):
    try:
        w = e.widget.winfo_containing(e.x_root, e.y_root)
    except (KeyError, tk.TclError, AttributeError):
        return
    if w is None or w.winfo_class() in NATIVE_WHEEL:
        return  # these scroll themselves
    if getattr(e, "num", None) in (4, 5):
        steps = -1 if e.num == 4 else 1
    else:
        steps = -1 if e.delta > 0 else 1
        if abs(e.delta) >= 120:
            steps *= abs(e.delta) // 120
    while w is not None:
        target = getattr(w, "wheel_target", None)
        if target is not None:
            target(steps, horizontal)
            return
        w = w.master


def make_scrollable(canvas):
    """Lets the mouse wheel scroll a canvas (and every widget inside it)."""
    def scroll(steps, horizontal):
        view = canvas.xview if horizontal else canvas.yview
        lo, hi = view()
        if lo <= 0 and hi >= 1:
            return
        (canvas.xview_scroll if horizontal else canvas.yview_scroll)(steps * 2, "units")
    canvas.wheel_target = scroll
    canvas.configure(yscrollincrement=16, xscrollincrement=16)


# ---------------------------------------------------------------- small widgets
def caption(parent, text, bg=SURFACE):
    """Small upper-case section label."""
    return tk.Label(parent, text=text.upper(), bg=bg, fg=DIM, font="Caption", anchor="w")


def label(parent, text="", fg=TEXT, bg=SURFACE, font=None, **kw):
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or "TkDefaultFont", **kw)


def wrap_label(parent, text="", fg=DIM, bg=SURFACE, font=None, pad=0, **kw):
    """A label whose text wraps to the width it is given."""
    lab = tk.Label(parent, text=text, bg=bg, fg=fg, font=font or "TkDefaultFont", justify="left", anchor="w",
                   **kw)
    lab.bind("<Configure>", lambda e: lab.configure(wraplength=max(80, e.width - pad)))
    return lab


def button(parent, text, cmd, primary=False, side=None, style=None):
    """A themed button. Packs it to the given side when side is set."""
    b = ttk.Button(parent, text=text, command=cmd, style=style or ("Primary.TButton" if primary else "TButton"),
                   takefocus=False)
    if side:
        b.pack(side=side, padx=(GAP // 2, 0))
    return b


def entry(parent, var, width=8, justify="right", font=None):
    """A plain entry for numbers in forms (a tk.Entry, so its colours can mark changes)."""
    return tk.Entry(parent, textvariable=var, width=width, justify=justify, relief="flat", bd=3,
                    bg=FIELD_BG, fg=TEXT, insertbackground=TEXT, disabledbackground=SURFACE,
                    disabledforeground=MUTED, highlightthickness=1, highlightbackground=BORDER,
                    highlightcolor=GOLD, font=font or "TkDefaultFont")


class SearchEntry(ttk.Frame):
    """An entry with grey placeholder text while it is empty."""

    def __init__(self, master, var, placeholder="Search", width=20):
        super().__init__(master, style="TFrame")
        self.var = var
        self.entry = ttk.Entry(self, textvariable=var, width=width)
        self.entry.pack(fill="x")
        self.hint = tk.Label(self, text=placeholder, bg=FIELD_BG, fg=MUTED, cursor="xterm")
        self.hint.bind("<Button-1>", lambda e: self.entry.focus_set())
        self.entry.bind("<Escape>", lambda e: var.set(""))
        var.trace_add("write", lambda *a: self._sync())
        self._sync()

    def _sync(self):
        if self.var.get():
            self.hint.place_forget()
        else:
            self.hint.place(x=8, rely=0.5, anchor="w")


class Segmented(tk.Frame):
    """A row of joined toggle buttons for one choice (like radio buttons)."""

    def __init__(self, master, var, options, command=None, bg=SURFACE, colors=None):
        super().__init__(master, bg=BORDER, padx=1, pady=1)
        self.var, self.command, self.colors = var, command, colors or {}
        self.items = {}
        for i, (value, text) in enumerate(options):
            b = tk.Label(self, text=text, padx=12, pady=4, cursor="hand2", font="TkDefaultFont")
            b.pack(side="left", padx=(0 if i == 0 else 1, 0))
            b.bind("<Button-1>", lambda e, v=value: self.pick(v))
            self.items[value] = b
        var.trace_add("write", lambda *a: self.paint())
        self.paint()

    def pick(self, value):
        if self.var.get() != value:
            self.var.set(value)
            if self.command:
                self.command()

    def paint(self):
        for value, b in self.items.items():
            on = self.var.get() == value
            b.configure(bg=self.colors.get(value, GOLD) if on else FIELD_BG, fg=BG if on else TEXT,
                        font="Strong" if on else "TkDefaultFont")


def field(parent, text, widget_factory, bg=SURFACE, hint=None):
    """A form field: a small label above its control (and an optional hint after it)."""
    f = tk.Frame(parent, bg=bg)
    tk.Label(f, text=text, bg=bg, fg=DIM, font="Small", anchor="w").pack(anchor="w")
    row = tk.Frame(f, bg=bg)
    row.pack(anchor="w", pady=(2, 0))
    w = widget_factory(row)
    w.pack(side="left")
    f.hint = tk.Label(row, text=hint or "", bg=bg, fg=MUTED, font="Small")
    if hint is not None:
        f.hint.pack(side="left", padx=(6, 0))
    f.control = w
    return f


class Tooltip:
    """A small note shown when the pointer rests on a widget."""

    def __init__(self, widget, text):
        self.widget, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def schedule(self, _=None):
        self.job = self.widget.after(500, self.show)

    def show(self):
        if self.tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 8
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg="#0d0b08", fg=TEXT, justify="left", padx=8, pady=5,
                 wraplength=320, highlightthickness=1, highlightbackground=BORDER, font="Small").pack()

    def hide(self, _=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


# ---------------------------------------------------------------- cards
class Card(tk.Frame):
    """A flat panel with an optional title row. Put content in .body; .tools is the right side
    of the title row, for small buttons or counts."""

    def __init__(self, master, title=None, padding=PAD, title_fg=TEXT, title_font="Heading"):
        super().__init__(master, bg=SURFACE, highlightthickness=1, highlightbackground=BORDER)
        self.head = tk.Frame(self, bg=SURFACE)
        self.tools = tk.Frame(self.head, bg=SURFACE)
        self.title = None
        if title is not None:
            self.head.pack(fill="x", padx=padding, pady=(padding - 2, 0))
            self.title = tk.Label(self.head, text=title, bg=SURFACE, fg=title_fg, font=title_font, anchor="w")
            self.title.pack(side="left")
            self.tools.pack(side="right")
        self.body = tk.Frame(self, bg=SURFACE)
        self.body.pack(fill="both", expand=True, padx=padding, pady=padding)


def panel(parent, title=None, **pack):
    """A Card packed into parent; returns the frame to put content in."""
    c = Card(parent, title)
    c.pack(**pack)
    return c.body


def split(parent, left_width=280, min_left=200, min_right=360):
    """A side list and a main area with a draggable divider. Returns (paned, left, right)."""
    pw = tk.PanedWindow(parent, orient="horizontal", bg=BG, bd=0, sashwidth=GAP + 2, sashrelief="flat",
                        showhandle=False, opaqueresize=True)
    pw.pack(fill="both", expand=True)
    left, right = Card(pw), tk.Frame(pw, bg=BG)
    pw.add(left, minsize=min_left, width=left_width, stretch="never")
    pw.add(right, minsize=min_right, stretch="always")
    return pw, left, right


def listbox(parent, height=10, width=24):
    """A dark list with its own scrollbar, packed to fill parent."""
    holder = tk.Frame(parent, bg=SUNKEN, highlightthickness=1, highlightbackground=BORDER)
    holder.pack(fill="both", expand=True, pady=(GAP, 0))
    lb = tk.Listbox(holder, bg=SUNKEN, fg=TEXT, selectbackground="#4a3a1c", selectforeground=TEXT,
                    activestyle="none", relief="flat", bd=0, highlightthickness=0, height=height, width=width,
                    exportselection=False)
    sb = ttk.Scrollbar(holder, orient="vertical", command=lb.yview)
    lb.configure(yscrollcommand=lambda lo, hi: _autohide(sb, lo, hi, side="right", fill="y"))
    lb.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=4)
    return lb


def _autohide(sb, lo, hi, **pack):
    if float(lo) <= 0 and float(hi) >= 1:
        sb.pack_forget()
    elif not sb.winfo_ismapped():
        sb.pack(**pack)
    sb.set(lo, hi)


# ---------------------------------------------------------------- layouts that follow the width
class ScrollFrame(tk.Frame):
    """A scrolling area; put widgets in .inner. By default .inner is as wide as the view, so its
    content can wrap; with horizontal=True it may be wider and scrolls sideways too.
    Scrollbars only show when they are needed."""

    def __init__(self, master, bg=SURFACE, horizontal=False):
        super().__init__(master, bg=bg)
        self.horizontal = horizontal
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=50, height=50)
        self.vs = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=lambda lo, hi: self._bar(self.vs, lo, hi, 0, 1, "ns"))
        if horizontal:
            self.hs = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
            self.canvas.configure(xscrollcommand=lambda lo, hi: self._bar(self.hs, lo, hi, 1, 0, "ew"))
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self._fit())
        self.canvas.bind("<Configure>", lambda e: self._fit())
        make_scrollable(self.canvas)

    def _bar(self, sb, lo, hi, row, col, sticky):
        if float(lo) <= 0 and float(hi) >= 1:
            sb.grid_remove()
        else:
            sb.grid(row=row, column=col, sticky=sticky)
        sb.set(lo, hi)

    def _fit(self):
        cw = self.canvas.winfo_width()
        width = max(cw, self.inner.winfo_reqwidth()) if self.horizontal else cw
        if width > 1:
            self.canvas.itemconfigure(self.window, width=width)
        self.canvas.configure(scrollregion=(0, 0, width, self.inner.winfo_reqheight()))

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)
        self.canvas.xview_moveto(0)


class _Placed(tk.Frame):
    """Base for frames that place their children themselves and set their own height."""

    def __init__(self, master, bg):
        super().__init__(master, bg=bg, height=1)
        self.items = []
        self._last = None
        self.bind("<Configure>", lambda e: self.layout())

    def add(self, *widgets):
        self.items += widgets
        self.after_idle(self.layout)
        return widgets[0] if len(widgets) == 1 else widgets

    def layout(self):
        raise NotImplementedError

    def _height(self, h):
        if int(self.cget("height")) != h:
            self.configure(height=max(1, h))


class Flow(_Placed):
    """Lays its children out left to right and starts a new line when the width runs out."""

    def __init__(self, master, bg=SURFACE, gap=GAP * 2, row_gap=GAP, align="left"):
        super().__init__(master, bg)
        self.gap, self.row_gap, self.align = gap, row_gap, align

    def natural_width(self):
        ws = [w.winfo_reqwidth() for w in self.items]
        return sum(ws) + self.gap * max(0, len(ws) - 1)

    def layout(self):
        W = self.winfo_width()
        if W <= 1:
            return
        rows, row, x = [], [], 0
        for w in self.items:
            rw = w.winfo_reqwidth()
            if row and x + self.gap + rw > W:
                rows.append(row)
                row, x = [], 0
            x += (self.gap if row else 0) + rw
            row.append(w)
        if row:
            rows.append(row)
        y = 0
        for row in rows:
            width = sum(w.winfo_reqwidth() for w in row) + self.gap * (len(row) - 1)
            x = max(0, W - width) if self.align == "right" else 0
            h = max(w.winfo_reqheight() for w in row)
            for w in row:
                w.place(x=x, y=y + (h - w.winfo_reqheight()) // 2)
                x += w.winfo_reqwidth() + self.gap
            y += h + self.row_gap
        self._height(y - self.row_gap if rows else 1)


class Masonry(_Placed):
    """Cards in as many columns as fit (each at least min_col wide); every card goes into the
    shortest column, so columns of different heights leave no holes."""

    def __init__(self, master, bg=BG, min_col=250, max_cols=4, gap=GAP + 2):
        super().__init__(master, bg)
        self.min_col, self.max_cols, self.gap = min_col, max_cols, gap

    def layout(self):
        W = self.winfo_width()
        if W <= 1:
            return
        n = max(1, min(self.max_cols, len(self.items) or 1, (W + self.gap) // (self.min_col + self.gap)))
        colw = (W - self.gap * (n - 1)) / n
        heights = [0] * n
        for w in self.items:
            c = heights.index(min(heights))
            w.place(x=round(c * (colw + self.gap)), y=heights[c], width=round(colw))
            heights[c] += w.winfo_reqheight() + self.gap
        self._height(max(heights) - self.gap)


class ActionBar(_Placed):
    """A status text on the left and buttons on the right. When both do not fit on one line, the
    text goes on top and the buttons wrap below it, right-aligned."""

    def __init__(self, master, bg=BG):
        super().__init__(master, bg)
        self.status = tk.Label(self, text="", bg=bg, fg=DIM, anchor="w", justify="left")
        self.buttons = []

    def button(self, text, cmd, primary=False, style=None):
        b = button(self, text, cmd, primary, style=style)
        self.buttons.insert(0, b)  # added right to left, so the first one ends up rightmost
        self.after_idle(self.layout)
        return b

    def set(self, text, fg=DIM):
        self.status.configure(text=text, fg=fg)
        self.after_idle(self.layout)

    def layout(self):
        W = self.winfo_width()
        if W <= 1:
            return
        g = GAP // 2 + 2
        bw = sum(b.winfo_reqwidth() for b in self.buttons) + g * max(0, len(self.buttons) - 1)
        bh = max([b.winfo_reqheight() for b in self.buttons] or [0])
        self.status.configure(wraplength=0)
        sw = self.status.winfo_reqwidth() if self.status.cget("text") else 0
        if sw + 2 * GAP + bw <= W:  # one line
            self.status.place(x=0, y=(bh - self.status.winfo_reqheight()) // 2)
            x = W - bw
            for b in self.buttons:
                b.place(x=x, y=0)
                x += b.winfo_reqwidth() + g
            self._height(max(bh, self.status.winfo_reqheight()))
            return
        y = 0
        if sw:
            self.status.configure(wraplength=W)
            self.status.place(x=0, y=0)
            y = self.status.winfo_reqheight() + GAP // 2
        rows, row, x = [], [], 0
        for b in self.buttons:
            rw = b.winfo_reqwidth()
            if row and x + g + rw > W:
                rows.append(row)
                row, x = [], 0
            x += (g if row else 0) + rw
            row.append(b)
        if row:
            rows.append(row)
        for row in rows:
            width = sum(b.winfo_reqwidth() for b in row) + g * (len(row) - 1)
            x = max(0, W - width)
            for b in row:
                b.place(x=x, y=y)
                x += b.winfo_reqwidth() + g
            y += bh + g
        self._height(y - g)


# ---------------------------------------------------------------- value cells
class Invalid(Exception):
    """Raised by DataTab.collect() with a message saying why the file cannot be saved."""


class Cell(tk.Entry):
    """An entry that turns gold when it differs from the original and red when not a number."""

    def __init__(self, master, value, original, on_change, width=5, numeric=True):
        self.var = tk.StringVar(value=value)
        super().__init__(master, textvariable=self.var, width=width, justify="right" if numeric else "left",
                         relief="flat", bd=2, bg=FIELD_BG, fg=TEXT, insertbackground=TEXT,
                         highlightthickness=1, highlightbackground=BORDER, highlightcolor=GOLD, font="Mono")
        self.original = original
        self.numeric = numeric
        self.on_change = on_change
        self.var.trace_add("write", lambda *a: self.changed())
        self.paint()

    def valid(self):
        v = self.var.get().strip()
        if not self.numeric:
            return bool(v) and " " not in v
        try:
            float(v)
            return True
        except ValueError:
            return False

    def paint(self):
        v = self.var.get().strip()
        self.configure(bg=FIELD_BG if self.valid() else BAD,
                       fg=CHANGED if v != self.original else TEXT)

    def changed(self):
        self.paint()
        self.on_change(self)


# ---------------------------------------------------------------- data tabs
class DataTab(tk.Frame):
    """Base for a tab that edits one data file: Save / Discard / Restore buttons and a status line.

    Subclasses build their view in build(), fill it in load() from self.text, and
    return the edited text from collect() (None if a value is invalid)."""

    FILE = None  # path of the data file
    LABEL = "file"

    def __init__(self, master, app):
        super().__init__(master, bg=BG, padx=PAD, pady=PAD)
        self.app = app
        self.dirty = False
        self.bar = ActionBar(self)
        self.bar.pack(side="bottom", fill="x", pady=(PAD, 0))
        self.bar.button("Save to game", self.save, primary=True)
        self.bar.button("Discard changes", self.discard)
        self.bar.button(f"Restore original {os.path.basename(self.FILE)}", self.restore, style="Danger.TButton")
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.build()
        self.reload()

    # -- for subclasses
    def build(self):
        raise NotImplementedError

    def load(self):
        raise NotImplementedError

    def collect(self):
        raise NotImplementedError

    # -- shared
    def reload(self):
        from common import read_text
        from datafile import original_text
        self.text = read_text(self.FILE)
        self.orig = original_text(self.FILE)
        self.dirty = False
        self.load()
        self.set_status()

    def mark(self, *_):
        self.dirty = True
        self.set_status("Unsaved changes")

    def set_status(self, text=None):
        if text is None:
            text = ("Values that differ from the original are shown in gold."
                    if os.path.exists(backup_path(self.FILE)) else "This file is the game's original.")
        self.bar.set(text, CHANGED if self.dirty else DIM)

    def has_unsaved(self):
        return self.dirty

    def save(self):
        try:
            text = self.collect()
        except Invalid as e:
            messagebox.showwarning("Cannot save", str(e))
            return
        if text is None:
            messagebox.showwarning("Invalid value", "Fix the values marked red first.")
            return
        from datafile import save_text
        try:
            save_text(self.FILE, text)
        except OSError as e:
            messagebox.showerror("Error", f"Could not save: {e}")
            return
        self.reload()
        self.set_status(f"Saved {os.path.basename(self.FILE)}. Restart the game to see the changes.")

    def discard(self):
        if self.dirty and messagebox.askyesno("Discard", "Throw away your unsaved changes?"):
            self.reload()

    def restore(self):
        name = os.path.basename(self.FILE)
        if not os.path.exists(backup_path(self.FILE)):
            messagebox.showinfo("Restore", f"{name} has not been changed; it is already the original.")
            return
        if messagebox.askyesno("Restore original", f"Put the game's original {name} back? "
                                                   "All your changes to it will be lost."):
            restore_original(self.FILE)
            self.reload()
            self.set_status(f"{name} is back to the original.")
