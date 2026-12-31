# -*- coding: utf-8 -*-
"""لایهٔ پایگاه‌داده (SQLite): حساب‌ها، مخاطبان، کمپین‌ها، صف، سوابق ارسال و تنظیمات."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

from .config import DATA_DIR, DB_PATH, SESSION_DIR, SETTINGS_SPEC, normalize_settings
from .utils import fmt_ts, local_now, sha256_text

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    api_id INTEGER NOT NULL,
    api_hash TEXT NOT NULL,
    phone TEXT NOT NULL,
    tg_user_id INTEGER,
    tg_name TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    last_login_at TEXT NOT NULL DEFAULT ''
);
-- access_hash مخصوص هر حساب است؛ برای همین کلید (account_id, user_id) است.
CREATE TABLE IF NOT EXISTS recipients (
    account_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    access_hash INTEGER NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    username TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    approved INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (account_id, user_id)
);
CREATE TABLE IF NOT EXISTS campaigns (
    campaign_key TEXT PRIMARY KEY,
    account_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    finished_at TEXT NOT NULL DEFAULT '',
    result_note TEXT NOT NULL DEFAULT '',
    blocked_until TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS queue_items (
    campaign_key TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (campaign_key, user_id)
);
-- جلوگیری از ارسال تکراری: یک ردیف برای هر (فرد، محتوا)، مستقل از شناسهٔ کمپین
CREATE TABLE IF NOT EXISTS deliveries (
    user_id INTEGER NOT NULL,
    payload_hash TEXT NOT NULL,
    account_id INTEGER NOT NULL DEFAULT 0,
    campaign_key TEXT NOT NULL,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, payload_hash)
);
CREATE INDEX IF NOT EXISTS idx_campaign_due ON campaigns(status, scheduled_at);
CREATE INDEX IF NOT EXISTS idx_queue_status ON queue_items(campaign_key, status);
"""


