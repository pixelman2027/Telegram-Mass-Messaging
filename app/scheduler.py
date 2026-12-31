# -*- coding: utf-8 -*-
"""زمان‌بند: هر چند ثانیه یک‌بار (از رشتهٔ اصلی رابط) کمپین‌های رسیده را اجرا می‌کند؛ هر لحظه فقط یک کمپین."""
from __future__ import annotations

from typing import Any, Callable

from .db import Store
from .sender import CampaignRunner
from .utils import local_now, parse_ts


class Scheduler:
    def __init__(self, store: Store, bridge, get_settings: Callable[[], dict[str, Any]],
                 emit: Callable[[str, dict[str, Any]], None]):
        self.store, self.bridge, self.get_settings, self.emit = store, bridge, get_settings, emit
        self.runner: CampaignRunner | None = None
        self.current_key: str | None = None

    @property
    def busy(self) -> bool:
        return self.runner is not None

    def tick(self):
        if self.busy:
            return
        now = local_now()
        stale_minutes = self.get_settings()["stale_minutes"]
        for camp in self.store.due_campaigns():
            when = parse_ts(camp["scheduled_at"])
            if stale_minutes and when and (now - when).total_seconds() > stale_minutes * 60:
                # مثلاً برنامه چند روز بسته بوده؛ تبریک دیرهنگام خودکار نرود.
                self.store.mark_missed(camp["campaign_key"],
                                       "زمان ارسال گذشته بود و برنامه باز نبود؛ در صورت نیاز دستی شروع کن.")
                self.emit("log", {"text": f"کمپین «{camp['title']}» از دست رفت (زمانش گذشته بود)."})
                self.emit("refresh", {})
                continue
            blocked = parse_ts(camp["blocked_until"])
            if blocked and blocked > now:
                continue
            if not self.bridge.is_connected(int(camp["account_id"])):
                continue  # حساب هنوز وصل نشده؛ بعداً دوباره بررسی می‌شود
            if self.store.claim_campaign(camp["campaign_key"]):
                self._start(dict(camp))
                return

    def _start(self, camp: dict[str, Any]):
        self.runner = CampaignRunner(self.store, self.bridge, self.get_settings, self.emit)
        self.current_key = camp["campaign_key"]
        self.emit("log", {"text": f"شروع کمپین «{camp['title']}»"})
        self.emit("refresh", {})
        self.bridge.submit(self.runner.run(camp), self._finished)

    def _finished(self, result, error):
        key, self.runner, self.current_key = self.current_key, None, None
        if error is not None:
            self.store.finish_campaign(key, "paused", f"خطا: {error}")
            result = {"key": key, "state": "paused", "reason": "error", "note": f"خطا: {error}"}
        self.emit("finished", result)

    def stop_current(self):
        if self.runner is not None:
            self.runner.stop.set()
