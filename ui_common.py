"""Widgets shared by the data editor tabs."""

import os
import tkinter as tk
from tkinter import messagebox

from common import BG, DIM, GOLD, PANEL, TEXT
from datafile import backup_path, restore_original

FIELD_BG = "#3a3226"
CHANGED = "#f0c040"  # value differs from the original game file
BAD = "#6a2a20"


class Invalid(Exception):
    """Raised by DataTab.collect() with a message saying why the file cannot be saved."""


def button(parent, text, cmd, primary=False, side="right"):
    b = tk.Button(parent, text=text, command=cmd, relief="flat", padx=12, pady=6,
                  bg=GOLD if primary else FIELD_BG, fg="#1e1a14" if primary else TEXT,
                  activebackground="#e0bb63", font=("Segoe UI", 10, "bold" if primary else "normal"))
    b.pack(side=side, padx=3)
    return b


def panel(parent, title=None, **pack):
    f = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=GOLD, padx=8, pady=8)
    f.pack(**pack)
    if title:
        tk.Label(f, text=title, bg=PANEL, fg=GOLD, font=("Georgia", 13, "bold")).pack(anchor="w")
    return f


def listbox(parent, height=20, width=28):
    holder = tk.Frame(parent, bg=PANEL)
    holder.pack(fill="both", expand=True, pady=(6, 0))
    lb = tk.Listbox(holder, bg="#14110c", fg=TEXT, selectbackground=GOLD, selectforeground="#1e1a14",
                    activestyle="none", relief="flat", highlightthickness=0, height=height, width=width,
                    font=("Segoe UI", 10), exportselection=False)
    sb = tk.Scrollbar(holder, orient="vertical", command=lb.yview)
    lb.configure(yscrollcommand=sb.set)
    lb.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return lb


class ScrollFrame(tk.Frame):
    """A frame with a vertical (and optional horizontal) scrollbar; put widgets in .inner."""

    def __init__(self, master, bg=PANEL, horizontal=False):
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        vs = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vs.set)
        if horizontal:
            hs = tk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
            self.canvas.configure(xscrollcommand=hs.set)
            hs.pack(side="bottom", fill="x")
        vs.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120), "units")

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)


class Cell(tk.Entry):
    """An entry that turns gold when it differs from the original and red when not a number."""

    def __init__(self, master, value, original, on_change, width=5, numeric=True):
        self.var = tk.StringVar(value=value)
        super().__init__(master, textvariable=self.var, width=width, justify="right" if numeric else "left",
                         relief="flat",
                         bg=FIELD_BG, fg=TEXT, insertbackground=TEXT, font=("Consolas", 10))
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


class DataTab(tk.Frame):
    """Base for a tab that edits one data file: Save / Discard / Restore buttons and a status line.

    Subclasses build their view in build(), fill it in load() from self.text, and
    return the edited text from collect() (None if a value is invalid)."""

    FILE = None  # path of the data file
    LABEL = "file"

    def __init__(self, master, app):
        super().__init__(master, bg=BG, padx=10, pady=10)
        self.app = app
        self.dirty = False
        bottom = tk.Frame(self, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        self.status = tk.Label(bottom, text="", bg=BG, fg=DIM, anchor="w", justify="left")
        self.status.pack(side="left", fill="x", expand=True)
        button(bottom, "Save to game", self.save, primary=True)
        button(bottom, "Discard unsaved changes", self.discard)
        button(bottom, f"Restore original {os.path.basename(self.FILE)}", self.restore)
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
        self.set_status("Unsaved changes.")

    def set_status(self, text=None):
        if text is None:
            text = ("Changed values are shown in gold." if os.path.exists(backup_path(self.FILE))
                    else "This file is the game's original.")
        self.status.config(text=text, fg=CHANGED if self.dirty else DIM)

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
