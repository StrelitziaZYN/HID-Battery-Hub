"""开发脚本共用：跑一小段 Qt 事件循环，等补间 / 定时器落定。"""
from __future__ import annotations

import time


def pump(app, ms: float = 400, interval: float = 0.01) -> None:
    """在 `ms` 毫秒内持续处理事件循环（截图 / 冒烟 / 导航检查 / 自检共用）。"""
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(interval)
