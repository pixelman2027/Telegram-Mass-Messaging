# -*- coding: utf-8 -*-
"""انتقال امن کارها از رشته‌های پس‌زمینه به رشتهٔ اصلی Tkinter.

Tkinter thread-safe نیست؛ فراخوانی root.after از رشتهٔ دیگر (مثل نسخهٔ قبلی) می‌تواند خطای تصادفی بدهد.
اینجا رشته‌های دیگر فقط داخل صف می‌گذارند و رشتهٔ اصلی صف را می‌خواند."""
from __future__ import annotations

import queue
import traceback
import tkinter as tk
from typing import Callable


class UiDispatcher:
    def __init__(self, root: tk.Tk, interval_ms: int = 100):
        self.root, self.interval = root, interval_ms
        self.q: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self._pump()

    def post(self, fn: Callable[[], None]):
        self.q.put(fn)

    def _pump(self):
        try:
            while True:
                fn = self.q.get_nowait()
                try:
                    fn()
                except Exception:  # noqa: BLE001 - یک خطا نباید حلقه را بکُشد
                    traceback.print_exc()
        except queue.Empty:
            pass
        try:
            self.root.after(self.interval, self._pump)
        except tk.TclError:
            pass
