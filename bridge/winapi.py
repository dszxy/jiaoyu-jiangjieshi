# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Low-level Windows desktop helpers for 讲解师.

All coordinates exposed by this module are **physical screen pixels**. The
bridge process opts into per-monitor DPI awareness before Qt/UIA start and
forces Qt's scale factor to 1, so Win32, UI Automation, cursor coordinates,
and overlay painting all share one coordinate system.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import time
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    shcore = ctypes.WinDLL("shcore", use_last_error=True)
except OSError:
    shcore = None

ULONG_PTR = ctypes.c_size_t
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.SendInput.argtypes = [wt.UINT, ctypes.c_void_p, ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
user32.MapVirtualKeyW.restype = wt.UINT
user32.mouse_event.argtypes = [wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ULONG_PTR]
user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ULONG_PTR]
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = wt.HWND(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040

SW_HIDE = 0
SW_SHOW = 5
SW_RESTORE = 9

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

GCX_XVIRTUALSCREEN = 76
GCX_YVIRTUALSCREEN = 77
GCX_CXVIRTUALSCREEN = 78
GCX_CYVIRTUALSCREEN = 79
SPI_GETWORKAREA = 0x0030


def enable_dpi_awareness() -> str:
    """Opt the current process into per-monitor DPI awareness v2."""
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return "per-monitor-v2"
    except Exception:
        pass
    try:
        if shcore is not None:
            shcore.SetProcessDpiAwareness(2)
            return "per-monitor"
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
        return "system"
    except Exception:
        return "unknown"


def get_cursor_pos() -> tuple[int, int]:
    pt = wt.POINT()
    if not user32.GetCursorPos(ctypes.byref(pt)):
        raise OSError(f"GetCursorPos failed: {ctypes.get_last_error()}")
    return int(pt.x), int(pt.y)


def set_cursor_pos(x: int, y: int) -> bool:
    return bool(user32.SetCursorPos(int(round(x)), int(round(y))))


def virtual_screen_rect() -> tuple[int, int, int, int]:
    x = user32.GetSystemMetrics(GCX_XVIRTUALSCREEN)
    y = user32.GetSystemMetrics(GCX_YVIRTUALSCREEN)
    w = user32.GetSystemMetrics(GCX_CXVIRTUALSCREEN)
    h = user32.GetSystemMetrics(GCX_CYVIRTUALSCREEN)
    return int(x), int(y), int(w), int(h)


def primary_work_area() -> tuple[int, int, int, int]:
    rect = wt.RECT()
    if not user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return 0, 0, int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
    return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)


def screen_info() -> dict:
    vx, vy, vw, vh = virtual_screen_rect()
    wx1, wy1, wx2, wy2 = primary_work_area()
    return {
        "virtual": [vx, vy, vw, vh],
        "primary": [0, 0, int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))],
        "workArea": [wx1, wy1, wx2, wy2],
        "cursor": list(get_cursor_pos()),
        "coordinateSpace": "physical-screen-pixels",
    }


def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    rect = wt.RECT()
    if not hwnd or not user32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(rect)):
        return None
    return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)


def window_title(hwnd: int) -> str:
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(wt.HWND(hwnd))
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(wt.HWND(hwnd), buf, length + 1)
    return buf.value


def class_name(hwnd: int) -> str:
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(wt.HWND(hwnd), buf, 256)
    return buf.value


def window_pid(hwnd: int) -> int:
    pid = wt.DWORD()
    if not hwnd:
        return 0
    user32.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
    return int(pid.value)


def process_name(pid: int) -> str:
    if not pid:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return Path(buf.value).name
        return ""
    finally:
        kernel32.CloseHandle(handle)


def is_window(hwnd: int) -> bool:
    return bool(hwnd and user32.IsWindow(wt.HWND(hwnd)))


def is_window_visible(hwnd: int) -> bool:
    return bool(hwnd and user32.IsWindowVisible(wt.HWND(hwnd)))


def is_iconic(hwnd: int) -> bool:
    return bool(hwnd and user32.IsIconic(wt.HWND(hwnd)))


def get_foreground_window() -> int:
    return int(user32.GetForegroundWindow() or 0)


def root_window(hwnd: int) -> int:
    if not hwnd:
        return 0
    return int(user32.GetAncestor(wt.HWND(hwnd), 2) or hwnd)  # GA_ROOT


def root_window_at(x: int, y: int) -> int:
    hwnd = int(user32.WindowFromPoint(wt.POINT(int(x), int(y))) or 0)
    return root_window(hwnd) if hwnd else 0


