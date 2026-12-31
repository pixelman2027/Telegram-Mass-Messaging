# -*- coding: utf-8 -*-
"""اتصال به تلگرام (Telethon). چند حساب هم‌زمان نگهداری می‌شود، اما هر کمپین فقط با یک حساب اجرا می‌شود
و هیچ‌وقت برای دورزدن محدودیت به حساب دیگر سوئیچ نمی‌کند."""
from __future__ import annotations

import asyncio
import threading
from typing import Any, Callable

from .config import SESSION_DIR

try:
    from telethon import TelegramClient
    from telethon.errors import (  # noqa: F401 - بازصادر برای sender.py
        FloodWaitError, PeerFloodError, RPCError, SessionPasswordNeededError)
    from telethon.tl.functions.contacts import GetContactsRequest
    from telethon.tl.types import InputPeerUser, User
    TELETHON_OK = True
except ImportError:  # رابط کاربری باز می‌شود و راهنمای نصب نشان می‌دهد
    TELETHON_OK = False
    TelegramClient = GetContactsRequest = InputPeerUser = User = None  # type: ignore[assignment]

    class RPCError(Exception):  # type: ignore[no-redef]
        pass

    class FloodWaitError(RPCError):  # type: ignore[no-redef]
        seconds = 0

    class PeerFloodError(RPCError):  # type: ignore[no-redef]
        pass

    class SessionPasswordNeededError(RPCError):  # type: ignore[no-redef]
        pass

ERROR_FA = {
    "PhoneCodeInvalidError": "کد واردشده اشتباه است.",
    "PhoneCodeExpiredError": "کد منقضی شده؛ دوباره «اتصال / دریافت کد» را بزن.",
    "PasswordHashInvalidError": "رمز دومرحله‌ای اشتباه است.",
    "ApiIdInvalidError": "API ID یا API HASH اشتباه است.",
    "PhoneNumberInvalidError": "شمارهٔ تلفن نامعتبر است (با + و کد کشور بنویس).",
    "PhoneNumberBannedError": "این شماره توسط تلگرام مسدود شده است.",
    "AuthKeyUnregisteredError": "نشست باطل شده؛ دوباره وارد شو.",
    "UserDeactivatedBanError": "این حساب توسط تلگرام غیرفعال/مسدود شده است.",
}


def describe_error(exc: BaseException) -> str:
    name = type(exc).__name__
    if name == "FloodWaitError":
        return f"تلگرام موقتاً درخواست‌ها را محدود کرده؛ {getattr(exc, 'seconds', '؟')} ثانیه صبر کن."
    return ERROR_FA.get(name) or str(exc) or name


def session_base(account_id: int):
    return SESSION_DIR / f"account_{account_id}"


def session_exists(account_id: int) -> bool:
    return session_base(account_id).with_suffix(".session").exists()


def display_name(user) -> str:
    parts = [getattr(user, "first_name", "") or "", getattr(user, "last_name", "") or ""]
    return " ".join(p for p in parts if p).strip() or getattr(user, "username", "") or str(user.id)