class Store:
    def __init__(self, path: Path = DB_PATH):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        SESSION_DIR.mkdir(parents=True, exist_ok=True)
        self.path = Path(path)
        legacy = self._extract_legacy()
        with self.tx() as db:
            db.executescript(SCHEMA)
            for row in legacy:
                db.execute(
                    "INSERT OR IGNORE INTO deliveries(user_id,payload_hash,account_id,campaign_key,status,"
                    "updated_at,error) VALUES(?,?,0,?,?,?,?)", tuple(row))
        self.recover_interrupted()

    # ------------------------------------------------------------------ infra
    @contextmanager
    def tx(self):
        """اتصال کوتاه‌مدت؛ برخلاف `with sqlite3.connect()` حتماً بسته می‌شود (در ویندوز قفل فایل نمی‌ماند)."""
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _extract_legacy(self) -> list[tuple]:
        """اگر پایگاه‌دادهٔ نسخهٔ قدیمی (تک‌حسابی) وجود دارد: پشتیبان بگیر و سابقهٔ ارسال را نگه دار."""
        if not self.path.exists():
            return []
        con = sqlite3.connect(self.path)
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(recipients)")]
            if not cols or "account_id" in cols:
                return []
            rows = con.execute(
                "SELECT user_id,payload_hash,campaign_key,status,updated_at,error FROM deliveries").fetchall()
            backup = sqlite3.connect(self.path.with_name("greetings.legacy-backup.sqlite3"))
            con.backup(backup)
            backup.close()
        finally:
            con.close()
        for suffix in ("", "-wal", "-shm"):
            Path(str(self.path) + suffix).unlink(missing_ok=True)
        return rows

    def recover_interrupted(self):
        """بعد از بستن ناگهانی برنامه: هیچ ارسال نیمه‌کاره‌ای دوباره خودکار تکرار نمی‌شود."""
        now = fmt_ts(local_now())
        with self.tx() as db:
            db.execute("UPDATE campaigns SET status='paused', result_note='برنامه هنگام ارسال بسته شد؛ بررسی کن و ادامه بده.' "
                       "WHERE status='sending'")
            db.execute("UPDATE queue_items SET status='unknown', updated_at=?, error='ارسال نیمه‌کاره ماند' "
                       "WHERE status='sending'", (now,))
            db.execute("UPDATE deliveries SET status='unknown', updated_at=? WHERE status='sending'", (now,))

    # --------------------------------------------------------------- settings
    def get_raw(self, key: str, default: str | None = None) -> str | None:
        with self.tx() as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_raw(self, key: str, value: str):
        with self.tx() as db:
            db.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def get_settings(self) -> dict[str, Any]:
        with self.tx() as db:
            raw = {r["key"]: r["value"] for r in db.execute("SELECT key,value FROM settings")}
        return normalize_settings(raw)

    def save_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        clean = normalize_settings(values)
        with self.tx() as db:
            for key in SETTINGS_SPEC:
                value = clean[key]
                text = ("1" if value else "0") if isinstance(value, bool) else str(value)
                db.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                           "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, text))
        return clean

    # --------------------------------------------------------------- accounts
    def accounts(self):
        with self.tx() as db:
            return db.execute("SELECT * FROM accounts ORDER BY id").fetchall()

    def account(self, account_id: int):
        with self.tx() as db:
            return db.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()

    def add_account(self, label: str, api_id: int, api_hash: str, phone: str) -> int:
        with self.tx() as db:
            cur = db.execute(
                "INSERT INTO accounts(label,api_id,api_hash,phone,created_at) VALUES(?,?,?,?,?)",
                (label, api_id, api_hash, phone, fmt_ts(local_now())))
            return int(cur.lastrowid)

    def update_account(self, account_id: int, label: str, api_id: int, api_hash: str, phone: str):
        with self.tx() as db:
            db.execute("UPDATE accounts SET label=?,api_id=?,api_hash=?,phone=? WHERE id=?",
                       (label, api_id, api_hash, phone, account_id))

    def set_account_identity(self, account_id: int, tg_user_id: int, tg_name: str):
        with self.tx() as db:
            db.execute("UPDATE accounts SET tg_user_id=?,tg_name=?,last_login_at=? WHERE id=?",
                       (tg_user_id, tg_name, fmt_ts(local_now()), account_id))

    def delete_account(self, account_id: int):
        with self.tx() as db:
            db.execute("DELETE FROM recipients WHERE account_id=?", (account_id,))
            db.execute("DELETE FROM accounts WHERE id=?", (account_id,))

    # ------------------------------------------------------------- recipients
    def upsert_recipients(self, account_id: int, people: list[dict[str, Any]]) -> int:
        now = fmt_ts(local_now())
        with self.tx() as db:
            for p in people:
                db.execute("""
                    INSERT INTO recipients(account_id,user_id,access_hash,name,username,source,approved,updated_at)
                    VALUES(?,?,?,?,?,?,0,?)
                    ON CONFLICT(account_id,user_id) DO UPDATE SET
                        access_hash=excluded.access_hash, name=excluded.name, username=excluded.username,
                        source=excluded.source, updated_at=excluded.updated_at
                """, (account_id, p["user_id"], p["access_hash"], p["name"], p["username"], p["source"], now))
        return len(people)

    def recipients(self, account_id: int):
        with self.tx() as db:
            return db.execute("SELECT * FROM recipients WHERE account_id=? ORDER BY name COLLATE NOCASE",
                              (account_id,)).fetchall()

    def get_recipient(self, account_id: int, user_id: int):
        with self.tx() as db:
            return db.execute("SELECT * FROM recipients WHERE account_id=? AND user_id=?",
                              (account_id, user_id)).fetchone()

    def set_approved(self, account_id: int, user_ids: Iterable[int], approved: bool):
        now = fmt_ts(local_now())
        with self.tx() as db:
            db.executemany("UPDATE recipients SET approved=?,updated_at=? WHERE account_id=? AND user_id=?",
                           [(1 if approved else 0, now, account_id, int(u)) for u in user_ids])

    # -------------------------------------------------------------- campaigns
    def create_campaign(self, key: str, account_id: int, title: str, kind: str, payload: dict,
                        recipients: list[int], scheduled_at: datetime, status: str = "scheduled") -> str:
        payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        # محتوای یکسان برای یک فرد، حتی با شناسهٔ کمپین دیگر، یک اثرانگشت دارد.
        payload_hash = sha256_text(kind + "\0" + payload_json)
        now = fmt_ts(local_now())
        with self.tx() as db:
            if db.execute("SELECT 1 FROM campaigns WHERE campaign_key=?", (key,)).fetchone():
                raise ValueError("شناسهٔ این کمپین قبلاً استفاده شده است. شناسهٔ دیگری انتخاب کن.")
            db.execute("""INSERT INTO campaigns(campaign_key,account_id,title,kind,payload_json,payload_hash,
                          scheduled_at,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                       (key, account_id, title, kind, payload_json, payload_hash, fmt_ts(scheduled_at), status, now))
            db.executemany("INSERT INTO queue_items(campaign_key,user_id,position,status,updated_at) "
                           "VALUES(?,?,?,'pending',?)",
                           [(key, int(uid), pos, now) for pos, uid in enumerate(recipients, 1)])
        return payload_hash

    def campaign(self, key: str):
        with self.tx() as db:
            return db.execute("SELECT * FROM campaigns WHERE campaign_key=?", (key,)).fetchone()

    def campaigns_overview(self, limit: int = 200):
        with self.tx() as db:
            return db.execute("""
                SELECT c.*, a.label AS account_label,
                       COALESCE(SUM(q.status='sent'),0) AS n_sent,
                       COALESCE(SUM(q.status='pending'),0) AS n_pending,
                       COUNT(q.user_id) AS n_total
                FROM campaigns c
                LEFT JOIN accounts a ON a.id=c.account_id
                LEFT JOIN queue_items q ON q.campaign_key=c.campaign_key
                GROUP BY c.campaign_key ORDER BY c.created_at DESC LIMIT ?""", (limit,)).fetchall()

    def due_campaigns(self):
        with self.tx() as db:
            return db.execute("SELECT * FROM campaigns WHERE status='scheduled' AND scheduled_at<=? "
                              "ORDER BY scheduled_at", (fmt_ts(local_now()),)).fetchall()

    def claim_campaign(self, key: str) -> bool:
        with self.tx() as db:
            cur = db.execute("UPDATE campaigns SET status='sending',result_note='' "
                             "WHERE campaign_key=? AND status='scheduled'", (key,))
            return cur.rowcount == 1

    def finish_campaign(self, key: str, status: str, note: str, blocked_until: str = ""):
        with self.tx() as db:
            db.execute("UPDATE campaigns SET status=?,finished_at=?,result_note=?,blocked_until=? WHERE campaign_key=?",
                       (status, fmt_ts(local_now()), note[:1000], blocked_until, key))

    def start_now(self, key: str) -> bool:
        """شروع/ادامهٔ دستی: کمپین را برای همین الان زمان‌بندی می‌کند."""
        with self.tx() as db:
            cur = db.execute("UPDATE campaigns SET status='scheduled',scheduled_at=? WHERE campaign_key=? "
                             "AND status IN ('draft','paused','missed','scheduled')",
                             (fmt_ts(local_now()), key))
            return cur.rowcount == 1

    def cancel_campaign(self, key: str):
        with self.tx() as db:
            db.execute("UPDATE campaigns SET status='cancelled',finished_at=?,result_note='توسط کاربر لغو شد' "
                       "WHERE campaign_key=? AND status!='sending'", (fmt_ts(local_now()), key))

    def delete_campaign(self, key: str) -> bool:
        with self.tx() as db:
            row = db.execute("SELECT status FROM campaigns WHERE campaign_key=?", (key,)).fetchone()
            if not row or row["status"] == "sending":
                return False
            db.execute("DELETE FROM queue_items WHERE campaign_key=?", (key,))
            db.execute("DELETE FROM campaigns WHERE campaign_key=?", (key,))
        return True  # سوابق «deliveries» عمداً می‌ماند تا جلوی تکرار گرفته شود

    def mark_missed(self, key: str, note: str):
        with self.tx() as db:
            db.execute("UPDATE campaigns SET status='missed',result_note=? WHERE campaign_key=? AND status='scheduled'",
                       (note, key))

    # ------------------------------------------------------------------ queue
    def pending_user_ids(self, key: str) -> list[int]:
        with self.tx() as db:
            rows = db.execute("SELECT user_id FROM queue_items WHERE campaign_key=? AND status='pending' "
                              "ORDER BY position", (key,)).fetchall()
        return [int(r["user_id"]) for r in rows]

    def set_item(self, key: str, user_id: int, status: str, error: str = ""):
        with self.tx() as db:
            db.execute("UPDATE queue_items SET status=?,error=?,updated_at=? WHERE campaign_key=? AND user_id=?",
                       (status, error[:500], fmt_ts(local_now()), key, int(user_id)))

    def remove_pending(self, key: str, user_ids: Iterable[int]):
        now = fmt_ts(local_now())
        with self.tx() as db:
            db.executemany("UPDATE queue_items SET status='removed',updated_at=? "
                           "WHERE campaign_key=? AND user_id=? AND status='pending'",
                           [(now, key, int(u)) for u in user_ids])

    def queue_counts(self, key: str) -> dict[str, int]:
        with self.tx() as db:
            rows = db.execute("SELECT status,COUNT(*) AS n FROM queue_items WHERE campaign_key=? GROUP BY status",
                              (key,)).fetchall()
        return {r["status"]: int(r["n"]) for r in rows}

    def queue_items(self, key: str | None = None, statuses: Iterable[str] | None = None,
                    newest_first: bool = False, limit: int = 3000):
        sql = """SELECT q.campaign_key, q.user_id, q.position, q.status, q.error, q.updated_at,
                        c.title AS title, COALESCE(r.name,'') AS name, COALESCE(r.username,'') AS username
                 FROM queue_items q
                 JOIN campaigns c ON c.campaign_key=q.campaign_key
                 LEFT JOIN recipients r ON r.account_id=c.account_id AND r.user_id=q.user_id"""
        where: list[str] = []
        args: list[Any] = []
        if key:
            where.append("q.campaign_key=?")
            args.append(key)
        if statuses:
            statuses = list(statuses)
            where.append("q.status IN (%s)" % ",".join("?" * len(statuses)))
            args += statuses
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY q.updated_at DESC, q.position LIMIT ?" if newest_first else " ORDER BY q.position LIMIT ?"
        args.append(limit)
        with self.tx() as db:
            return db.execute(sql, args).fetchall()

    # ------------------------------------------------------------- deliveries
    def reserve_delivery(self, user_id: int, payload_hash: str, key: str, account_id: int) -> bool:
        """قبل از ارسال رزرو می‌کند؛ وضعیت sending/sent/unknown هرگز خودکار تکرار نمی‌شود."""
        now = fmt_ts(local_now())
        with self.tx() as db:
            row = db.execute("SELECT status FROM deliveries WHERE user_id=? AND payload_hash=?",
                             (user_id, payload_hash)).fetchone()
            if row and row["status"] in ("sending", "sent", "unknown"):
                return False
            if row:
                db.execute("UPDATE deliveries SET campaign_key=?,account_id=?,status='sending',updated_at=?,error='' "
                           "WHERE user_id=? AND payload_hash=?", (key, account_id, now, user_id, payload_hash))
            else:
                db.execute("INSERT INTO deliveries(user_id,payload_hash,account_id,campaign_key,status,updated_at) "
                           "VALUES(?,?,?,?,'sending',?)", (user_id, payload_hash, account_id, key, now))
        return True

    def release_delivery(self, user_id: int, payload_hash: str):
        """رزرو را آزاد می‌کند (وقتی مطمئنیم پیام نرفته، مثل FloodWait)."""
        with self.tx() as db:
            db.execute("DELETE FROM deliveries WHERE user_id=? AND payload_hash=? AND status='sending'",
                       (user_id, payload_hash))

    def mark_delivery(self, user_id: int, payload_hash: str, status: str, error: str = ""):
        with self.tx() as db:
            db.execute("UPDATE deliveries SET status=?,updated_at=?,error=? WHERE user_id=? AND payload_hash=?",
                       (status, fmt_ts(local_now()), error[:800], user_id, payload_hash))

    def sent_today(self, account_id: int) -> int:
        start = fmt_ts(local_now().replace(hour=0, minute=0, second=0, microsecond=0))
        with self.tx() as db:
            row = db.execute("SELECT COUNT(*) AS n FROM deliveries WHERE account_id=? AND status='sent' "
                             "AND updated_at>=?", (account_id, start)).fetchone()
        return int(row["n"])

    @staticmethod
    def tomorrow_start() -> str:
        t = local_now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return fmt_ts(t)