def top_window_at(x: int, y: int, own_hwnds: set[int] | None = None) -> int:
    """Return the topmost visible non-click-through top-level window at a point.

    EnumWindows walks in Z order. We deliberately skip our own transparent
    overlay windows and WS_EX_TRANSPARENT helper windows so the cursor halo
    never hides the real target underneath it.
    """
    own = {int(h) for h in (own_hwnds or set()) if h}
    found: list[int] = []
    proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def _callback(hwnd, _lparam):
        h = int(hwnd)
        if h in own:
            return True
        if not user32.IsWindowVisible(wt.HWND(h)) or user32.IsIconic(wt.HWND(h)):
            return True
        try:
            ex = int(user32.GetWindowLongPtrW(wt.HWND(h), GWL_EXSTYLE))
        except Exception:
            ex = 0
        if ex & WS_EX_TRANSPARENT:
            return True
        rect = get_window_rect(h)
        if not rect:
            return True
        l, t, r, b = rect
        if r - l <= 0 or b - t <= 0:
            return True
        if l <= x < r and t <= y < b:
            found.append(h)
            return False
        return True

    cb = proto(_callback)
    user32.EnumWindows(cb, 0)
    return root_window(found[0]) if found else 0


def _is_dwm_cloaked(hwnd: int) -> bool:
    """True for DWM-cloaked windows (other virtual desktops, suspended UWP)."""
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
        cloaked = wt.DWORD(0)
        # DWMWA_CLOAKED = 14
        hr = dwmapi.DwmGetWindowAttribute(
            wt.HWND(hwnd), wt.DWORD(14), ctypes.byref(cloaked), ctypes.sizeof(cloaked)
        )
        return hr == 0 and cloaked.value != 0
    except Exception:
        return False


def window_is_fully_presented(hwnd: int, rect: list[int] | tuple[int, int, int, int] | None = None,
                              ignore_pids: set[int] | None = None) -> bool:
    """Return True only when the target window and its target rect are fully visible.

    Checks, in this order: the root window still exists, is visible and not
    minimized; the target rect lies inside the window's current rect and the
    virtual desktop; and no visible, non-transparent top-level window above the
    target in Z order overlaps that rect. Windows owned by ``ignore_pids``
    (the instructor's own overlays/cards) are ignored so they never make their
    own target look occluded. This function is read-only and side-effect free.
    """
    if not hwnd or not is_window(hwnd):
        return False
    root = root_window(hwnd)
    if not root or not is_window_visible(root) or is_iconic(root) or _is_dwm_cloaked(root):
        return False
    wrect = get_window_rect(root)
    if not wrect:
        return False
    l, t, r, b = (int(v) for v in (rect if rect is not None else wrect))
    if r <= l or b <= t:
        return False
    wl, wt_, wr, wb = wrect
    if l < wl or t < wt_ or r > wr or b > wb:
        return False
    vx, vy, vw, vh = virtual_screen_rect()
    if l < vx or t < vy or r > vx + vw or b > vy + vh:
        return False
    ignored = {int(p) for p in (ignore_pids or set()) if p is not None}
    own_pid = int(os.getpid())
    ignored.add(own_pid)
    covered = False
    seen_target = False
    proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def _callback(h, _lparam):
        nonlocal covered, seen_target
        h = int(h)
        if h == root:
            seen_target = True
            return False
        if not user32.IsWindowVisible(wt.HWND(h)) or user32.IsIconic(wt.HWND(h)):
            return True
        try:
            ex = int(user32.GetWindowLongPtrW(wt.HWND(h), GWL_EXSTYLE))
        except Exception:
            ex = 0
        if ex & WS_EX_TRANSPARENT:
            return True
        if _is_dwm_cloaked(h):
            return True
        try:
            pid = window_pid(h)
        except Exception:
            pid = 0
        if pid in ignored:
            return True
        other = get_window_rect(h)
        if not other:
            return True
        ol, ot, orr, ob = other
        if orr <= l or ol >= r or ob <= t or ot >= b:
            return True
        # A visible non-helper window above the target intersects its rect.
        covered = True
        return False

    user32.EnumWindows(proto(_callback), 0)
    return seen_target and not covered