class TelegramBridge:
    """یک event loop مستقل؛ نتیجه‌ها از طریق `post` به رشتهٔ اصلی رابط برمی‌گردند (Tkinter ایمن)."""

    def __init__(self, post: Callable[[Callable[[], None]], None]):
        self.post = post
        self.loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name="TelegramLoop")
        self.thread.start()
        self._ready.wait(timeout=5)
        self.clients: dict[int, Any] = {}
        self.pending: dict[int, dict[str, str]] = {}   # حساب‌های منتظر کد ورود
        self.identity: dict[int, dict[str, Any]] = {}  # حساب‌های واردشده

    def _run(self):
        asyncio.set_event_loop(self.loop)
        self._ready.set()
        self.loop.run_forever()

    def submit(self, coro, callback: Callable[[Any, BaseException | None], None] | None = None):
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        if callback is not None:
            def done(fut):
                try:
                    result, error = fut.result(), None
                except BaseException as exc:  # noqa: BLE001 - به رابط گزارش می‌شود
                    result, error = None, exc
                self.post(lambda: callback(result, error))
            future.add_done_callback(done)
        return future

    # ------------------------------------------------------------ وضعیت‌ها
    def is_connected(self, account_id: int) -> bool:
        client = self.clients.get(account_id)
        return account_id in self.identity and client is not None and client.is_connected()

    def awaiting_code(self, account_id: int) -> bool:
        return account_id in self.pending

    # ------------------------------------------------------------ ورود
    def _new_client(self, acc: dict[str, Any]):
        if not TELETHON_OK:
            raise RuntimeError("کتابخانه Telethon نصب نیست. ابتدا requirements.txt را نصب کن.")
        # flood_sleep_threshold=0: Telethon هیچ FloodWait را بی‌صدا نخوابد؛ خطا برگردد تا ارسال متوقف شود.
        return TelegramClient(str(session_base(acc["id"])), int(acc["api_id"]), acc["api_hash"],
                              connection_retries=3, retry_delay=2, request_retries=0,
                              auto_reconnect=True, flood_sleep_threshold=0)

    async def _drop(self, account_id: int):
        client = self.clients.pop(account_id, None)
        self.identity.pop(account_id, None)
        self.pending.pop(account_id, None)
        if client is not None:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass

    def _set_identity(self, account_id: int, me) -> dict[str, Any]:
        info = {"state": "connected", "name": display_name(me), "id": int(me.id)}
        self.identity[account_id] = info
        self.pending.pop(account_id, None)
        return info

    async def connect_account(self, acc: dict[str, Any], send_code: bool = True) -> dict[str, Any]:
        aid = int(acc["id"])
        await self._drop(aid)
        client = self._new_client(acc)
        await client.connect()
        self.clients[aid] = client
        if await client.is_user_authorized():
            return self._set_identity(aid, await client.get_me())
        if not send_code:
            return {"state": "needs_login"}
        sent = await client.send_code_request(acc["phone"].strip())
        self.pending[aid] = {"phone": acc["phone"].strip(), "hash": sent.phone_code_hash}
        return {"state": "code_sent"}

    async def verify_code(self, account_id: int, code: str) -> dict[str, Any]:
        client, pend = self.clients.get(account_id), self.pending.get(account_id)
        if client is None or pend is None:
            raise RuntimeError("ابتدا «اتصال / دریافت کد» را بزن.")
        try:
            await client.sign_in(phone=pend["phone"], code=code.strip(), phone_code_hash=pend["hash"])
        except SessionPasswordNeededError:
            return {"state": "password_required"}
        return self._set_identity(account_id, await client.get_me())

    async def verify_password(self, account_id: int, password: str) -> dict[str, Any]:
        client = self.clients.get(account_id)
        if client is None:
            raise RuntimeError("ابتدا «اتصال / دریافت کد» را بزن.")
        await client.sign_in(password=password)
        return self._set_identity(account_id, await client.get_me())

    async def logout(self, account_id: int) -> bool:
        client = self.clients.get(account_id)
        try:
            if client is not None and client.is_connected():
                await client.log_out()
        finally:
            await self._drop(account_id)
        return True

    async def forget_account(self, account_id: int) -> bool:
        """قطع اتصال و حذف فایل نشست محلی (بدون خروج از حساب در سمت تلگرام)."""
        await self._drop(account_id)
        for suffix in (".session", ".session-journal"):
            session_base(account_id).with_suffix(suffix).unlink(missing_ok=True)
        return True

    async def shutdown(self):
        for aid in list(self.clients):
            await self._drop(aid)

    # ------------------------------------------------------------ مخاطبان
    @staticmethod
    def _eligible(user) -> bool:
        return (isinstance(user, User) and not user.bot and not user.deleted and not user.is_self
                and user.id != 777000 and user.access_hash is not None)

    async def fetch_people(self, account_id: int, include_contacts: bool = True,
                           include_dialogs: bool = True, dialogs_limit: int = 1000) -> list[dict[str, Any]]:
        client = self.clients.get(account_id)
        if client is None or account_id not in self.identity:
            raise RuntimeError("ابتدا حساب را متصل کن.")
        found: dict[int, tuple[Any, set[str]]] = {}
        if include_contacts:
            contacts = await client(GetContactsRequest(hash=0))
            for user in getattr(contacts, "users", []):
                if self._eligible(user):
                    found.setdefault(user.id, (user, set()))[1].add("مخاطب")
        if include_dialogs:
            async for dialog in client.iter_dialogs(limit=dialogs_limit):  # فقط گفتگوی خصوصی با کاربر
                user = getattr(dialog, "entity", None)
                if self._eligible(user):
                    found.setdefault(user.id, (user, set()))[1].add("گفتگوی قبلی")
        return [{"user_id": int(uid), "access_hash": int(user.access_hash), "name": display_name(user),
                 "username": getattr(user, "username", None) or "", "source": " + ".join(sorted(src))}
                for uid, (user, src) in found.items()]

    # ------------------------------------------------------------ ارسال
    async def prepare_forward(self, account_id: int, payload: dict[str, Any]):
        """پیام مبدأ را یک‌بار برای کل کمپین پیدا می‌کند (نه برای هر گیرنده)."""
        client = self.clients[account_id]
        entity = await client.get_input_entity(payload["source_chat"].strip())
        message = await client.get_messages(entity, ids=int(payload["source_message_id"]))
        if not message:
            raise ValueError("پیام مبدا پیدا نشد؛ آدرس گفتگو و شناسهٔ پیام را بررسی کن.")
        return message

    async def send_to(self, account_id: int, user_id: int, access_hash: int, kind: str,
                      payload: dict[str, Any], source_message=None):
        client = self.clients[account_id]
        peer = InputPeerUser(int(user_id), int(access_hash))
        if kind == "text":
            await client.send_message(peer, payload["text"])
        elif kind == "forward":
            await client.forward_messages(peer, source_message)
        else:
            raise ValueError("نوع پیام نامعتبر است.")
