# -*- coding: utf-8 -*-
"""اجرای یک کمپین: ارسال به صورت دسته‌ای (مثلاً ۵ نفر ← مکث ۳ ثانیه)، با توقف ایمن در خطاهای تلگرام."""
from __future__ import annotations

import asyncio
import json
import random
import threading
import time
from datetime import timedelta
from typing import Any, Callable

from .db import Store
from .telegram_client import FloodWaitError, PeerFloodError, RPCError
from .utils import fmt_ts, local_now

Emit = Callable[[str, dict[str, Any]], None]

STOP_REASONS = {
    "stopped": "توسط کاربر متوقف شد.",
    "flood": "تلگرام FloodWait داد؛ ارسال متوقف شد.",
    "peerflood": "تلگرام خطای ضداسپم (PeerFlood) داد؛ ارسال متوقف شد. تا بررسی حساب ادامه نده.",
    "daily_limit": "به سقف ارسال روزانه رسیدی.",
    "errors": "چند خطای پیاپی رخ داد؛ برای ایمنی متوقف شد.",
    "unknown": "نتیجهٔ یک ارسال نامشخص ماند (مثلاً قطع شبکه)؛ برای جلوگیری از تکرار متوقف شد.",
}


class CampaignRunner:
    def __init__(self, store: Store, bridge, get_settings: Callable[[], dict[str, Any]], emit: Emit):
        self.store, self.bridge, self.get_settings, self.emit = store, bridge, get_settings, emit
        self.stop = threading.Event()

    async def _sleep(self, seconds: float):
        """خواب قابل‌قطع: با زدن «توقف» حداکثر ۰٫۲۵ ثانیه بعد بیدار می‌شود."""
        end = time.monotonic() + seconds
        while not self.stop.is_set():
            left = end - time.monotonic()
            if left <= 0:
                return
            await asyncio.sleep(min(0.25, left))

    async def run(self, campaign: dict[str, Any]) -> dict[str, Any]:
        key, aid = campaign["campaign_key"], int(campaign["account_id"])
        phash, kind = campaign["payload_hash"], campaign["kind"]
        payload = json.loads(campaign["payload_json"])
        if not self.bridge.is_connected(aid):
            raise RuntimeError("حساب این کمپین متصل نیست.")
        items = self.store.pending_user_ids(key)
        source_message = await self.bridge.prepare_forward(aid, payload) if kind == "forward" and items else None

        sent = skipped = failed = batch_count = consecutive = 0
        state, blocked_until, detail = "running", "", ""
        total = len(items)

        for idx, uid in enumerate(items, 1):
            if self.stop.is_set():
                state = "stopped"
                break
            cfg = self.get_settings()
            if cfg["daily_limit"] and self.store.sent_today(aid) >= cfg["daily_limit"]:
                state, blocked_until = "daily_limit", self.store.tomorrow_start()
                break
            rec = self.store.get_recipient(aid, uid)
            if rec is None or not rec["approved"]:
                self.store.set_item(key, uid, "skipped", "مجوز دریافت لغو شده یا فرد در فهرست نیست")
                skipped += 1
                continue
            if not self.store.reserve_delivery(uid, phash, key, aid):
                self.store.set_item(key, uid, "duplicate", "همین محتوا قبلاً برای این فرد ارسال/ثبت شده")
                skipped += 1
                continue

            self.store.set_item(key, uid, "sending")
            try:
                await self.bridge.send_to(aid, uid, int(rec["access_hash"]), kind, payload, source_message)
            except (FloodWaitError, PeerFloodError) as exc:
                # مطمئنیم پیام نرفته: رزرو آزاد و فرد در صف می‌ماند تا بعداً دستی ادامه دهی.
                self.store.release_delivery(uid, phash)
                self.store.set_item(key, uid, "pending", f"محدودیت تلگرام: {exc}")
                if isinstance(exc, FloodWaitError):
                    wait = int(getattr(exc, "seconds", 0) or 0)
                    blocked_until = fmt_ts(local_now() + timedelta(seconds=wait + 5))
                    state, detail = "flood", f" (حدود {wait} ثانیه صبر لازم است)"
                else:
                    state = "peerflood"
                break
            except (RPCError, ValueError, TypeError) as exc:  # قطعاً ارسال نشده
                self.store.mark_delivery(uid, phash, "failed", str(exc))
                self.store.set_item(key, uid, "failed", str(exc))
                failed += 1
                consecutive += 1
                if consecutive >= cfg["max_consecutive_errors"]:
                    state = "errors"
                    break
            except Exception as exc:  # noqa: BLE001 - نتیجه نامشخص؛ هرگز خودکار تکرار نمی‌شود
                self.store.mark_delivery(uid, phash, "unknown", str(exc))
                self.store.set_item(key, uid, "unknown", str(exc))
                state, detail = "unknown", f" ({exc})"
                break
            else:
                self.store.mark_delivery(uid, phash, "sent")
                self.store.set_item(key, uid, "sent")
                sent += 1
                consecutive = 0

            batch_count += 1
            self.emit("progress", {"key": key, "done": idx, "total": total, "sent": sent,
                                   "skipped": skipped, "failed": failed})
            if idx >= total:
                break
            if cfg["batch_enabled"] and batch_count >= cfg["batch_size"]:
                self.emit("log", {"text": f"{batch_count} پیام ارسال شد؛ مکث {cfg['batch_pause']:g} ثانیه…"})
                await self._sleep(cfg["batch_pause"])
                batch_count = 0
            else:
                await self._sleep(random.uniform(cfg["delay_min"], cfg["delay_max"]))

        counts = self.store.queue_counts(key)
        left = counts.get("pending", 0)
        summary = (f"ارسال‌شده: {counts.get('sent', 0)} | در صف: {left} | ناموفق: {counts.get('failed', 0)} | "
                   f"نامشخص: {counts.get('unknown', 0)} | ردشده/تکراری: "
                   f"{counts.get('skipped', 0) + counts.get('duplicate', 0)}")
        if state == "running":
            final = "partial" if counts.get("failed") or counts.get("unknown") else "done"
            note = summary
        else:
            final = "paused"
            note = STOP_REASONS[state] + detail + " — " + summary
        self.store.finish_campaign(key, final, note, blocked_until)
        return {"key": key, "state": final, "reason": state, "note": note}