def focus_window(hwnd: int, timeout: float = 0.6) -> bool:
    """Bring a top-level window to the foreground and verify the result."""
    if not is_window(hwnd):
        return False
    target = root_window(hwnd)
    if is_iconic(target):
        user32.ShowWindow(wt.HWND(target), SW_RESTORE)
        time.sleep(0.18)
    if get_foreground_window() == target:
        # Still re-assert top-of-stack without activation.
        user32.SetWindowPos(wt.HWND(target), HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        user32.SetWindowPos(wt.HWND(target), wt.HWND(-2), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        return True

    fg = get_foreground_window()
    fg_tid = user32.GetWindowThreadProcessId(wt.HWND(fg), None) if fg else 0
    cur_tid = kernel32.GetCurrentThreadId()
    attached = False
    try:
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        user32.ShowWindow(wt.HWND(target), SW_SHOW)
        user32.BringWindowToTop(wt.HWND(target))
        user32.SetForegroundWindow(wt.HWND(target))
        if get_foreground_window() != target and hasattr(user32, "SwitchToThisWindow"):
            user32.SwitchToThisWindow(wt.HWND(target), True)
    finally:
        if attached:
            user32.AttachThreadInput(cur_tid, fg_tid, False)

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if get_foreground_window() == target:
            return True
        time.sleep(0.04)
    return get_foreground_window() == target


def apply_overlay_style(hwnd: int, click_through: bool, no_activate: bool = True) -> None:
    """Make a Qt top-level widget a taskbar-free topmost overlay."""
    if not hwnd:
        return
    h = wt.HWND(int(hwnd))
    ex = int(user32.GetWindowLongPtrW(h, GWL_EXSTYLE))
    ex &= ~WS_EX_APPWINDOW
    ex |= WS_EX_TOOLWINDOW
    if no_activate:
        ex |= WS_EX_NOACTIVATE
    else:
        ex &= ~WS_EX_NOACTIVATE
    if click_through:
        ex |= WS_EX_TRANSPARENT
    else:
        ex &= ~WS_EX_TRANSPARENT
    user32.SetWindowLongPtrW(h, GWL_EXSTYLE, ex)
    user32.SetWindowPos(
        h,
        HWND_TOPMOST,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW,
    )


def set_click_through(hwnd: int, click_through: bool) -> None:
    if not hwnd:
        return
    h = wt.HWND(int(hwnd))
    ex = int(user32.GetWindowLongPtrW(h, GWL_EXSTYLE))
    if click_through:
        ex |= WS_EX_TRANSPARENT
    else:
        ex &= ~WS_EX_TRANSPARENT
    user32.SetWindowLongPtrW(h, GWL_EXSTYLE, ex)


# ---------------------------------------------------------------------------
# Mouse and keyboard input
# ---------------------------------------------------------------------------

MOUSE_FLAGS = {
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}


def mouse_click(button: str = "left", count: int = 1, interval: float = 0.07) -> None:
    flags = MOUSE_FLAGS.get(button)
    if flags is None:
        raise ValueError(f"unsupported mouse button: {button}")
    down, up = flags
    for i in range(max(1, int(count))):
        user32.mouse_event(down, 0, 0, 0, 0)
        time.sleep(0.035)
        user32.mouse_event(up, 0, 0, 0, 0)
        if i + 1 < count:
            time.sleep(interval)


def mouse_scroll(notches: int) -> None:
    # One wheel notch is WHEEL_DELTA = 120; positive scrolls away/up.
    steps = int(notches)
    user32.mouse_event(0x0800, 0, 0, ctypes.c_ulong(steps * 120).value, 0)


def mouse_down(button: str = "left") -> None:
    flags = MOUSE_FLAGS.get(button)
    if flags is None:
        raise ValueError(f"unsupported mouse button: {button}")
    user32.mouse_event(flags[0], 0, 0, 0, 0)


def mouse_up(button: str = "left") -> None:
    flags = MOUSE_FLAGS.get(button)
    if flags is None:
        raise ValueError(f"unsupported mouse button: {button}")
    user32.mouse_event(flags[1], 0, 0, 0, 0)


def move_cursor_smooth(
    target_x: int,
    target_y: int,
    duration_ms: int = 520,
    tolerance: float = 0.8,
    abort_check=None,
    cancel_event=None,
) -> tuple[int, int]:
    """Animate the real cursor along an ease-out path.

    We never fake the pointer: every frame calls SetCursorPos, and callers
    verify GetCursorPos afterwards. Returns the last observed cursor position.
    """
    sx, sy = get_cursor_pos()
    tx, ty = int(round(target_x)), int(round(target_y))
    dist = ((tx - sx) ** 2 + (ty - sy) ** 2) ** 0.5
    if dist < tolerance:
        set_cursor_pos(tx, ty)
        return get_cursor_pos()
    duration = max(0.09, min(float(duration_ms) / 1000.0, 2.5))
    # Short moves feel better with a minimum travel time; long moves are capped.
    duration = max(duration, min(0.18 + dist * 0.00035, 0.8))
    t0 = time.monotonic()
    while True:
        if cancel_event is not None and cancel_event.is_set():
            break
        if abort_check is not None:
            abort_check()
        now = time.monotonic()
        u = min(1.0, (now - t0) / duration)
        k = 1.0 - (1.0 - u) ** 3  # easeOutCubic
        nx = int(round(sx + (tx - sx) * k))
        ny = int(round(sy + (ty - sy) * k))
        set_cursor_pos(nx, ny)
        if u >= 1.0:
            break
        time.sleep(0.012)
    # Land exactly and let Windows/target process the final position.
    set_cursor_pos(tx, ty)
    time.sleep(0.06)
    return get_cursor_pos()


# --- Keyboard --------------------------------------------------------------

VK = {
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09,
    "space": 0x20, "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "capslock": 0x14, "printscreen": 0x2C, "pause": 0x13, "apps": 0x5D,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75,
    "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
    ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF, "`": 0xC0,
    "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}
for _c in range(ord("A"), ord("Z") + 1):
    VK[chr(_c).lower()] = _c
for _c in range(ord("0"), ord("9") + 1):
    VK[chr(_c)] = _c

EXTENDED_VKS = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0x5B, 0x5D, 0x2C}


def _vk_for(key: str) -> int:
    k = str(key).strip()
    if k.lower() in VK:
        return VK[k.lower()]
    if len(k) == 1 and k.isascii():
        return ord(k.upper())
    raise ValueError(f"unsupported key: {key!r}")


def key_down(key: str) -> None:
    vk = _vk_for(key)
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = 0x0001 if vk in EXTENDED_VKS else 0
    user32.keybd_event(vk, scan, flags, 0)


def key_up(key: str) -> None:
    vk = _vk_for(key)
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = (0x0001 if vk in EXTENDED_VKS else 0) | 0x0002
    user32.keybd_event(vk, scan, flags, 0)


def press_key(key: str) -> None:
    key_down(key)
    time.sleep(0.035)
    key_up(key)


def hotkey(keys: list[str] | tuple[str, ...] | str) -> list[str]:
    if isinstance(keys, str):
        parts = [p.strip() for p in keys.replace("-", "+").split("+") if p.strip()]
    else:
        parts = []
        for item in keys:
            s = str(item)
            parts.extend(p.strip() for p in s.split("+") if p.strip())
    if not parts:
        raise ValueError("keys must not be empty")
    pressed: list[str] = []
    try:
        for k in parts:
            key_down(k)
            pressed.append(k)
            time.sleep(0.035)
        for k in reversed(pressed):
            key_up(k)
            time.sleep(0.02)
    finally:
        # Release anything still logically held if a middle key was invalid.
        for k in reversed(pressed):
            try:
                key_up(k)
            except Exception:
                pass
    return parts


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
        ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("union", _INPUTUNION)]


def _send_unicode_unit(unit: int) -> None:
    inputs = (_INPUT * 2)()
    for i, flags in enumerate((0x0004, 0x0004 | 0x0002)):  # KEYEVENTF_UNICODE, +KEYUP
        inp = inputs[i]
        inp.type = 1  # INPUT_KEYBOARD
        inp.union.ki = _KEYBDINPUT(0, unit, flags, 0, 0)
    sent = user32.SendInput(2, inputs, ctypes.sizeof(_INPUT))
    if sent != 2:
        raise OSError(f"SendInput unicode failed: {ctypes.get_last_error()}")


def type_text(text: str) -> None:
    """Type arbitrary Unicode text via KEYEVENTF_UNICODE (no clipboard side effects)."""
    data = str(text).encode("utf-16-le")
    i = 0
    while i + 1 < len(data):
        unit = int.from_bytes(data[i:i + 2], "little")
        i += 2
        if unit == 0x000A:  # \n
            press_key("enter")
        elif unit == 0x000D:  # \r
            if i + 1 < len(data) and int.from_bytes(data[i:i + 2], "little") == 0x000A:
                i += 2
            press_key("enter")
        elif unit == 0x0009:
            press_key("tab")
        else:
            _send_unicode_unit(unit)
            time.sleep(0.012)
