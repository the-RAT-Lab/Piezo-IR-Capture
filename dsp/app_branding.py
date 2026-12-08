"""Shared title, application icon, and About dialog for both capture modes."""

from pathlib import Path
import tkinter as tk
from tkinter import font, ttk
import webbrowser

from .version import __version__


ASSETS = Path(__file__).resolve().parent.parent / "assets"
PROJECT = "https://github.com/the-RAT-LAB/Piezo-IR-Capture"
RATLAB = "https://theratlab.org"


def activate(label, command):
    label.configure(cursor="hand2", takefocus=True)
    for event in ("<Button-1>", "<Return>", "<space>"):
        label.bind(event, lambda _: command())
    return label


def link(label, url):
    return activate(label, lambda: webbrowser.open(url))


def add_title(parent, size):
    root = parent.winfo_toplevel()
    iconset = ASSETS / "PiezoIRCapture.iconset"
    icon = tk.PhotoImage(master=root, file=iconset / "icon_32x32@2x.png")
    small = tk.PhotoImage(master=root, file=iconset / "icon_32x32.png")
    root.iconphoto(True, icon)
    header = ttk.Frame(parent)
    image = ttk.Label(header, image=small)
    image.image = small
    image.pack(side="left", padx=(0, 8))
    title = ttk.Label(header, text="Piezo IR Capture", font=("TkDefaultFont", size, "bold"))
    link(title, PROJECT).pack(side="left")

    def about():
        if "about" in root.children:
            dialog = root.children["about"]
            dialog.lift()
            dialog.focus_set()
            return
        dialog = tk.Toplevel(root, name="about")
        dialog.title("About Piezo IR Capture")
        dialog.transient(root)
        panel = ttk.Frame(dialog, padding=20)
        panel.pack()
        ttk.Label(panel, image=icon).pack()
        body = font.nametofont("TkDefaultFont")
        title_font = (body.actual("family"), body.actual("size") + 4, "bold")
        link(ttk.Label(panel, text="Piezo IR Capture", font=title_font), PROJECT).pack(pady=8)
        ttk.Label(panel, text=f"Version {__version__}").pack(pady=(0, 8))
        credits = ttk.Frame(panel)
        credits.pack()
        for text, url in (
            ("created by ", None), ("Violet Colwell", "https://github.com/WheatleyTheCore"),
            (" and ", None), ("Nico", "https://github.com/Nikoolaid"),
            (" in the ", None), ("the RATLab", RATLAB), (", and adapted by ", None),
            ("V.J. Manzo", "https://vjmanzo.com"),
        ):
            label = ttk.Label(credits, text=text, padding=0)
            if url:
                label.configure(font=(body.actual("family"), body.actual("size"), "underline"))
                link(label, url)
            label.pack(side="left")
        logo = tk.PhotoImage(master=dialog, file=ASSETS / "rat.png")
        badge = ttk.Label(panel, image=logo)
        badge.image = logo
        link(badge, RATLAB).pack(pady=(14, 0))
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    activate(image, about)
    menu = tk.Menu(root)
    if root.tk.call("tk", "windowingsystem") == "aqua":
        application = tk.Menu(menu, name="apple", tearoff=False)
        menu.add_cascade(label="Piezo IR Capture", menu=application)
        root.createcommand("tkAboutDialog", about)
    else:
        application = tk.Menu(menu, tearoff=False)
        menu.add_cascade(label="Help", menu=application)
    application.add_command(label="About Piezo IR Capture", command=about)
    root.configure(menu=menu)
    return header
