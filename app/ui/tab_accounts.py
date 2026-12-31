# -*- coding: utf-8 -*-
"""تب ۱: مدیریت حساب‌ها — API ID/HASH، شماره، ورود با کد، رمز دومرحله‌ای و انتخاب حساب فعال."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ..config import ACCENT, AMBER, BG, GREEN, MUTED, PANEL, RED
from ..telegram_client import TELETHON_OK, describe_error
from ..utils import mask_secret
from .widgets import FONT, labeled_entry, make_tree, panel, rebuild_tree


class AccountsTab:
    def __init__(self, app, parent):
        self.app = app
        self.frame = ttk.Frame(parent, padding=14)
        self.editing_id: int | None = None
        self.vars = {k: tk.StringVar() for k in ("label", "api_id", "api_hash", "phone", "code", "password")}
        self.show_secrets = tk.BooleanVar(value=False)
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        top = panel(self.frame, "حساب‌های تلگرام",
                    "هر حساب API ID، API HASH و نشست جداگانهٔ خودش را دارد. برای ارسال، یک حساب «فعال» انتخاب می‌شود؛ "
                    "برنامه هرگز خودش بین حساب‌ها جابه‌جا نمی‌شود.")
        top.pack(fill="x")
        cols = [("active", "فعال", 50, "center"), ("label", "نام حساب", 140, "e"), ("phone", "شماره", 130, "center"),
                ("api_id", "API ID", 90, "center"), ("api_hash", "API HASH", 220, "center"),
                ("name", "نام در تلگرام", 150, "e"), ("status", "وضعیت", 150, "e")]
        box, self.tree = make_tree(top, cols, height=5)
        box.pack(fill="x", padx=12, pady=(0, 10))
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        form = panel(self.frame, "ویرایش / افزودن حساب",
                     "API ID و API HASH را از my.telegram.org بگیر. کد ورود و رمز دومرحله‌ای را فقط در همین پنجره وارد کن.")
        form.pack(fill="x", pady=(10, 0))
        grid = tk.Frame(form, bg=PANEL)
        grid.pack(fill="x", padx=14, pady=(0, 6))
        self.hash_entry = None
        fields = [("نام دلخواه حساب", "label", False), ("شماره با کد کشور (+...)", "phone", False),
                  ("API ID", "api_id", False), ("API HASH", "api_hash", True),
                  ("کد ورود تلگرام", "code", False), ("رمز دومرحله‌ای (اگر فعال است)", "password", True)]
        self.secret_entries: list[tk.Entry] = []
        for i, (label, key, secret) in enumerate(fields):
            block, ent = labeled_entry(grid, label, self.vars[key], show="*" if secret else None)
            block.grid(row=i // 2, column=i % 2, sticky="ew", padx=7, pady=5)
            if secret:
                self.secret_entries.append(ent)
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        ttk.Checkbutton(form, text="نمایش API HASH و رمز", variable=self.show_secrets,
                        command=self._toggle_secrets).pack(anchor="e", padx=16)

        row1 = tk.Frame(form, bg=PANEL)
        row1.pack(fill="x", padx=14, pady=(8, 4))
        ttk.Button(row1, text="ذخیره حساب", command=self.save).pack(side="right", padx=4)
        ttk.Button(row1, text="حساب جدید", command=self.new).pack(side="right", padx=4)
        ttk.Button(row1, text="کپی API HASH", command=self.copy_hash).pack(side="right", padx=4)
        ttk.Button(row1, text="حذف حساب", command=self.delete).pack(side="left", padx=4)
        row2 = tk.Frame(form, bg=PANEL)
        row2.pack(fill="x", padx=14, pady=(4, 14))
        ttk.Button(row2, text="اتصال / دریافت کد", style="Accent.TButton", command=self.connect).pack(side="right", padx=4)
        ttk.Button(row2, text="تأیید کد", command=self.verify_code).pack(side="right", padx=4)
        ttk.Button(row2, text="تأیید رمز دومرحله‌ای", command=self.verify_password).pack(side="right", padx=4)
        ttk.Button(row2, text="انتخاب به‌عنوان حساب فعال", command=self.activate).pack(side="right", padx=4)
        ttk.Button(row2, text="خروج از نشست", command=self.logout).pack(side="left", padx=4)

        warn = tk.Frame(self.frame, bg="#FFF7E8", padx=12, pady=10)
        warn.pack(fill="x", pady=(10, 0))
        tk.Label(warn, bg="#FFF7E8", fg=AMBER, font=(FONT, 9, "bold"), justify="right", anchor="e", wraplength=1050,
                 text="هشدار امنیتی: API HASH و فایل‌های نشست (personal_telegram_data/sessions) روی همین کامپیوتر و بدون رمزگذاری "
                      "ذخیره می‌شوند. هرکس به آن‌ها دسترسی داشته باشد می‌تواند وارد حساب شود؛ پوشه را برای کسی نفرست و آپلود نکن."
                 ).pack(fill="x")
        if not TELETHON_OK:
            tk.Label(self.frame, bg=BG, fg=RED, font=(FONT, 9, "bold"), anchor="e",
                     text="Telethon نصب نیست: py -m pip install -r requirements.txt").pack(fill="x", pady=(8, 0))
        self._toggle_secrets()

    def _toggle_secrets(self):
        for ent in self.secret_entries:
            ent.configure(show="" if self.show_secrets.get() else "*")

    # --------------------------------------------------------------- نمایش
    def refresh(self):
        rows = []
        active = self.app.active_account_id
        for acc in self.app.store.accounts():
            aid = int(acc["id"])
            hash_text = acc["api_hash"] if self.show_secrets.get() else mask_secret(acc["api_hash"])
            rows.append((str(aid), ("✔" if aid == active else "", acc["label"], acc["phone"], acc["api_id"],
                                    hash_text, acc["tg_name"] or "—", self.app.account_status(aid))))
        rebuild_tree(self.tree, rows)

    def _on_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        acc = self.app.store.account(int(sel[0]))
        if acc is None:
            return
        self.editing_id = int(acc["id"])
        for key in ("label", "phone", "api_id", "api_hash"):
            self.vars[key].set(str(acc[key]))
        self.vars["code"].set("")
        self.vars["password"].set("")

    def _current(self):
        if self.editing_id is None:
            messagebox.showwarning("حساب", "یک حساب را از جدول انتخاب کن یا ابتدا آن را ذخیره کن.")
            return None
        return self.app.store.account(self.editing_id)

    # -------------------------------------------------------------- عملیات
    def new(self):
        self.editing_id = None
        self.tree.selection_remove(*self.tree.selection())
        for var in self.vars.values():
            var.set("")

    def save(self):
        try:
            api_id = int(self.vars["api_id"].get().strip())
        except ValueError:
            messagebox.showerror("ورودی نامعتبر", "API ID باید عدد باشد.")
            return
        api_hash, phone = self.vars["api_hash"].get().strip(), self.vars["phone"].get().strip()
        if not api_hash or not phone.startswith("+"):
            messagebox.showerror("اطلاعات ناقص", "API HASH را وارد کن و شماره را با + و کد کشور بنویس.")
            return
        label = self.vars["label"].get().strip() or phone
        store = self.app.store
        if self.editing_id:
            store.update_account(self.editing_id, label, api_id, api_hash, phone)
        else:
            self.editing_id = store.add_account(label, api_id, api_hash, phone)
            if self.app.active_account_id is None:
                self.app.set_active_account(self.editing_id)
        self.app.refresh_all()
        self.app.set_status("حساب ذخیره شد. برای ورود «اتصال / دریافت کد» را بزن.", GREEN)

    def delete(self):
        acc = self._current()
        if acc is None:
            return
        if self.app.scheduler.busy:
            messagebox.showwarning("در حال ارسال", "تا پایان کمپین در حال اجرا نمی‌شود حساب حذف کرد.")
            return
        if not messagebox.askyesno("حذف حساب", f"حساب «{acc['label']}» و نشست محلی و فهرست مخاطبانش حذف شود؟\n"
                                              "(خود حساب تلگرام تو دست‌نخورده می‌ماند.)"):
            return
        aid = int(acc["id"])
        self.app.bridge.submit(self.app.bridge.forget_account(aid), lambda r, e: None)
        self.app.store.delete_account(aid)
        if self.app.active_account_id == aid:
            self.app.set_active_account(None)
        self.new()
        self.app.refresh_all()

    def copy_hash(self):
        acc = self._current()
        if acc is not None:
            self.app.root.clipboard_clear()
            self.app.root.clipboard_append(acc["api_hash"])
            self.app.set_status("API HASH در کلیپ‌بورد کپی شد.", GREEN)

    def activate(self):
        acc = self._current()
        if acc is not None:
            self.app.set_active_account(int(acc["id"]))
            self.app.set_status(f"حساب فعال: {acc['label']}", GREEN)

    def connect(self):
        acc = self._current()
        if acc is None:
            return
        aid = int(acc["id"])
        self.app.set_status("در حال اتصال به تلگرام…", ACCENT)
        self.app.bridge.submit(self.app.bridge.connect_account(dict(acc), send_code=True),
                               lambda res, err: self._after_login(aid, res, err))

    def verify_code(self):
        acc = self._current()
        if acc is None:
            return
        if not self.vars["code"].get().strip():
            messagebox.showwarning("کد ورود", "کدی که تلگرام فرستاده را وارد کن.")
            return
        aid = int(acc["id"])
        self.app.set_status("در حال بررسی کد…", ACCENT)
        self.app.bridge.submit(self.app.bridge.verify_code(aid, self.vars["code"].get()),
                               lambda res, err: self._after_login(aid, res, err))

    def verify_password(self):
        acc = self._current()
        if acc is None:
            return
        if not self.vars["password"].get():
            messagebox.showwarning("رمز دومرحله‌ای", "رمز دومرحله‌ای را وارد کن.")
            return
        aid = int(acc["id"])
        self.app.set_status("در حال بررسی رمز…", ACCENT)
        self.app.bridge.submit(self.app.bridge.verify_password(aid, self.vars["password"].get()),
                               lambda res, err: self._after_login(aid, res, err))

    def _after_login(self, aid: int, res, err):
        if err is not None:
            self.app.set_status("ورود ناموفق بود", RED)
            messagebox.showerror("خطا", describe_error(err))
        elif res["state"] == "code_sent":
            self.app.set_status("کد ورود ارسال شد؛ آن را وارد و «تأیید کد» را بزن.", ACCENT)
            messagebox.showinfo("کد ورود", "کد ورود تلگرام ارسال شد. آن را فقط داخل همین برنامه وارد کن.")
        elif res["state"] == "password_required":
            self.app.set_status("رمز دومرحله‌ای لازم است.", ACCENT)
            messagebox.showinfo("تأیید دومرحله‌ای", "این حساب رمز دومرحله‌ای دارد؛ آن را وارد و تأیید کن.")
        elif res["state"] == "connected":
            self.app.on_account_connected(aid, res)
        self.app.refresh_all()

    def logout(self):
        acc = self._current()
        if acc is None:
            return
        if self.app.scheduler.busy:
            messagebox.showwarning("در حال ارسال", "تا پایان کمپین در حال اجرا از نشست خارج نشو.")
            return
        if not messagebox.askyesno("خروج از نشست", "نشست این حساب از تلگرام خارج و فایل محلی حذف شود؟\n"
                                                   "دفعه بعد باید دوباره کد بگیری."):
            return
        aid = int(acc["id"])
        self.app.bridge.submit(self.app.bridge.logout(aid), lambda r, e: (
            self.app.set_status("از حساب خارج شدی." if e is None else f"خطا: {describe_error(e)}", MUTED),
            self.app.refresh_all()))
