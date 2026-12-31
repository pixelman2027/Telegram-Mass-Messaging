# -*- coding: utf-8 -*-
"""ثابت‌ها، مسیرها، تنظیمات پیش‌فرض و برچسب‌های فارسی وضعیت‌ها."""
from __future__ import annotations

from pathlib import Path
from typing import Any

APP_TITLE = "مدیریت پیام‌های مناسبتی"
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "personal_telegram_data"
SESSION_DIR = DATA_DIR / "sessions"
DB_PATH = DATA_DIR / "greetings.sqlite3"

# ---- رنگ‌ها ----
BG = "#F4F6FA"
PANEL = "#FFFFFF"
INK = "#172033"
MUTED = "#667085"
ACCENT = "#3157D5"
GREEN = "#168653"
RED = "#B42318"
AMBER = "#8A4B08"

# ---- تنظیمات: (نوع، پیش‌فرض، حداقل، حداکثر) ----
MIN_MESSAGE_DELAY = 1.0  # کف فاصلهٔ بین دو پیام (ثانیه) برای محافظت از حساب
SETTINGS_SPEC: dict[str, tuple[type, Any, Any, Any]] = {
    "batch_enabled": (bool, True, None, None),
    "batch_size": (int, 5, 1, 500),
    "batch_pause": (float, 3.0, 0.0, 3600.0),
    "delay_min": (float, 1.5, MIN_MESSAGE_DELAY, 600.0),
    "delay_max": (float, 2.5, MIN_MESSAGE_DELAY, 600.0),
    "daily_limit": (int, 150, 0, 10000),
    "max_consecutive_errors": (int, 3, 1, 100),
    "stale_minutes": (int, 120, 0, 100000),
    "include_contacts": (bool, True, None, None),
    "include_dialogs": (bool, True, None, None),
    "dialogs_limit": (int, 1000, 1, 10000),
}


def normalize_settings(raw: dict[str, Any]) -> dict[str, Any]:
    """تبدیل مقدارهای خام (رشته) به نوع درست و محدود کردن به بازهٔ مجاز."""
    out: dict[str, Any] = {}
    for key, (typ, default, lo, hi) in SETTINGS_SPEC.items():
        value = raw.get(key, default)
        try:
            if typ is bool:
                value = value in (True, 1, "1", "true", "True")
            else:
                value = typ(float(value)) if typ is int else float(value)
                value = max(lo, min(hi, value))
        except (TypeError, ValueError):
            value = default
        out[key] = value
    if out["delay_max"] < out["delay_min"]:
        out["delay_max"] = out["delay_min"]
    return out


CAMPAIGN_STATUS_FA = {
    "draft": "پیش‌نویس", "scheduled": "زمان‌بندی‌شده", "sending": "در حال ارسال",
    "paused": "متوقف", "done": "پایان‌یافته", "partial": "پایان با خطا",
    "cancelled": "لغوشده", "missed": "از دست رفته",
}
ITEM_STATUS_FA = {
    "pending": "در صف", "sending": "در حال ارسال", "sent": "ارسال شد", "failed": "ناموفق",
    "skipped": "ردشده", "duplicate": "تکراری", "unknown": "نامشخص", "removed": "حذف از صف",
}
