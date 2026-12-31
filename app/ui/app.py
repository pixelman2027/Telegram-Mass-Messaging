# -*- coding: utf-8 -*-
"""پنجرهٔ اصلی: اتصال تب‌ها، زمان‌بند و پل تلگرام."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ..config import ACCENT, APP_TITLE, BG, GREEN, INK, MUTED, RED
from ..db import Store
from ..scheduler import Scheduler
from ..telegram_client import TelegramBridge, session_exists
from .dispatcher import UiDispatcher
from .tab_accounts import AccountsTab
from .tab_campaign import CampaignTab
from .tab_contacts import ContactsTab
from .tab_queue import QueueTab
from .tab_settings import SettingsTab
from .widgets import FONT, apply_style


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("1240x860")
        root.minsize(1080, 740)
        root.configure(bg=BG)
        apply_style(root)

        self.dispatcher = UiDispatcher(root)
        self.store = Store()
        self.bridge = TelegramBridge(self.dispatcher.post)
        self.scheduler = Scheduler(self.store, self.bridge, self.get_settings, self.emit)

        self._build()
        self.refresh_all()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(600, self._autoconnect)
        root.after(3000, self._tick)

    # ------------------------------------------------------------------ UI
    def _build(self):
        head = tk.Frame(self.root, bg=BG)
        head.pack(fill="x", padx=22, pady=(16, 8))
        tk.Label(head, text=APP_TITLE, bg=BG, fg=INK, font=(FONT, 20, "bold"), anchor="e").pack(anchor="e")
        tk.Label(head, text="چند حساب • انتخاب مخاطبان • متن یا فوروارد • صف و زمان‌بندی • سرعت و مکث ارسال",
                 bg=BG, fg=MUTED, font=(FONT, 10), anchor="e").pack(anchor="e", pady=(3, 0))

        bar = tk.Frame(self.root, bg="#E9EEF9", padx=14, pady=8)
        bar.pack(fill="x", padx=22, pady=(0, 10))
        self.status_var = tk.StringVar(value="آماده")
        self.status_label = tk.Label(bar, textvariable=self.status_var, bg="#E9EEF9", fg=ACCENT, font=(FONT, 9, "bold"), anchor="e")
        self.status_label.pack(fill="x")

        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        self.accounts_tab = AccountsTab(self, self.tabs)
        self.contacts_tab = ContactsTab(self, self.tabs)
        self.campaign_tab = CampaignTab(self, self.tabs)
        self.queue_tab = QueueTab(self, self.tabs)
        self.settings_tab = SettingsTab(self, self.tabs)
        for tab, title in ((self.accounts_tab, "۱. حساب‌ها"), (self.contacts_tab, "۲. مخاطبان"),
                           (self.campaign_tab, "۳. پیام مناسبتی"), (self.queue_tab, "۴. صف و گزارش"),
                           (self.settings_tab, "۵. تنظیمات و سرعت")):
            self.tabs.add(tab.frame, text=title)

    def show_queue_tab(self):
        self.tabs.select(self.queue_tab.frame)
        self.queue_tab.refresh()

    # --------------------------------------------------------------- وضعیت
    def set_status(self, text: str, color: str = ACCENT):
        self.status_var.set(text)
        self.status_label.configure(fg=color)

    def get_settings(self) -> dict:
        return self.store.get_settings()

    @property
    def active_account_id(self) -> int | None:
        raw = self.store.get_raw("active_account")
        if raw and raw.isdigit() and self.store.account(int(raw)) is not None:
            return int(raw)
        return None

    def set_active_account(self, account_id: int | None):
        self.store.set_raw("active_account", "" if account_id is None else str(account_id))
        self.contacts_tab.reset()
        self.refresh_all()

    def account_status(self, account_id: int | None) -> str:
        if account_id is None:
            return "—"
        if self.bridge.is_connected(account_id):
            return "متصل"
        if self.bridge.awaiting_code(account_id):
            return "منتظر کد ورود"
        return "نشست ذخیره‌شده (وصل نیست)" if session_exists(account_id) else "وارد نشده"

    def refresh_all(self):
        self.accounts_tab.refresh()
        self.contacts_tab.refresh()
        self.campaign_tab.refresh_info()
        self.queue_tab.refresh()

    def on_selection_changed(self, picked: int):
        self.campaign_tab.refresh_info(picked)

    # --------------------------------------------------------- اتصال حساب‌ها
    def on_account_connected(self, account_id: int, info: dict):
        self.store.set_account_identity(account_id, info["id"], info["name"])
        if self.active_account_id is None:
            self.set_active_account(account_id)
        self.set_status(f"متصل: {info['name']} | شناسه {info['id']}", GREEN)

    def _autoconnect(self):
        """حساب‌هایی که نشست ذخیره‌شده دارند بی‌صدا وصل می‌شوند (کدی درخواست نمی‌شود)."""
        for acc in self.store.accounts():
            aid = int(acc["id"])
            if session_exists(aid):
                self.bridge.submit(self.bridge.connect_account(dict(acc), send_code=False),
                                   lambda res, err, a=aid: self._autoconnect_done(a, res, err))

    def _autoconnect_done(self, account_id: int, res, err):
        if err is None and res and res.get("state") == "connected":
            self.on_account_connected(account_id, res)
        self.refresh_all()

    # ------------------------------------------------------------- رویدادها
    def emit(self, kind: str, data: dict):
        """از هر رشته‌ای قابل‌فراخوانی است؛ همیشه در رشتهٔ اصلی اجرا می‌شود."""
        self.dispatcher.post(lambda: self.on_event(kind, data))

    def on_event(self, kind: str, data: dict):
        self.queue_tab.handle_event(kind, data)
        if kind == "progress":
            self.campaign_tab.progress_var.set(self.queue_tab.progress_var.get())
        elif kind == "finished":
            self.campaign_tab.progress_var.set(data.get("note", ""))
            if data.get("state") == "paused":
                self.set_status("ارسال متوقف شد؛ جزئیات در تب «صف و گزارش».", RED)
                if data.get("reason") not in ("stopped",):
                    messagebox.showwarning("ارسال متوقف شد", data.get("note", "") + "\n\nبرای محافظت از حساب، ارسال خودکار ادامه پیدا نکرد.")
            else:
                self.set_status("کمپین به پایان رسید.", GREEN)
            self.refresh_all()

    def _tick(self):
        try:
            self.scheduler.tick()
        except Exception as exc:  # noqa: BLE001 - خطای زمان‌بند نباید برنامه را از کار بیندازد
            self.set_status(f"خطای زمان‌بند: {exc}", RED)
        self.root.after(3000, self._tick)

    # --------------------------------------------------------------- خروج
    def close(self):
        if self.scheduler.busy:
            if not messagebox.askyesno("خروج", "یک کمپین در حال اجراست. با خروج متوقف می‌شود (بعداً از صف قابل‌ادامه است). مطمئنی؟"):
                return
            self.scheduler.stop_current()
        try:
            self.bridge.submit(self.bridge.shutdown()).result(timeout=4)
        except Exception:  # noqa: BLE001
            pass
        self.bridge.loop.call_soon_threadsafe(self.bridge.loop.stop)
        self.root.destroy()


def run():
    root = tk.Tk()
    App(root)
    root.mainloop()
