# -*- coding: utf-8 -*-
"""تب ۴: صف و گزارش — کمپین‌ها، افراد در صف، ارسال‌شده‌ها، ردشده/ناموفق‌ها و گزارش زنده."""
from __future__ import annotations

import csv
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..config import ACCENT, CAMPAIGN_STATUS_FA, ITEM_STATUS_FA, PANEL
from ..utils import local_now, parse_ts
from .widgets import FONT, make_tree, panel, rebuild_tree

ALL = "__all__"


class QueueTab:
    def __init__(self, app, parent):
        self.app = app
        self.frame = ttk.Frame(parent, padding=14)
        self.progress_var = tk.StringVar(value="")
        self._last_refresh = 0.0
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        top = panel(self.frame, "کمپین‌ها",
                    "یک کمپین را انتخاب کن تا افراد صف و ارسال‌شده‌هایش را پایین ببینی (بدون انتخاب: همهٔ کمپین‌ها).")
        top.pack(fill="x")
        cols = [("title", "عنوان", 170, "e"), ("key", "شناسه", 170, "e"), ("account", "حساب", 110, "e"),
                ("when", "زمان", 135, "center"), ("status", "وضعیت", 100, "center"), ("progress", "ارسال/کل", 80, "center"),
                ("note", "نتیجه", 380, "e")]
        box, self.camp_tree = make_tree(top, cols, height=5)
        box.pack(fill="x", padx=12, pady=(0, 6))
        self.camp_tree.bind("<<TreeviewSelect>>", lambda _e: self.refresh_items())
        bar = tk.Frame(top, bg=PANEL)
        bar.pack(fill="x", padx=12, pady=(0, 10))
        ttk.Button(bar, text="شروع / ادامه", style="Accent.TButton", command=self.start).pack(side="right", padx=4)
        ttk.Button(bar, text="توقف", command=self.stop).pack(side="right", padx=4)
        ttk.Button(bar, text="لغو کمپین", command=self.cancel).pack(side="right", padx=4)
        ttk.Button(bar, text="حذف کمپین", command=self.delete).pack(side="left", padx=4)
        ttk.Button(bar, text="به‌روزرسانی", command=self.refresh).pack(side="left", padx=4)

        self.nb = ttk.Notebook(self.frame)
        self.nb.pack(fill="both", expand=True, pady=(10, 0))
        item_cols = [("pos", "#", 45, "center"), ("name", "نام", 190, "e"), ("username", "نام کاربری", 140, "e"),
                     ("user_id", "شناسه عددی", 110, "center"), ("campaign", "کمپین", 150, "e"),
                     ("status", "وضعیت", 90, "center"), ("time", "زمان", 135, "center"), ("error", "توضیح", 260, "e")]
        self.trees: dict[str, ttk.Treeview] = {}
        for tab_id, title, selectmode in (("pending", "در صف", "extended"), ("sent", "ارسال‌شده‌ها", "browse"),
                                          ("other", "ناموفق / ردشده", "browse")):
            holder = tk.Frame(self.nb, bg=PANEL)
            box, tree = make_tree(holder, item_cols, selectmode=selectmode, height=7)
            box.pack(fill="both", expand=True, padx=8, pady=8)
            self.trees[tab_id] = tree
            self.nb.add(holder, text=title)
            if tab_id == "pending":
                row = tk.Frame(holder, bg=PANEL)
                row.pack(fill="x", padx=8, pady=(0, 8))
                ttk.Button(row, text="حذف افراد انتخابی از صف", command=self.remove_from_queue).pack(side="right")
            if tab_id == "sent":
                row = tk.Frame(holder, bg=PANEL)
                row.pack(fill="x", padx=8, pady=(0, 8))
                ttk.Button(row, text="خروجی CSV", command=self.export_sent).pack(side="right")

        tk.Label(self.frame, textvariable=self.progress_var, bg="#F4F6FA", fg=ACCENT, anchor="e",
                 font=(FONT, 9, "bold")).pack(fill="x", pady=(8, 2))
        self.log = tk.Text(self.frame, height=6, state="disabled", font=("Consolas", 9), relief="solid", bd=1, wrap="word")
        self.log.pack(fill="x")

    # ---------------------------------------------------------------- داده
    def selected_key(self) -> str | None:
        sel = self.camp_tree.selection()
        return sel[0] if sel else None

    def refresh(self):
        rows = []
        for c in self.app.store.campaigns_overview():
            note = c["result_note"]
            if c["blocked_until"] and c["status"] == "paused":
                note += f"  [تا {c['blocked_until']} صبر کن]"
            rows.append((c["campaign_key"], (c["title"], c["campaign_key"], c["account_label"] or "حذف‌شده",
                                             c["scheduled_at"][:16], CAMPAIGN_STATUS_FA.get(c["status"], c["status"]),
                                             f"{c['n_sent']}/{c['n_total']}", note)))
        rebuild_tree(self.camp_tree, rows)
        self.refresh_items()

    def refresh_items(self):
        key = self.selected_key()
        store = self.app.store
        groups = {"pending": (["pending", "sending"], False), "sent": (["sent"], True),
                  "other": (["failed", "unknown", "skipped", "duplicate", "removed"], True)}
        for tab_id, (statuses, newest) in groups.items():
            rows = []
            for r in store.queue_items(key, statuses, newest_first=newest, limit=1500):
                rows.append((f"{r['campaign_key']}|{r['user_id']}",
                             (r["position"], r["name"] or "—", ("@" + r["username"]) if r["username"] else "—", r["user_id"],
                              r["title"], ITEM_STATUS_FA.get(r["status"], r["status"]), r["updated_at"], r["error"])))
            rebuild_tree(self.trees[tab_id], rows)
            self.nb.tab(list(self.trees).index(tab_id), text={"pending": "در صف", "sent": "ارسال‌شده‌ها",
                                                              "other": "ناموفق / ردشده"}[tab_id] + f" ({len(rows)})")

    # ------------------------------------------------------------- رویدادها
    def handle_event(self, kind: str, data: dict):
        if kind == "progress":
            self.progress_var.set(f"{data['done']}/{data['total']} بررسی شد — موفق: {data['sent']} | "
                                  f"ردشده/تکراری: {data['skipped']} | خطا: {data['failed']}")
            now = local_now().timestamp()
            if now - self._last_refresh > 2:  # پرتکرار نشود
                self._last_refresh = now
                self.refresh()
        elif kind == "log":
            self._log(data["text"])
        elif kind in ("refresh", "finished"):
            if kind == "finished":
                self._log(f"پایان: {data.get('note', '')}")
            self.refresh()

    def _log(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", f"[{local_now():%H:%M:%S}] {text}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    # ------------------------------------------------------------- عملیات
    def start(self):
        key = self.selected_key()
        if not key:
            messagebox.showinfo("کمپین", "یک کمپین را از جدول انتخاب کن.")
            return
        camp = self.app.store.campaign(key)
        if self.app.scheduler.busy:
            messagebox.showwarning("در حال ارسال", "یک کمپین در حال اجراست.")
            return
        if camp["status"] not in ("draft", "paused", "missed", "scheduled"):
            messagebox.showinfo("کمپین", "این کمپین قابل شروع/ادامه نیست.")
            return
        if not self.app.bridge.is_connected(int(camp["account_id"])):
            messagebox.showwarning("حساب متصل نیست", "حساب این کمپین را در تب «حساب‌ها» وصل کن.")
            return
        blocked = parse_ts(camp["blocked_until"])
        if blocked and blocked > local_now():
            if not messagebox.askyesno("هنوز زود است", f"تلگرام تا {blocked:%Y-%m-%d %H:%M:%S} محدودیت داده است. "
                                                       "با این حال ادامه بدهم؟ (پیشنهاد نمی‌شود)"):
                return
        if "PeerFlood" in camp["result_note"] or "ضداسپم" in camp["result_note"]:
            if not messagebox.askyesno("هشدار ضداسپم", "تلگرام قبلاً روی این حساب خطای ضداسپم داده است. ادامهٔ ارسال می‌تواند "
                                                       "حساب را محدودتر کند. مطمئنی؟"):
                return
        if self.app.store.start_now(key):
            self.app.scheduler.tick()
            self.refresh()

    def stop(self):
        if not self.app.scheduler.busy:
            messagebox.showinfo("توقف", "کمپینی در حال اجرا نیست.")
            return
        self.app.scheduler.stop_current()
        self._log("درخواست توقف ثبت شد؛ پس از پیام فعلی متوقف می‌شود.")

    def cancel(self):
        key = self.selected_key()
        if key and messagebox.askyesno("لغو کمپین", "این کمپین لغو شود؟ (افراد باقی‌مانده در صف دیگر ارسال نمی‌شوند)"):
            if self.app.scheduler.current_key == key:
                self.app.scheduler.stop_current()
            self.app.store.cancel_campaign(key)
            self.refresh()

    def delete(self):
        key = self.selected_key()
        if key and messagebox.askyesno("حذف کمپین", "کمپین و صفش از فهرست حذف شود؟ (سابقهٔ جلوگیری از تکرار می‌ماند)"):
            if not self.app.store.delete_campaign(key):
                messagebox.showwarning("حذف", "کمپین در حال ارسال را نمی‌شود حذف کرد؛ اول متوقفش کن.")
            self.refresh()

    def remove_from_queue(self):
        tree = self.trees["pending"]
        by_campaign: dict[str, list[int]] = {}
        for iid in tree.selection():
            key, uid = iid.split("|")
            by_campaign.setdefault(key, []).append(int(uid))
        if not by_campaign:
            return
        for key, ids in by_campaign.items():
            self.app.store.remove_pending(key, ids)
        self.refresh()

    def export_sent(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="sent_log.csv")
        if not path:
            return
        rows = self.app.store.queue_items(self.selected_key(), ["sent"], newest_first=True, limit=100000)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["campaign", "user_id", "name", "username", "time"])
            for r in rows:
                w.writerow([r["title"], r["user_id"], r["name"], r["username"], r["updated_at"]])
        messagebox.showinfo("خروجی", f"فایل ذخیره شد:\n{path}")
