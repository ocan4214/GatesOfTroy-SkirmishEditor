"""
"Mod profiles" tab: keep sets of changed game files and switch between them.

A profile is a folder in profiles/ holding copies of the data files the editor can change
(Squads.txt, Buildings.txt, Tweaks.txt, CombatModifiers.csv, UnitSpds.txt, formations.csv)
plus a short note. "Apply" copies them into the game's data folder (backing up the
originals first), "Back to the original game" copies every backup back, and a profile can be
exported to a .zip to share and imported again.
"""

import datetime
import os
import re
import shutil
import tkinter as tk
import zipfile
from tkinter import filedialog, messagebox, simpledialog

from common import BG, DIM, GOLD, HERE, TEXT, read_text
from datafile import MANAGED, backup_once, backup_path, data_path, original_text, restore_original
from ui_common import (CHANGED, FIELD_BG, GAP, MUTED, PAD, SURFACE, ActionBar, Card, button, listbox, split,
                       wrap_label)

PROFILE_DIR = os.path.join(HERE, "profiles")
NOTE = "profile.txt"


def changed_files():
    """Managed files that differ from the game's original."""
    out = []
    for name in MANAGED:
        p = data_path(name)
        if os.path.exists(p) and os.path.exists(backup_path(p)) and read_text(p) != original_text(p):
            out.append(name)
    return out


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9 _.-]", "", name).strip()[:60]


