# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
from datetime import datetime

TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def local_now() -> datetime:
    return datetime.now().astimezone().replace(tzinfo=None)


def fmt_ts(value: datetime) -> str:
    return value.strftime(TS_FORMAT)


def parse_ts(text: str | None) -> datetime | None:
    try:
        return datetime.strptime(text or "", TS_FORMAT)
    except ValueError:
        return None


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def mask_secret(value: str, keep: int = 4) -> str:
    if not value:
        return ""
    return value[:keep] + "•" * max(0, len(value) - keep)
