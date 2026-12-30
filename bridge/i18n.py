# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Tiny runtime language selector for the instructor UI.

`language` in plugin config can be ``auto`` / ``zh`` / ``en``. ``auto`` follows
the Windows UI language (Chinese -> zh, everything else -> en). The language
can be switched live through the RPC method ``language.set``.
"""
from __future__ import annotations

import ctypes
import locale
import threading

_LOCK = threading.RLock()
_MODE = "zh"
_RESOLVED = "zh"

_STATUS_EN = {
    "待命中": "Standing by",
    "正在讲解": "Explaining",
    "等待你的选择": "Waiting for your choice",
    "等待你的环境选择": "Waiting for environment choice",
    "已暂停": "Paused",
    "确认已关闭": "Check-in closed",
    "已结束": "Finished",
    "已结束（用户关闭）": "Ended (closed by you)",
    "目标定位失败": "Target not found",
    "目标已标出 · 等待讲解": "Target marked · ready to explain",
    "对齐失败 · 未执行点击": "Alignment failed · not clicked",
    "已对齐": "Aligned",
    "已对齐并点击": "Aligned and clicked",
    "等待你的回答": "Waiting for your answer",
    "填空正确 · 可以继续": "Correct · ready to continue",
    "环境就绪 · 开始实操": "Environment ready · start hands-on",
    "先看检测结果": "Reviewing environment check",
    "准备搭建环境": "Preparing environment",
    "教学下载配置环境": "Teaching download & setup",
    "先看环境要求": "Reviewing environment requirements",
    "暂不搭建 · 理论继续": "Theory only · environment untouched",
    "环境搭建暂缓": "Environment setup deferred",
    "学习者还有问题": "Learner has a follow-up question",
    "已收到选择": "Choice received",
    "已确认 · 可以继续": "Confirmed · ready to continue",
    "学习者要求再讲一遍": "Learner asked to repeat",
    "学习者还有疑问": "Learner has a question",
}


def _system_language() -> str:
    try:
        lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        if (lang_id & 0x3FF) == 0x04:
            return "zh"
        return "en"
    except Exception:
        pass
    try:
        loc = (locale.getlocale()[0] or "").lower()
        return "zh" if loc.startswith("zh") else "en"
    except Exception:
        return "en"


def set_language(mode: str | None) -> str:
    """Set mode (auto/zh/en); return the resolved language code."""
    global _MODE, _RESOLVED
    raw = str(mode or "auto").strip().lower()
    if raw in {"中文", "chinese", "zh-cn", "zh_cn"}:
        raw = "zh"
    elif raw in {"english", "en-us", "en_us"}:
        raw = "en"
    if raw not in {"auto", "zh", "en"}:
        raw = "auto"
    with _LOCK:
        _MODE = raw
        _RESOLVED = _system_language() if raw == "auto" else raw
        return _RESOLVED


def get_mode() -> str:
    return _MODE


def get_language() -> str:
    return _RESOLVED


def is_english() -> bool:
    return _RESOLVED == "en"


def tr(zh: str, en: str) -> str:
    """Pick the string for the active language."""
    return en if _RESOLVED == "en" else zh


def localize_status(status: str | None) -> str:
    raw = str(status or "")
    if not is_english():
        return raw
    return _STATUS_EN.get(raw, raw)


def localize_title(title: str | None) -> str:
    raw = str(title or "")
    if is_english() and raw in {"讲解师课堂", "讲解师", ""}:
        return "Live instructor class"
    if not is_english() and raw in {"Live instructor class", "Live instructor"}:
        return "讲解师课堂"
    return raw


def state() -> dict:
    return {"mode": _MODE, "resolved": _RESOLVED}
