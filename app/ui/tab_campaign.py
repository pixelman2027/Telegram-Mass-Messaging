# -*- coding: utf-8 -*-
"""تب ۳: ساخت پیام مناسبتی (متن یا فوروارد) و ثبت ارسال فوری / زمان‌بندی‌شده / پیش‌نویس."""
from __future__ import annotations

import tkinter as tk
import uuid
from datetime import datetime, timedelta
from tkinter import messagebox, ttk

from ..config import ACCENT, BG, GREEN, MUTED, PANEL
from ..utils import local_now
from .widgets import FONT, labeled_entry, panel


class CampaignTab:
    def __init__(self, app, parent):
        self.app = app
        self.frame = ttk.Frame(parent, padding=14)
        self.title_var = tk.StringVar(value="تبریک مناسبت")
        self.key_var = tk.StringVar()
        self.kind_var = tk.StringVar(value="text")
        self.source_chat_var = tk.StringVar(value="me")
        self.source_id_var = tk.StringVar()
        self.date_var = tk.StringVar(value=local_now().strftime("%Y-%m-%d"))
        self.time_var = tk.StringVar(value=(local_now() + timedelta(minutes=2)).strftime("%H:%M"))
        self.count_var = tk.StringVar(value="گیرندهٔ انتخاب‌شده و مجاز: ۰")
        self.account_var = tk.StringVar(value="")
        self.pacing_var = tk.StringVar(value="")
        self.progress_var = tk.StringVar(value="")
        self._build()

    def _build(self):
        p = panel(self.frame, "ساخت پیام مناسبتی",
                  "برای عید، تولد و پیام‌های شخصی. گیرندگان از تب «مخاطبان» (انتخاب‌شده + مجاز) می‌آیند و سرعت ارسال از تب «تنظیمات».")
        p.pack(fill="both", expand=True)
        form = tk.Frame(p, bg=PANEL)
        form.pack(fill="both", expand=True, padx=14, pady=(0, 12))

        info = tk.Frame(form, bg="#E9EEF9", padx=10, pady=8)
        info.pack(fill="x", pady=(0, 6))
        tk.Label(info, textvariable=self.account_var, bg="#E9EEF9", fg=ACCENT, font=(FONT, 9, "bold"), anchor="e").pack(fill="x")
        tk.Label(info, textvariable=self.pacing_var, bg="#E9EEF9", fg=MUTED, font=(FONT, 9), anchor="e").pack(fill="x")

        row0 = tk.Frame(form, bg=PANEL)
        row0.pack(fill="x", pady=5)
        b1, _ = labeled_entry(row0, "عنوان کمپین", self.title_var)
        b2, _ = labeled_entry(row0, "شناسه کمپین (اختیاری؛ خودکار ساخته می‌شود)", self.key_var)
        b1.pack(side="right", fill="x", expand=True, padx=(0, 6))
        b2.pack(side="right", fill="x", expand=True, padx=(6, 0))

        mode = tk.Frame(form, bg=PANEL)
        mode.pack(fill="x", pady=(8, 4))
        tk.Label(mode, text="نوع پیام:", bg=PANEL, font=(FONT, 9, "bold")).pack(side="right", padx=(0, 10))
        ttk.Radiobutton(mode, text="متن دلخواه", variable=self.kind_var, value="text", command=self._toggle_kind).pack(side="right", padx=8)
        ttk.Radiobutton(mode, text="فوروارد پیام موجود", variable=self.kind_var, value="forward", command=self._toggle_kind).pack(side="right", padx=8)

        self.text_frame = tk.Frame(form, bg=PANEL)
        tk.Label(self.text_frame, text="متن پیام", bg=PANEL, font=(FONT, 9, "bold"), anchor="e").pack(fill="x")
        self.text = tk.Text(self.text_frame, height=8, wrap="word", font=(FONT, 10), undo=True, relief="solid", bd=1, padx=8, pady=8)
        self.text.pack(fill="both", expand=True, pady=(4, 0))

        self.forward_frame = tk.Frame(form, bg="#F8FAFC", padx=10, pady=10)
        frow = tk.Frame(self.forward_frame, bg="#F8FAFC")
        frow.pack(fill="x")
        f1, _ = labeled_entry(frow, "گفتگوی مبدا (me یا @username)", self.source_chat_var)
        f2, _ = labeled_entry(frow, "شناسهٔ عددی پیام", self.source_id_var)
        for b in (f1, f2):
            b.configure(bg="#F8FAFC")
        f1.pack(side="right", fill="x", expand=True, padx=(0, 6))
        f2.pack(side="right", fill="x", expand=True, padx=(6, 0))
        tk.Label(self.forward_frame, bg="#F8FAFC", fg=MUTED, anchor="e", justify="right", wraplength=1000, font=(FONT, 9),
                 text="پیام باید در گفتگویی باشد که حساب فعال به آن دسترسی دارد. برای Saved Messages مقدار مبدا را me بگذار."
                 ).pack(fill="x", pady=(8, 0))

        sched = tk.Frame(form, bg=PANEL)
        sched.pack(fill="x", pady=(10, 4))
        tk.Label(sched, text="زمان ارسال:", bg=PANEL, font=(FONT, 9, "bold")).pack(side="right", padx=(0, 8))
        tk.Label(sched, text="تاریخ (YYYY-MM-DD)", bg=PANEL, fg=MUTED).pack(side="right", padx=4)
        tk.Entry(sched, textvariable=self.date_var, width=13, justify="center", relief="solid", bd=1).pack(side="right", padx=4, ipady=4)
        tk.Label(sched, text="ساعت (HH:MM)", bg=PANEL, fg=MUTED).pack(side="right", padx=4)
        tk.Entry(sched, textvariable=self.time_var, width=8, justify="center", relief="solid", bd=1).pack(side="right", padx=4, ipady=4)
        tk.Label(sched, textvariable=self.count_var, bg=PANEL, fg=GREEN, font=(FONT, 9, "bold")).pack(side="left", padx=8)

        btns = tk.Frame(form, bg=PANEL)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="ارسال اکنون", style="Accent.TButton", command=self.send_now).pack(side="right", padx=4)
        ttk.Button(btns, text="ثبت زمان‌بندی", command=self.schedule).pack(side="right", padx=4)
        ttk.Button(btns, text="ذخیره در صف (شروع دستی)", command=self.save_draft).pack(side="right", padx=4)
        ttk.Button(btns, text="پیش‌نمایش", command=self.preview).pack(side="left", padx=4)
        tk.Label(form, textvariable=self.progress_var, bg=PANEL, fg=ACCENT, anchor="e", font=(FONT, 9, "bold")).pack(fill="x", pady=(8, 0))
        tk.Label(self.frame, bg=BG, fg=MUTED, justify="right", anchor="e", wraplength=1050, font=(FONT, 9),
                 text="کمپین زمان‌بندی‌شده فقط وقتی اجرا می‌شود که برنامه باز و حساب همان کمپین متصل باشد. با FloodWait/PeerFlood ارسال "
                      "متوقف می‌شود و به حساب دیگری سوئیچ نمی‌کند."
                 ).pack(fill="x", pady=(8, 0))
        self._toggle_kind()

    def _toggle_kind(self):
        if self.kind_var.get() == "text":
            self.forward_frame.pack_forget()
            self.text_frame.pack(fill="both", expand=True, pady=5)
        else:
            self.text_frame.pack_forget()
            self.forward_frame.pack(fill="x", pady=5)

    def refresh_info(self, picked: int | None = None):
        aid = self.app.active_account_id
        acc = self.app.store.account(aid) if aid is not None else None
        self.account_var.set(f"حساب فعال: {acc['label']} ({acc['phone']}) — {self.app.account_status(aid)}" if acc
                             else "حساب فعالی انتخاب نشده است.")
        s = self.app.get_settings()
        pacing = (f"هر {s['batch_size']} پیام ← {s['batch_pause']:g} ثانیه مکث، " if s["batch_enabled"] else "بدون مکث دسته‌ای، ")
        self.pacing_var.set(f"سرعت: {pacing}فاصلهٔ بین پیام‌ها {s['delay_min']:g}–{s['delay_max']:g} ثانیه | "
                            f"سقف روزانه: {s['daily_limit'] or 'بدون سقف'}")
        if picked is not None:
            self.count_var.set(f"گیرندهٔ انتخاب‌شده و مجاز: {picked}")

    # ------------------------------------------------------------ ساخت کمپین
    def _payload(self):
        if self.kind_var.get() == "text":
            text = self.text.get("1.0", "end").strip()
            if not text:
                raise ValueError("متن پیام خالی است.")
            return "text", {"text": text}
        chat, mid = self.source_chat_var.get().strip(), self.source_id_var.get().strip()
        if not chat or not mid.isdigit():
            raise ValueError("گفتگوی مبدا و شناسهٔ عددی پیام را وارد کن.")
        return "forward", {"source_chat": chat, "source_message_id": int(mid)}

    def _request(self, require_connected: bool):
        aid = self.app.active_account_id
        if aid is None:
            raise ValueError("ابتدا در تب «حساب‌ها» یک حساب بساز و فعال کن.")
        if require_connected and not self.app.bridge.is_connected(aid):
            raise ValueError("حساب فعال متصل نیست.")
        kind, payload = self._payload()
        recipients = self.app.contacts_tab.selected_approved()
        if not recipients:
            raise ValueError("هیچ گیرندهٔ انتخاب‌شده و مجازی نیست. در تب «مخاطبان» افراد را انتخاب و مجاز کن.")
        return aid, kind, payload, recipients

    def _create(self, aid, kind, payload, recipients, when: datetime, status: str):
        title = self.title_var.get().strip() or "پیام مناسبتی"
        key = self.key_var.get().strip() or f"campaign-{local_now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
        self.app.store.create_campaign(key, aid, title, kind, payload, recipients, when, status)
        self.key_var.set("")
        return key, title

    def send_now(self):
        if self.app.scheduler.busy:
            messagebox.showwarning("در حال ارسال", "یک کمپین در حال اجراست. ابتدا آن را متوقف کن یا صبر کن.")
            return
        try:
            aid, kind, payload, recipients = self._request(require_connected=True)
        except ValueError as exc:
            messagebox.showerror("ساخت کمپین ناموفق", str(exc))
            return
        # تأیید *قبل از* ثبت: در نسخهٔ قبلی کمپین پیش از تأیید ثبت می‌شد و زمان‌بند ممکن بود پیش از جواب شما شروعش کند.
        s = self.app.get_settings()
        pace = f"هر {s['batch_size']} نفر ← {s['batch_pause']:g} ثانیه مکث" if s["batch_enabled"] else "بدون مکث دسته‌ای"
        if not messagebox.askyesno("تأیید نهایی", f"پیام برای {len(recipients)} فردِ انتخاب‌شده و مجاز ارسال شود؟\n"
                                                  f"سرعت: {pace}\n\nارسال فقط پس از این تأیید آغاز می‌شود."):
            return
        try:
            self._create(aid, kind, payload, recipients, local_now(), "scheduled")
        except ValueError as exc:
            messagebox.showerror("ساخت کمپین ناموفق", str(exc))
            return
        self.app.scheduler.tick()
        self.app.show_queue_tab()

    def schedule(self):
        try:
            when = datetime.combine(datetime.strptime(self.date_var.get().strip(), "%Y-%m-%d").date(),
                                    datetime.strptime(self.time_var.get().strip(), "%H:%M").time())
            if when <= local_now():
                raise ValueError("زمان برنامه‌ریزی باید در آینده باشد.")
            aid, kind, payload, recipients = self._request(require_connected=False)
            _, title = self._create(aid, kind, payload, recipients, when, "scheduled")
        except ValueError as exc:
            messagebox.showerror("ثبت زمان‌بندی ناموفق", f"{exc}\n(قالب تاریخ YYYY-MM-DD و ساعت HH:MM است)"
                                 if "time data" in str(exc) else str(exc))
            return
        messagebox.showinfo("ثبت شد", f"کمپین «{title}» برای {when:%Y-%m-%d %H:%M} ثبت شد.\n"
                                      "برنامه باید در آن زمان باز و حساب متصل باشد.")
        self.app.refresh_all()

    def save_draft(self):
        try:
            aid, kind, payload, recipients = self._request(require_connected=False)
            _, title = self._create(aid, kind, payload, recipients, local_now(), "draft")
        except ValueError as exc:
            messagebox.showerror("ذخیره ناموفق", str(exc))
            return
        messagebox.showinfo("ذخیره شد", f"کمپین «{title}» با وضعیت «پیش‌نویس» در صف ذخیره شد؛ از تب «صف و گزارش» شروعش کن.")
        self.app.refresh_all()

    def preview(self):
        try:
            kind, payload = self._payload()
        except ValueError as exc:
            messagebox.showwarning("اطلاعات پیام", str(exc))
            return
        body = payload["text"][:1800] if kind == "text" else f"فوروارد پیام {payload['source_message_id']} از {payload['source_chat']}"
        messagebox.showinfo("پیش‌نمایش", f"عنوان: {self.title_var.get().strip()}\nنوع: {'متن' if kind == 'text' else 'فوروارد'}\n"
                                         f"گیرندگان: {len(self.app.contacts_tab.selected_approved())}\n\n{body}")
