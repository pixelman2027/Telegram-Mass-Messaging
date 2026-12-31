# -*- coding: utf-8 -*-
"""اجزای مشترک ظاهر برنامه."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..config import ACCENT, BG, INK, MUTED, PANEL

FONT = "Segoe UI"


def apply_style(root: tk.Tk):
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=INK, font=(FONT, 10))
    style.configure("TButton", font=(FONT, 9), padding=(10, 7))
    style.configure("Accent.TButton", background=ACCENT, foreground="white", font=(FONT, 10, "bold"))
    style.map("Accent.TButton", background=[("active", "#2545B5")])
    style.configure("Treeview", rowheight=28, font=(FONT, 9), background="white", fieldbackground="white")
    style.configure("Treeview.Heading", font=(FONT, 9, "bold"))
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", padding=(16, 8), font=(FONT, 10, "bold"))
    style.configure("TCheckbutton", background=PANEL, font=(FONT, 9))
    style.configure("TRadiobutton", background=PANEL, font=(FONT, 9))


def panel(parent, title: str, subtitle: str = "", wrap: int = 980) -> tk.Frame:
    frame = tk.Frame(parent, bg=PANEL, highlightbackground="#E4E7EC", highlightthickness=1)
    tk.Label(frame, text=title, bg=PANEL, fg=INK, font=(FONT, 11, "bold"), anchor="e").pack(fill="x", padx=14, pady=(12, 2))
    if subtitle:
        tk.Label(frame, text=subtitle, bg=PANEL, fg=MUTED, font=(FONT, 9), anchor="e", justify="right",
                 wraplength=wrap).pack(fill="x", padx=14, pady=(0, 10))
    return frame


def labeled_entry(parent, label: str, var: tk.Variable, show: str | None = None, width: int = 30):
    block = tk.Frame(parent, bg=PANEL)
    tk.Label(block, text=label, bg=PANEL, fg=INK, font=(FONT, 9, "bold"), anchor="e").pack(fill="x")
    ent = tk.Entry(block, textvariable=var, show=show, width=width, justify="right", font=(FONT, 10),
                   relief="solid", bd=1)
    ent.pack(fill="x", ipady=5, pady=(4, 0))
    return block, ent


def make_tree(parent, columns: list[tuple[str, str, int, str]], selectmode: str = "browse", height: int = 8):
    """columns: (id, عنوان, عرض, anchor). خروجی: (frame, tree)؛ اسکرول‌بار سمت چپ (راست‌به‌چپ)."""
    frame = tk.Frame(parent, bg=PANEL)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings",
                        selectmode=selectmode, height=height)
    for cid, title, width, anchor in columns:
        tree.heading(cid, text=title, anchor="center")
        tree.column(cid, width=width, anchor=anchor)
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side="left", fill="y")
    tree.pack(side="right", fill="both", expand=True)
    return frame, tree


def rebuild_tree(tree: ttk.Treeview, rows: list[tuple[str, tuple]]):
    """جدول را از نو می‌سازد ولی محل اسکرول و ردیف‌های انتخاب‌شده را نگه می‌دارد."""
    selected = set(tree.selection())
    top = tree.yview()[0]
    tree.delete(*tree.get_children())
    for iid, values in rows:
        tree.insert("", "end", iid=iid, values=values)
    keep = [i for i in selected if tree.exists(i)]
    if keep:
        tree.selection_set(keep)
    tree.yview_moveto(top)
