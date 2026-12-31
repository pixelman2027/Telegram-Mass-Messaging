# -*- coding: utf-8 -*-
"""تب ۲: مخاطبان حساب فعال — انتخاب برای کمپین و علامت «مجاز به دریافت»."""
from __future__ import annotations

import csv
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..config import GREEN, MUTED, PANEL, RED
from ..telegram_client import describe_error
from .widgets import FONT, make_tree, panel, rebuild_tree

FILTERS = ["همه", "فقط مجاز", "فقط غیرمجاز", "فقط انتخاب‌شده"]


class ContactsTab:
    def __init__(self, app, parent):
        self.app = app
        self.frame = ttk.Frame(parent, padding=14)
        self.selected: set[int] = set()
        self.cache: dict[int, dict] = {}
        self.search_var = tk.StringVar()
        self.filter_var = tk.StringVar(value=FILTERS[0])
        self.summary_var = tk.StringVar(value="")
        self._build()
        self.search_var.trace_add("write", lambda *_: self.refresh())

    def _build(self):
        p = panel(self.frame, "فهرست مخاطبان و گفتگوهای خصوصی",
                  "فقط افراد «انتخاب‌شده» و «مجاز» وارد کمپین می‌شوند. ستون «مجاز» را فقط برای کسانی فعال کن که دریافت "
                  "پیام مناسبتی از تو را پذیرفته‌اند. روی خانهٔ ستون «انتخاب» یا «مجاز» کلیک کن؛ برای گروهی، چند ردیف را "
                  "(Ctrl/Shift) انتخاب و از دکمه‌های پایین استفاده کن.")
        p.pack(fill="both", expand=True)
        bar = tk.Frame(p, bg=PANEL)
        bar.pack(fill="x", padx=12, pady=(0, 6))
        tk.Entry(bar, textvariable=self.search_var, justify="right", width=26, font=(FONT, 9), relief="solid",
                 bd=1).pack(side="right", ipady=5, padx=4)
        ttk.Combobox(bar, textvariable=self.filter_var, values=FILTERS, state="readonly", width=14,
                     justify="right").pack(side="right", padx=4)
        self.filter_var.trace_add("write", lambda *_: self.refresh())
        ttk.Button(bar, text="به‌روزرسانی از تلگرام", command=self.fetch).pack(side="right", padx=4)
        ttk.Button(bar, text="خروجی CSV", command=self.export_csv).pack(side="left", padx=4)

        cols = [("selected", "انتخاب", 65, "center"), ("approved", "مجاز", 65, "center"), ("name", "نام", 230, "e"),
                ("username", "نام کاربری", 170, "e"), ("user_id", "شناسه عددی", 130, "center"),
                ("source", "منبع", 150, "e")]
        box, self.tree = make_tree(p, cols, selectmode="extended", height=14)
        box.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        self.tree.bind("<Button-1>", self._on_click)

        bulk = tk.Frame(p, bg=PANEL)
        bulk.pack(fill="x", padx=12, pady=(0, 6))
        ttk.Button(bulk, text="مجاز کردن ردیف‌های انتخابی", command=lambda: self._bulk_approve(True)).pack(side="right", padx=4)
        ttk.Button(bulk, text="لغو مجوز ردیف‌های انتخابی", command=lambda: self._bulk_approve(False)).pack(side="right", padx=4)
        ttk.Button(bulk, text="انتخاب ردیف‌های انتخابی برای کمپین", command=self._bulk_select).pack(side="right", padx=4)
        ttk.Button(bulk, text="انتخاب همهٔ مجازها", command=self.select_approved).pack(side="left", padx=4)
        ttk.Button(bulk, text="لغو همهٔ انتخاب‌ها", command=self.clear_selection).pack(side="left", padx=4)
        tk.Label(p, textvariable=self.summary_var, bg=PANEL, fg=MUTED, anchor="e", font=(FONT, 9)).pack(
            fill="x", padx=14, pady=(0, 10))

    # ---------------------------------------------------------------- داده
    def reset(self):
        """با عوض‌شدن حساب فعال، انتخاب‌ها پاک می‌شوند (access_hash مخصوص هر حساب است)."""
        self.selected.clear()
        self.refresh()

    def selected_approved(self) -> list[int]:
        aid = self.app.active_account_id
        if aid is None:
            return []
        approved = {int(r["user_id"]) for r in self.app.store.recipients(aid) if r["approved"]}
        return sorted(self.selected & approved)

    def refresh(self):
        aid = self.app.active_account_id
        rows = self.app.store.recipients(aid) if aid is not None else []
        self.cache = {int(r["user_id"]): dict(r) for r in rows}
        query, mode = self.search_var.get().strip().lower(), self.filter_var.get()
        shown = []
        for r in rows:
            uid = int(r["user_id"])
            if query and query not in f"{r['name']} {r['username']} {uid}".lower():
                continue
            if mode == "فقط مجاز" and not r["approved"]:
                continue
            if mode == "فقط غیرمجاز" and r["approved"]:
                continue
            if mode == "فقط انتخاب‌شده" and uid not in self.selected:
                continue
            shown.append((str(uid), ("☑" if uid in self.selected else "☐", "☑" if r["approved"] else "☐", r["name"],
                                     ("@" + r["username"]) if r["username"] else "—", uid, r["source"])))
        rebuild_tree(self.tree, shown)
        approved = sum(int(r["approved"]) for r in rows)
        picked = len(self.selected_approved())
        self.summary_var.set(f"کل: {len(rows)}  |  مجاز: {approved}  |  انتخاب‌شده و مجاز (کمپین): {picked}")
        self.app.on_selection_changed(picked)

    # ------------------------------------------------------------- رویدادها
    def _on_click(self, event):
        row_id, col = self.tree.identify_row(event.y), self.tree.identify_column(event.x)
        if not row_id or col not in ("#1", "#2") or self.app.active_account_id is None:
            return None
        uid = int(row_id)
        if col == "#1":
            self.selected.symmetric_difference_update({uid})
        else:
            self.app.store.set_approved(self.app.active_account_id, [uid], not self.cache[uid]["approved"])
        self.refresh()
        return "break"

    def _chosen_ids(self) -> list[int]:
        return [int(i) for i in self.tree.selection()]

    def _bulk_approve(self, value: bool):
        ids, aid = self._chosen_ids(), self.app.active_account_id
        if not ids or aid is None:
            return
        if value and not messagebox.askyesno("تأیید مجوز", f"برای {len(ids)} نفر ثبت می‌کنی که دریافت پیام مناسبتی از تو "
                                                          "را پذیرفته‌اند؟"):
            return
        self.app.store.set_approved(aid, ids, value)
        self.refresh()

    def _bulk_select(self):
        self.selected.update(self._chosen_ids())
        self.refresh()

    def select_approved(self):
        self.selected = {u for u, r in self.cache.items() if r["approved"]}
        self.refresh()

    def clear_selection(self):
        self.selected.clear()
        self.refresh()

    def fetch(self):
        aid = self.app.active_account_id
        if aid is None or not self.app.bridge.is_connected(aid):
            messagebox.showwarning("حساب متصل نیست", "ابتدا در تب «حساب‌ها» حساب فعال را وصل کن.")
            return
        cfg = self.app.get_settings()
        if not (cfg["include_contacts"] or cfg["include_dialogs"]):
            messagebox.showwarning("منبع مخاطب", "در تب تنظیمات حداقل یکی از منابع (مخاطبان / گفتگوها) را فعال کن.")
            return
        self.app.set_status("در حال دریافت مخاطبان…", "#3157D5")
        coro = self.app.bridge.fetch_people(aid, cfg["include_contacts"], cfg["include_dialogs"], cfg["dialogs_limit"])
        self.app.bridge.submit(coro, lambda res, err: self._fetched(aid, res, err))

    def _fetched(self, aid, res, err):
        if err is not None:
            self.app.set_status("دریافت مخاطبان ناموفق بود", RED)
            messagebox.showerror("خطا", describe_error(err))
            return
        count = self.app.store.upsert_recipients(aid, res)
        self.app.set_status(f"فهرست به‌روز شد؛ {count} مورد خوانده شد.", GREEN)
        if aid == self.app.active_account_id:
            self.refresh()

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile="telegram_contacts.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["user_id", "name", "username", "source", "approved"])
            for r in self.cache.values():
                w.writerow([r["user_id"], r["name"], r["username"], r["source"], r["approved"]])
        messagebox.showinfo("خروجی", f"فایل ذخیره شد:\n{path}")
