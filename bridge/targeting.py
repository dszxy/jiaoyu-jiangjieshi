# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Resolve real windows and UI Automation controls into screen rectangles.

UI Automation is only called from the bridge worker thread. `init_uia` and
`uninit_uia` must bracket that thread's lifetime.
"""
from __future__ import annotations

import time
from typing import Any

from . import winapi

try:
    import uiautomation as auto
except Exception:  # pragma: no cover - import error is surfaced by the bridge
    auto = None


ROLE_TYPES = {
    "button": "ButtonControl",
    "checkbox": "CheckBoxControl",
    "check": "CheckBoxControl",
    "combobox": "ComboBoxControl",
    "combo": "ComboBoxControl",
    "edit": "EditControl",
    "input": "EditControl",
    "document": "DocumentControl",
    "menuitem": "MenuItemControl",
    "menu": "MenuControl",
    "listitem": "ListItemControl",
    "list": "ListControl",
    "tab": "TabItemControl",
    "text": "TextControl",
    "hyperlink": "HyperlinkControl",
    "link": "HyperlinkControl",
    "radio": "RadioButtonControl",
    "slider": "SliderControl",
    "window": "WindowControl",
    "pane": "PaneControl",
    "any": None,
}

SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "SysListView32", "Button"}


class TargetError(Exception):
    def __init__(self, code: str, message: str, data: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data or {}


def init_uia() -> None:
    if auto is None:
        raise TargetError("UIA_UNAVAILABLE", "Python package uiautomation is not installed in the bridge venv.")
    auto.SetGlobalSearchTimeout(2.0)
    try:
        auto.InitializeUIAutomationInCurrentThread()
    except Exception:
        pass


def uninit_uia() -> None:
    if auto is None:
        return
    try:
        auto.UninitializeUIAutomationInCurrentThread()
    except Exception:
        pass


def _rect_of(ctrl) -> tuple[int, int, int, int] | None:
    try:
        r = ctrl.BoundingRectangle
        left, top, right, bottom = int(r.left), int(r.top), int(r.right), int(r.bottom)
    except Exception:
        return None
    if right <= left or bottom <= top:
        return None
    return left, top, right, bottom


def _window_info(ctrl, hwnd: int | None = None) -> dict:
    hwnd = int(hwnd if hwnd is not None else (ctrl.NativeWindowHandle or 0))
    pid = int(getattr(ctrl, "ProcessId", 0) or winapi.window_pid(hwnd))
    rect = _rect_of(ctrl)
    if rect is None:
        rect = winapi.get_window_rect(hwnd)
    return {
        "hwnd": hwnd,
        "title": str(getattr(ctrl, "Name", "") or winapi.window_title(hwnd)).strip(),
        "pid": pid,
        "process": winapi.process_name(pid),
        "className": str(getattr(ctrl, "ClassName", "") or winapi.class_name(hwnd)),
        "rect": list(rect) if rect else None,
        "visible": winapi.is_window_visible(hwnd),
        "minimized": winapi.is_iconic(hwnd),
        "foreground": winapi.get_foreground_window() == winapi.root_window(hwnd),
    }


def _visible_window_controls() -> list[tuple[int, Any]]:
    if auto is None:
        raise TargetError("UIA_UNAVAILABLE", "Python package uiautomation is not installed.")
    root = auto.GetRootControl()
    result: list[tuple[int, Any]] = []
    seen: set[int] = set()
    try:
        children = root.GetChildren()
    except Exception as exc:
        raise TargetError("UIA_ERROR", f"无法枚举桌面窗口: {exc}") from exc
    for ctrl in children:
        try:
            hwnd = int(ctrl.NativeWindowHandle or 0)
            if not hwnd or hwnd in seen or not winapi.is_window_visible(hwnd) or winapi.is_iconic(hwnd):
                continue
            if not (ctrl.Name or "").strip():
                continue
            rect = _rect_of(ctrl) or winapi.get_window_rect(hwnd)
            if not rect or (rect[2] - rect[0]) < 80 or (rect[3] - rect[1]) < 50:
                continue
            if (ctrl.ClassName or "") in SKIP_CLASSES:
                continue
            seen.add(hwnd)
            result.append((hwnd, ctrl))
        except Exception:
            continue
    return result


def list_windows(query: str | None = None, process: str | None = None, limit: int = 40) -> list[dict]:
    q = (query or "").strip().casefold()
    p = (process or "").strip().casefold()
    windows = []
    for hwnd, ctrl in _visible_window_controls():
        info = _window_info(ctrl, hwnd)
        if q and q not in info["title"].casefold() and q not in info["process"].casefold():
            continue
        if p and p not in info["process"].casefold():
            continue
        windows.append(info)
        if len(windows) >= max(1, int(limit)):
            break
    return windows


def _choose_window(spec: dict, prefer_hwnd: int | None = None) -> tuple[int, Any, dict]:
    query = str(spec.get("window") or "").strip()
    process = str(spec.get("process") or "").strip()
    if not query and not process:
        # No explicit window: target the current foreground window.
        fg = winapi.get_foreground_window()
        if fg:
            try:
                ctrl = auto.ControlFromHandle(fg)
                if ctrl is not None:
                    return winapi.root_window(fg), ctrl, _window_info(ctrl, winapi.root_window(fg))
            except Exception:
                pass
        raise TargetError("NO_FOREGROUND_WINDOW", "未指定 window/process，且当前没有前台窗口。")

    q, p = query.casefold(), process.casefold()
    exact, partial, proc_matches = [], [], []
    for hwnd, ctrl in _visible_window_controls():
        info = _window_info(ctrl, hwnd)
        title_cf, proc_cf = info["title"].casefold(), info["process"].casefold()
        if p and p not in proc_cf:
            continue
        if q:
            if title_cf == q:
                exact.append((hwnd, ctrl, info))
            elif q in title_cf:
                partial.append((hwnd, ctrl, info))
            elif not p and q in proc_cf:
                proc_matches.append((hwnd, ctrl, info))
        else:
            proc_matches.append((hwnd, ctrl, info))
    candidates = exact or partial or proc_matches
    if prefer_hwnd:
        for cand in candidates:
            if int(cand[0]) == int(prefer_hwnd):
                return cand
    if not candidates:
        raise TargetError(
            "TARGET_WINDOW_NOT_FOUND",
            f"找不到匹配窗口（window={query!r}, process={process!r}）。先用 teacher_control action=list_windows 查看当前可见窗口标题。",
            {"window": query, "process": process},
        )
    return candidates[0]


def _find_control(win_ctrl, name: str, role: str | None, index: int = 0, max_nodes: int = 2600, timeout: float = 6.0) -> tuple[Any, dict]:
    wanted = (name or "").strip().casefold()
    if not wanted:
        raise TargetError("CONTROL_NAME_REQUIRED", "target.control 不能为空。")
    role_key = (role or "any").strip().lower()
    if role_key not in ROLE_TYPES:
        raise TargetError("BAD_ROLE", f"不支持的 role={role!r}; 可用: {', '.join(sorted(ROLE_TYPES))}")
    wanted_type = ROLE_TYPES[role_key]
    queue: list[tuple[Any, int]] = [(win_ctrl, 0)]
    exact: list[tuple[Any, dict]] = []
    partial: list[tuple[Any, dict]] = []
    visited = 0
    deadline = time.monotonic() + timeout
    truncated = False
    while queue:
        if visited >= max_nodes or time.monotonic() > deadline:
            truncated = True
            break
        ctrl, depth = queue.pop(0)
        visited += 1
        if ctrl is not win_ctrl:
            try:
                nm = str(ctrl.Name or "").strip()
                ct = str(ctrl.ControlTypeName or "")
                if nm and (wanted_type is None or ct == wanted_type):
                    rect = _rect_of(ctrl)
                    if rect:
                        item = {
                            "name": nm,
                            "role": ct,
                            "rect": list(rect),
                            "enabled": bool(ctrl.IsEnabled),
                            "hwnd": int(ctrl.NativeWindowHandle or 0),
                            "depth": depth,
                        }
                        cf = nm.casefold()
                        if cf == wanted:
                            exact.append((ctrl, item))
                        elif wanted in cf:
                            partial.append((ctrl, item))
            except Exception:
                pass
        if depth < 9:
            try:
                for child in ctrl.GetChildren():
                    queue.append((child, depth + 1))
            except Exception:
                pass
    matches = exact or partial
    if not matches:
        raise TargetError(
            "TARGET_CONTROL_NOT_FOUND",
            f"窗口中找不到控件 {name!r}（role={role or 'any'}）。先用 teacher_control action=inspect_window 查看可访问控件名。",
            {"control": name, "role": role_key, "visited": visited, "truncated": truncated},
        )
    enabled = [m for m in matches if m[1]["enabled"]]
    if enabled:
        matches = enabled
    idx = max(0, int(index or 0))
    if idx >= len(matches):
        raise TargetError(
            "TARGET_CONTROL_INDEX_OUT_OF_RANGE",
            f"控件 {name!r} 只有 {len(matches)} 个可见匹配，index={idx} 越界。",
            {"control": name, "role": role_key, "candidates": len(matches)},
        )
    ctrl, info = matches[idx]
    info = dict(info)
    info["candidates"] = len(matches)
    info["match"] = "exact" if exact else "partial"
    info["searchVisited"] = visited
    return ctrl, info


def resolve_target(spec: dict | None, prefer_hwnd: int | None = None) -> dict:
    """Resolve a target spec to a physical-pixel rectangle and center point."""
    if auto is None:
        raise TargetError("UIA_UNAVAILABLE", "Python package uiautomation is not installed.")
    spec = spec or {}
    hwnd, win_ctrl, win_info = _choose_window(spec, prefer_hwnd=prefer_hwnd)
    root_hwnd = winapi.root_window(win_info["hwnd"])
    win_info["hwnd"] = root_hwnd
    control_name = str(spec.get("control") or "").strip()
    control_info = None
    point_override = None
    if control_name:
        ctrl, control_info = _find_control(
            win_ctrl,
            control_name,
            spec.get("role"),
            index=int(spec.get("index") or 0),
        )
        rect = tuple(control_info["rect"])
        label = control_info["name"]
        kind = "control"
    else:
        rect = tuple(win_info["rect"] or winapi.get_window_rect(root_hwnd) or (0, 0, 0, 0))
        label = win_info["title"]
        kind = "window"
        if spec.get("relativeX") is not None or spec.get("relativeY") is not None:
            try:
                rx = max(0.0, min(1.0, float(spec.get("relativeX", 0.5))))
                ry = max(0.0, min(1.0, float(spec.get("relativeY", 0.5))))
            except Exception as exc:
                raise TargetError("BAD_RELATIVE", "relativeX/relativeY 必须是 0 到 1 之间的数字。") from exc
            wl, wt, wr, wb = [int(v) for v in rect]
            point_override = [int(round(wl + (wr - wl) * rx)), int(round(wt + (wb - wt) * ry))]
            label = f"{label} · 窗口内 ({rx:.2f}, {ry:.2f})"
            kind = "window-relative"
    l, t, r, b = [int(v) for v in rect]
    if r <= l or b <= t:
        raise TargetError("TARGET_RECT_EMPTY", f"目标 {label!r} 的矩形为空: {rect}")
    point = point_override if point_override is not None else [(l + r) // 2, (t + b) // 2]
    vx, vy, vw, vh = winapi.virtual_screen_rect()
    if not (vx <= point[0] < vx + vw and vy <= point[1] < vy + vh):
        raise TargetError("TARGET_OFFSCREEN", f"目标 {label!r} 的中心 {point} 不在可见桌面上。")
    return {
        "kind": kind,
        "window": win_info,
        "control": control_info,
        "rect": [l, t, r, b],
        "point": point,
        "label": label,
        "spec": {
            "window": spec.get("window", ""),
            "process": spec.get("process", ""),
            "control": control_name,
            "role": spec.get("role") or "any",
            "index": int(spec.get("index") or 0),
            "relativeX": spec.get("relativeX"),
            "relativeY": spec.get("relativeY"),
        },
        "precision": "control" if control_name else ("window-relative" if kind == "window-relative" else "window"),
        "_win_ctrl": win_ctrl,
    }


def inspect_window(spec: dict, max_controls: int = 80) -> dict:
    if auto is None:
        raise TargetError("UIA_UNAVAILABLE", "Python package uiautomation is not installed.")
    hwnd, win_ctrl, info = _choose_window(spec or {})
    info["hwnd"] = winapi.root_window(info["hwnd"])
    controls = []
    queue: list[tuple[Any, int]] = [(win_ctrl, 0)]
    visited = 0
    deadline = time.monotonic() + 5.0
    while queue and len(controls) < max_controls and visited < 2600 and time.monotonic() < deadline:
        ctrl, depth = queue.pop(0)
        visited += 1
        if ctrl is not win_ctrl:
            try:
                nm = str(ctrl.Name or "").strip()
                rect = _rect_of(ctrl)
                if nm and rect:
                    controls.append({
                        "name": nm[:80],
                        "role": str(ctrl.ControlTypeName or ""),
                        "rect": list(rect),
                        "enabled": bool(ctrl.IsEnabled),
                    })
            except Exception:
                pass
        if depth < 6:
            try:
                for child in ctrl.GetChildren():
                    queue.append((child, depth + 1))
            except Exception:
                pass
    return {"window": info, "controls": controls, "truncated": bool(queue), "visited": visited}
