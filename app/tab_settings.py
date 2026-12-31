# -*- coding: utf-8 -*-
"""تب ۵: تنظیمات سرعت و مکث، محدودیت‌های ایمنی و منبع مخاطبان."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ..config import ACCENT, GREEN, MIN_MESSAGE_DELAY, PANEL, SETTINGS_SPEC, normalize_settings
from .widgets import FONT, labeled_entry, panel

PRESETS = [
    ("آهسته: هر ۳ نفر ← ۱۰ ثانیه", {"batch_size": 3, "batch_pause": 10, "delay_min": 2.5, "delay_max": 4}),
    ("متعادل: هر ۵ نفر ← ۳ ثانیه", {"batch_size": 5, "batch_pause": 3, "delay_min": 1.5, "delay_max": 2.5}),
    ("سریع‌تر: هر ۱۰ نفر ← ۵ ثانیه", {"batch_size": 10, "batch_pause": 5, "delay_min": 1.2, "delay_max": 2}),
]


class SettingsTab:
    def __init__(self, app, parent):
        self.app = app
        self.frame = ttk.Frame(parent, padding=14)
        self.vars: dict[str, tk.Variable] = {}
        for key, (typ, default, _lo, _hi) in SETTINGS_SPEC.items():
            self.vars[key] = tk.BooleanVar(value=default) if typ is bool else tk.StringVar(value=str(default))
            self.vars[key].trace_add("write", lambda *_: self._update_summary())
        self.summary_var = tk.StringVar(value="")
        self._build()
        self.load()

    def _build(self):
        sp = panel(self.frame, "سرعت و مکث ارسال",
                   f"پیام‌ها پشت‌سرهم و آهسته ارسال می‌شوند. فاصلهٔ بین دو پیام حداقل {MIN_MESSAGE_DELAY:g} ثانیه است. "
                   "تغییرات حتی روی کمپین در حال اجرا هم اعمال می‌شود.")
        sp.pack(fill="x")
        ttk.Checkbutton(sp, text="فعال‌سازی ارسال دسته‌ای با مکث (مثلاً ۵ نفر، بعد ۳ ثانیه مکث)",
                        variable=self.vars["batch_enabled"]).pack(anchor="e", padx=16, pady=(0, 6))
        grid = tk.Frame(sp, bg=PANEL)
        grid.pack(fill="x", padx=14, pady=(0, 6))
        spec = [("تعداد نفرات در هر دسته", "batch_size"), ("مکث بعد از هر دسته (ثانیه)", "batch_pause"),
                ("کمترین فاصلهٔ بین دو پیام (ثانیه)", "delay_min"), ("بیشترین فاصلهٔ بین دو پیام (ثانیه)", "delay_max")]
        for i, (label, key) in enumerate(spec):
            block, _ = labeled_entry(grid, label, self.vars[key], width=14)
            block.grid(row=0, column=3 - i, sticky="ew", padx=7, pady=4)
            grid.grid_columnconfigure(i, weight=1)
        pre = tk.Frame(sp, bg=PANEL)
        pre.pack(fill="x", padx=14, pady=(2, 4))
        tk.Label(pre, text="الگوهای آماده:", bg=PANEL, font=(FONT, 9, "bold")).pack(side="right", padx=(0, 8))
        for text, values in PRESETS:
            ttk.Button(pre, text=text, command=lambda v=values: self._apply_preset(v)).pack(side="right", padx=4)
        tk.Label(sp, textvariable=self.summary_var, bg=PANEL, fg=ACCENT, font=(FONT, 10, "bold"), anchor="e",
                 justify="right", wraplength=1000).pack(fill="x", padx=14, pady=(4, 12))

        sf = panel(self.frame, "محدودیت‌های ایمنی", "برای محافظت از حساب؛ با FloodWait/PeerFlood همیشه ارسال متوقف می‌شود.")
        sf.pack(fill="x", pady=(10, 0))
        g2 = tk.Frame(sf, bg=PANEL)
        g2.pack(fill="x", padx=14, pady=(0, 12))
        spec2 = [("سقف ارسال روزانهٔ هر حساب (۰ = بدون سقف)", "daily_limit"),
                 ("توقف بعد از چند خطای پیاپی", "max_consecutive_errors"),
                 ("کمپین عقب‌افتاده بیشتر از چند دقیقه خودکار نرود (۰ = همیشه برود)", "stale_minutes")]
        for i, (label, key) in enumerate(spec2):
            block, _ = labeled_entry(g2, label, self.vars[key], width=14)
            block.grid(row=0, column=2 - i, sticky="ew", padx=7, pady=4)
            g2.grid_columnconfigure(i, weight=1)

        sc = panel(self.frame, "انتخاب مخاطبان", "منبعِ «به‌روزرسانی از تلگرام» در تب مخاطبان. گروه‌ها، کانال‌ها و ربات‌ها همیشه کنار گذاشته می‌شوند.")
        sc.pack(fill="x", pady=(10, 0))
        g3 = tk.Frame(sc, bg=PANEL)
        g3.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Checkbutton(g3, text="دفترچه تلفن (مخاطبان)", variable=self.vars["include_contacts"]).pack(side="right", padx=10)
        ttk.Checkbutton(g3, text="گفتگوهای خصوصی قبلی", variable=self.vars["include_dialogs"]).pack(side="right", padx=10)
        block, _ = labeled_entry(g3, "حداکثر تعداد گفتگوهای خوانده‌شده", self.vars["dialogs_limit"], width=10)
        block.pack(side="left")

        bar = tk.Frame(self.frame, bg="#F4F6FA")
        bar.pack(fill="x", pady=(12, 0))
        ttk.Button(bar, text="ذخیره تنظیمات", style="Accent.TButton", command=self.save).pack(side="right", padx=4)
        ttk.Button(bar, text="بازگشت به پیش‌فرض", command=self.reset).pack(side="right", padx=4)

    def _raw(self) -> dict:
        return {k: v.get() for k, v in self.vars.items()}

    def _update_summary(self):
        s = normalize_settings(self._raw())
        batch = (f"هر {s['batch_size']} نفر ← {s['batch_pause']:g} ثانیه مکث" if s["batch_enabled"] else "بدون مکث دسته‌ای")
        self.summary_var.set(f"خلاصه: {batch}؛ فاصلهٔ بین پیام‌ها {s['delay_min']:g}–{s['delay_max']:g} ثانیه؛ "
                             f"سقف روزانه {s['daily_limit'] or 'بدون سقف'}.")

    def _apply_preset(self, values: dict):
        self.vars["batch_enabled"].set(True)
        for key, value in values.items():
            self.vars[key].set(str(value))

    def load(self):
        for key, value in self.app.store.get_settings().items():
            self.vars[key].set(value if isinstance(value, bool) else str(value))
        self._update_summary()

    def save(self):
        self.app.store.save_settings(self._raw())
        self.load()  # مقدارهای اصلاح‌شده (مثلاً کف ۱ ثانیه) دوباره در فرم نمایش داده می‌شوند
        self.app.set_status("تنظیمات ذخیره شد.", GREEN)
        self.app.campaign_tab.refresh_info()

    def reset(self):
        if messagebox.askyesno("بازگشت به پیش‌فرض", "همهٔ تنظیمات به مقدار پیش‌فرض برگردد؟"):
            self.app.store.save_settings({})
            self.load()
            self.app.campaign_tab.refresh_info()
