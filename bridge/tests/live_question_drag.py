"""Real Win32 drag regression for the shared choice / fill / ask popup.

Launches only QuestionOverlay (no bridge RPC) and uses real system mouse input
to drag the popup, then clicks/typing through real controls after the move.
Run: .venv\\Scripts\\python.exe -X utf8 -m bridge.tests.live_question_drag
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
os.environ["QT_SCALE_FACTOR"] = "1"
os.environ["QT_SCREEN_SCALE_FACTORS"] = "1"

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from bridge import winapi  # noqa: E402
from bridge.overlays import QuestionOverlay  # noqa: E402


def pump(app: QApplication, seconds: float = 0.05) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def center_global(widget) -> tuple[int, int]:
    p = widget.mapToGlobal(widget.rect().center())
    return int(p.x()), int(p.y())


def physical_click(app: QApplication, x: int, y: int) -> None:
    winapi.set_cursor_pos(x, y)
    pump(app, 0.12)
    winapi.mouse_down("left")
    pump(app, 0.06)
    winapi.mouse_up("left")
    pump(app, 0.18)


def physical_drag(app: QApplication, start: tuple[int, int], dx: int, dy: int) -> None:
    x1, y1 = start
    winapi.set_cursor_pos(x1, y1)
    pump(app, 0.15)
    winapi.mouse_down("left")
    pump(app, 0.08)
    steps = 22
    for i in range(1, steps + 1):
        winapi.set_cursor_pos(x1 + dx * i // steps, y1 + dy * i // steps)
        pump(app, 0.018)
    pump(app, 0.08)
    winapi.mouse_up("left")
    pump(app, 0.25)


def main() -> int:
    winapi.enable_dpi_awareness()
    app = QApplication([])
    overlay = QuestionOverlay()
    options: list[str] = []
    fills: list[str] = []
    overlay.option_clicked.connect(options.append)
    overlay.fill_submitted.connect(fills.append)
    try:
        # ---------- 1. choice + reply popup ----------
        overlay.render_view({
            "id": "drag-choice",
            "phase": "choice",
            "mode": "choice",
            "title": "拖拽自检 · 选择弹窗",
            "tag": "可拖拽",
            "question": "按住顶部栏或卡片空白处拖动，再点“选项 A”。",
            "hint": "",
            "footer": "",
            "options": [
                {"id": "a", "label": "选项 A", "style": "primary"},
                {"id": "b", "label": "选项 B", "style": ""},
            ],
            "index": None,
            "total": None,
            "reply": {"placeholder": "输入框保持可点…", "button": "发送问题"},
        })
        pump(app, 0.35)
        overlay.move(860, 300)
        pump(app, 0.15)
        x0, y0 = overlay.pos().x(), overlay.pos().y()
        start = center_global(overlay.drag_hint)
        physical_drag(app, start, 230, -105)
        x1, y1 = overlay.pos().x(), overlay.pos().y()
        print(f"choice drag grip: ({x0},{y0}) -> ({x1},{y1}) [{start}]")
        assert (x1 - x0) >= 150 and (y1 - y0) <= -60, "drag via grip did not move popup in the expected direction"

        # Drag again from the question label area (labels are pass-through to card).
        start2 = center_global(overlay.question_label)
        physical_drag(app, start2, -170, 80)
        x2, y2 = overlay.pos().x(), overlay.pos().y()
        print(f"choice drag label: ({x1},{y1}) -> ({x2},{y2}) [{start2}]")
        assert (x2 - x1) <= -100 and (y2 - y1) >= 40, "drag via question label did not move popup in the expected direction"

        # After dragging, the buttons must still work with a real click.
        physical_click(app, *center_global(overlay._buttons[0]))
        pump(app, 0.2)
        print("choice clicked after drag:", options)
        assert options == ["a"], f"expected option a after drag, got {options}"

        # ---------- 2. fill popup ----------
        fills.clear()
        overlay.render_view({
            "id": "drag-fill",
            "phase": "understanding",
            "mode": "fill",
            "title": "拖拽自检 · 填空弹窗",
            "question": "填空：2 + 5 = ?",
            "hint": "输入一个数字",
            "footer": "",
            "options": [
                {"id": "repeat", "label": "再讲一遍", "style": ""},
                {"id": "pause", "label": "先停一下", "style": ""},
            ],
            "input": {"placeholder": "输入答案", "attempts": 0, "feedback": ""},
            "index": 1,
            "total": 1,
        })
        pump(app, 0.35)
        overlay.move(900, 320)
        pump(app, 0.15)
        fx0, fy0 = overlay.pos().x(), overlay.pos().y()
        # Drag fill popup by its title/question label area (shared draggable card).
        fstart = center_global(overlay.hint_label)
        physical_drag(app, fstart, 180, -90)
        fx1, fy1 = overlay.pos().x(), overlay.pos().y()
        print(f"fill drag: ({fx0},{fy0}) -> ({fx1},{fy1}) [{fstart}]")
        assert (fx1 - fx0) >= 120 and (fy1 - fy0) <= -60, "fill popup drag did not move in the expected direction"
        # Input and submit must still work after the move.
        physical_click(app, *center_global(overlay.fill_edit))
        pump(app, 0.15)
        winapi.type_text("7")
        pump(app, 0.15)
        physical_click(app, *center_global(overlay.submit_btn))
        pump(app, 0.25)
        print("fill submitted after drag:", fills)
        assert fills == ["7"], f"expected fill submission '7', got {fills}"

        print("PASS live_question_drag: choice/fill popup drag + controls still usable")
        return 0
    finally:
        overlay.hide()
        pump(app, 0.1)


if __name__ == "__main__":
    raise SystemExit(main())