class ProfilesTab(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=BG, padx=PAD, pady=PAD)
        self.app = app
        self.bar = ActionBar(self)
        self.bar.pack(side="bottom", fill="x", pady=(PAD, 0))
        self.bar.button("Back to the original game", self.vanilla, style="Danger.TButton")
        self.bar.button("Import .zip...", self.import_zip)
        self.bar.set("Restart the game after switching profiles.")

        _, left, right = split(self, left_width=260)
        tk.Label(left.body, text="Profiles", bg=SURFACE, fg=TEXT, font="Heading", anchor="w").pack(fill="x")
        button(left.body, "Save as profile...", self.save_profile, primary=True).pack(
            side="bottom", fill="x", pady=(GAP, 0))
        self.list = listbox(left.body)
        self.list.bind("<<ListboxSelect>>", lambda e: self.show())

        page = tk.Frame(right, bg=BG)
        page.pack(fill="both", expand=True, padx=(PAD, 0))
        prof = Card(page, None)
        prof.pack(fill="x")
        self.name = tk.Label(prof.body, text="", bg=SURFACE, fg=GOLD, font="Title", anchor="w")
        self.name.pack(fill="x")
        self.info = wrap_label(prof.body, "", fg=TEXT)
        self.info.pack(fill="x", pady=(4, 0))
        tools = tk.Frame(prof.body, bg=SURFACE)
        tools.pack(fill="x", pady=(PAD, 0))
        self.apply_btn = button(tools, "Apply profile", self.apply, primary=True)
        self.apply_btn.pack(side="left")
        self.export_btn = button(tools, "Export .zip...", self.export)
        self.export_btn.pack(side="left", padx=(GAP // 2, 0))
        self.delete_btn = button(tools, "Delete", self.delete, style="Danger.TButton")
        self.delete_btn.pack(side="left", padx=(GAP // 2, 0))

        files = Card(page, "Game files now")
        files.pack(fill="x", pady=(PAD, 0))
        self.state = {}
        for r, name in enumerate(MANAGED):
            tk.Label(files.body, text=name, bg=SURFACE, fg=TEXT, font="Mono", anchor="w").grid(
                row=r, column=0, sticky="w", pady=2)
            pill = tk.Label(files.body, text="", padx=8, pady=1, font="Small")
            pill.grid(row=r, column=1, sticky="w", padx=(PAD * 2, 0), pady=2)
            self.state[name] = pill
        wrap_label(page, (
            "A profile keeps a copy of the game files you changed, so you can switch between sets of changes "
            "or go back to the original game. An exported .zip holds only the text data files, never game "
            "graphics."), bg=BG, fg=MUTED, font="Small").pack(fill="x", pady=(PAD, 0))
        self.refresh()

    # -- view
    def profiles(self):
        if not os.path.isdir(PROFILE_DIR):
            return []
        return sorted(d for d in os.listdir(PROFILE_DIR) if os.path.isdir(os.path.join(PROFILE_DIR, d)))

    def refresh(self, select=None):
        ch = changed_files()
        for n, pill in self.state.items():
            if n in ch:
                pill.config(text="changed", bg="#4a3a14", fg=CHANGED)
            else:
                pill.config(text="original", bg=FIELD_BG, fg=DIM)
        names = self.profiles()
        self.list.delete(0, "end")
        for n in names:
            self.list.insert("end", n)
        if select in names:
            self.list.selection_set(names.index(select))
        elif names:
            self.list.selection_set(0)
        self.show()

    def selected(self):
        s = self.list.curselection()
        return self.list.get(s[0]) if s else None

    def show(self):
        name = self.selected()
        for b in (self.apply_btn, self.export_btn, self.delete_btn):
            b.state(["!disabled"] if name else ["disabled"])
        if not name:
            self.name.config(text="No profile selected", fg=DIM)
            self.info.config(text="No profiles yet. Change and save some files in the other tabs, then press "
                                  "\"Save as profile\".")
            return
        d = os.path.join(PROFILE_DIR, name)
        files = [f for f in MANAGED if os.path.exists(os.path.join(d, f))]
        note = ""
        if os.path.exists(os.path.join(d, NOTE)):
            note = read_text(os.path.join(d, NOTE)).strip()
        self.name.config(text=name, fg=GOLD)
        self.info.config(text=f"Files: {', '.join(files) or 'none'}" + (f"\n\n{note}" if note else ""))

    # -- actions
    def unsaved_ok(self):
        if self.app.any_unsaved():
            return messagebox.askyesno("Unsaved changes", "Some tabs have unsaved changes; they will be lost. "
                                                          "Continue?")
        return True

    def save_profile(self):
        ch = changed_files()
        if not ch:
            messagebox.showinfo("Nothing changed", "All game files are still the originals; there is nothing to "
                                                   "save. Change and save something in another tab first.")
            return
        name = simpledialog.askstring("Save profile", "Profile name:", parent=self)
        name = safe_name(name or "")
        if not name:
            return
        d = os.path.join(PROFILE_DIR, name)
        if os.path.exists(d) and not messagebox.askyesno("Replace", f"Replace the profile \"{name}\"?"):
            return
        note = simpledialog.askstring("Save profile", "Short description (optional):", parent=self) or ""
        if os.path.exists(d):
            shutil.rmtree(d)
        os.makedirs(d)
        for f in ch:
            shutil.copy2(data_path(f), os.path.join(d, f))
        stamp = datetime.date.today().isoformat()
        with open(os.path.join(d, NOTE), "w", encoding="utf-8") as fh:
            fh.write(f"{note}\n\nSaved {stamp} with Arena Editor. Changed files: {', '.join(ch)}\n")
        self.refresh(select=name)

    def apply(self):
        name = self.selected()
        if not name or not self.unsaved_ok():
            return
        d = os.path.join(PROFILE_DIR, name)
        files = [f for f in MANAGED if os.path.exists(os.path.join(d, f))]
        if not messagebox.askyesno("Apply profile", f"Copy {len(files)} file(s) from \"{name}\" into the game? "
                                                    "Files the profile does not have go back to the original."):
            return
        for f in MANAGED:
            target = data_path(f)
            if f in files:
                backup_once(target)
                shutil.copy2(os.path.join(d, f), target)
            else:
                restore_original(target)
        self.app.reload_data()
        self.refresh(select=name)
        messagebox.showinfo("Applied", f"\"{name}\" is now in the game. Restart the game to use it.")

    def vanilla(self):
        if not self.unsaved_ok():
            return
        if not messagebox.askyesno("Original game", "Copy the original game files back over all files changed "
                                                    "by this editor?"):
            return
        for f in MANAGED:
            restore_original(data_path(f))
        self.app.reload_data()
        self.refresh(select=self.selected())

    def delete(self):
        name = self.selected()
        if name and messagebox.askyesno("Delete profile", f"Delete the profile \"{name}\"? The game files are "
                                                          "not touched."):
            shutil.rmtree(os.path.join(PROFILE_DIR, name))
            self.refresh()

    def export(self):
        name = self.selected()
        if not name:
            return
        path = filedialog.asksaveasfilename(defaultextension=".zip", initialfile=f"{name}.zip",
                                            filetypes=[("Zip file", "*.zip")])
        if not path:
            return
        d = os.path.join(PROFILE_DIR, name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for f in MANAGED + [NOTE]:
                if os.path.exists(os.path.join(d, f)):
                    z.write(os.path.join(d, f), f)
        messagebox.showinfo("Exported", f"Saved {os.path.basename(path)}.")

    def import_zip(self):
        path = filedialog.askopenfilename(filetypes=[("Zip file", "*.zip")])
        if not path:
            return
        name = safe_name(os.path.splitext(os.path.basename(path))[0]) or "Imported"
        d = os.path.join(PROFILE_DIR, name)
        if os.path.exists(d) and not messagebox.askyesno("Replace", f"Replace the profile \"{name}\"?"):
            return
        allowed = {f.lower(): f for f in MANAGED + [NOTE]}
        with zipfile.ZipFile(path) as z:
            members = [m for m in z.namelist() if os.path.basename(m).lower() in allowed and not m.endswith("/")]
            if not any(os.path.basename(m).lower() != NOTE for m in members):
                messagebox.showwarning("Import", "This zip has none of the game files a profile can hold.")
                return
            if os.path.exists(d):
                shutil.rmtree(d)
            os.makedirs(d)
            for m in members:  # only known file names, written flat: nothing outside the profile folder
                with z.open(m) as src, open(os.path.join(d, allowed[os.path.basename(m).lower()]), "wb") as dst:
                    shutil.copyfileobj(src, dst)
        self.refresh(select=name)
        messagebox.showinfo("Imported", f"Imported \"{name}\". Press \"Apply profile\" to put it in the game.")
