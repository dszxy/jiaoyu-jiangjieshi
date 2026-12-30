# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Always-on-top teacher overlays: lyrics bubble, question card, cursor & target."""
from __future__ import annotations

import math
import os
import time

from PySide6.QtCore import QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from . import i18n, winapi

# Palette (standalone desktop overlay, intentionally independent of host theme).
BG_TOP = QColor(12, 18, 36, 244)
BG_BOTTOM = QColor(9, 14, 29, 244)
BORDER = QColor(120, 156, 210, 64)
TEXT_PRIMARY = QColor(242, 247, 255)
TEXT_BASE = QColor(156, 171, 196, 235)
TEXT_MUTED = QColor(132, 150, 180)
TEAL = QColor(86, 224, 197)
BLUE = QColor(74, 169, 245)
AMBER = QColor(255, 186, 96)
RED = QColor(255, 103, 122)
GREEN = QColor(104, 230, 162)
DARK = QColor(7, 18, 30)

LYRIC_WIDTH = 1240
LYRIC_HEIGHT = 292

_FONT_FAMILIES: list[str] | None = None


def _font_families() -> list[str]:
    global _FONT_FAMILIES
    if _FONT_FAMILIES is None:
        try:
            _FONT_FAMILIES = list(QFontDatabase.families())
        except Exception:
            _FONT_FAMILIES = []
    return _FONT_FAMILIES


def ui_font(pixel_size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    available = _font_families()
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Arial"):
        if name in available or not available:
            f = QFont(name)
            break
    else:
        f = QFont()
    f.setPixelSize(int(pixel_size))
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def tone_color(tone: str) -> QColor:
    return {
        "idle": TEAL,
        "normal": TEAL,
        "asking": BLUE,
        "warning": AMBER,
        "error": RED,
        "success": GREEN,
        "mismatch": RED,
        "moving": AMBER,
        "aligned": TEAL,
    }.get(tone, TEAL)


def _topmost_tool_flags(click_through: bool = False, accept_focus: bool = False) -> Qt.WindowType:
    # Use a real top-level Window (not Qt.Tool): Qt may auto-hide/deactivate Tool
    # windows when the user switches to another application, which made the
    # classroom popup vanish behind the new foreground window. The Win32
    # WS_EX_TOOLWINDOW style (applied in showEvent) still keeps it out of the
    # taskbar while the Qt window type remains a normal top-level window.
    flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Window
    if not accept_focus:
        flags |= Qt.WindowType.WindowDoesNotAcceptFocus
    if click_through:
        flags |= Qt.WindowType.WindowTransparentForInput
    return flags


def _make_translucent(widget: QWidget, click_through: bool = False) -> None:
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    widget.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    if click_through:
        widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)


def _paint_card(painter: QPainter, rect: QRectF, radius: float, accent: QColor, border_width: float = 1.3, shadow: bool = True) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    if shadow:
        # Layered soft shadow stays inside the widget's reserved margins.
        for i in range(10, 0, -1):
            alpha = int(30 * (1.0 - i / 11.0) ** 2)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(rect.adjusted(-i * 1.2, -i * 0.3 + 3, i * 1.2, i * 1.1 + 3), radius + i * 0.6, radius + i * 0.6)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, BG_TOP)
    grad.setColorAt(1.0, BG_BOTTOM)
    painter.setBrush(grad)
    painter.drawRoundedRect(rect, radius, radius)
    # Accent hairline near the top edge for a lyric-player feel.
    glow = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
    glow.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
    glow.setColorAt(0.18, QColor(accent.red(), accent.green(), accent.blue(), 185))
    glow.setColorAt(0.58, QColor(accent.red(), accent.green(), accent.blue(), 110))
    glow.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
    pen = QPen(QColor(accent.red(), accent.green(), accent.blue(), 150), 1.8)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), radius - 0.8, radius - 0.8)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glow)
    painter.drawRoundedRect(QRectF(rect.left() + 26, rect.top() + 0.5, max(10.0, rect.width() - 52), 2.2), 1.1, 1.1)


def _draw_tracked_text(painter: QPainter, x: float, baseline: float, text: str, font: QFont, color: QColor) -> float:
    painter.setFont(font)
    fm = QFontMetricsF(font)
    cx = x
    for ch in text:
        painter.setPen(color)
        painter.drawText(QPointF(cx, baseline), ch)
        cx += fm.horizontalAdvance(ch) + 0.35
    return cx - x


def _tracked_width(text: str, font: QFont) -> float:
    fm = QFontMetricsF(font)
    return sum(fm.horizontalAdvance(ch) + 0.35 for ch in text)


def _wrap_flags():
    return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap


def _fit_wrapped(text: str, max_width: float, max_height: float, sizes: list[int], weight: QFont.Weight) -> tuple[QFont, str]:
    """Pick the largest font size that fits the explanation block, then elide."""
    text = str(text or "").strip()
    flags = _wrap_flags()
    for size in sizes:
        font = ui_font(size, weight)
        fm = QFontMetricsF(font)
        bounds = fm.boundingRect(QRectF(0, 0, max_width, 10000), flags, text)
        if bounds.height() <= max_height:
            return font, text
    font = ui_font(sizes[-1], weight)
    fm = QFontMetricsF(font)
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        candidate = text[:mid].rstrip() + "…"
        bounds = fm.boundingRect(QRectF(0, 0, max_width, 10000), flags, candidate)
        if bounds.height() <= max_height:
            lo = mid
        else:
            hi = mid - 1
    return font, (text[:lo].rstrip() + "…") if lo < len(text) else text


class LyricsOverlay(QWidget):
    """NetEase-style floating lyric caption with karaoke progress."""

    def __init__(self, on_close=None):
        super().__init__(None, _topmost_tool_flags(False))
        _make_translucent(self, False)
        self.setObjectName("jiangjieshiLyrics")
        self._on_close = on_close
        self._click_through = False
        self._styled = False
        self._drag_origin: QPoint | None = None
        self._close_rect = QRectF()
        self._state: dict = {
            "seq": 0,
            "title": i18n.tr("老师模式 · 边操作边确认", "Teacher mode · explain, act, confirm"),
            "text": i18n.tr("讲解师已就位，等你开始讲解。", "The instructor is ready when you are."),
            "detail": i18n.tr(
                "我会把每一步“具体怎么做”详细写在悬浮讲解卡里，用真实鼠标指向对应位置，并在每步后先确认你是否听懂。",
                "I’ll explain exactly how to do each step in this floating card, point the real cursor at the right spot, and check in with you after every step.",
            ),
            "nextText": i18n.tr("完成后先确认：这一步听懂了吗？", "After each step: did that make sense?"),
            "index": None,
            "total": None,
            "status": "待命中",
            "tone": "idle",
            "holdMs": 0,
            "paused": False,
        }
        self._progress = 1.0
        self._last_tick = time.monotonic()
        self._pulse = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._opacity_anim: QPropertyAnimation | None = None

        self.setFixedSize(LYRIC_WIDTH, LYRIC_HEIGHT)
        self._reposition()

    # ---- positioning & lifecycle ----------------------------------------
    def _reposition(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        w = min(LYRIC_WIDTH, max(640, avail.width() - 120))
        if w != self.width():
            self.setFixedWidth(w)
        x = avail.x() + (avail.width() - w) // 2
        y = avail.y() + avail.height() - self.height() - 26
        self.move(int(x), int(max(avail.y() + 20, y)))

    def _fade_in(self) -> None:
        try:
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(180)
            anim.setStartValue(0.35)
            anim.setEndValue(1.0)
            anim.start()
            self._opacity_anim = anim
        except Exception:
            self.setWindowOpacity(1.0)

    def show_welcome(self) -> None:
        self.apply_state({
            "seq": 0,
            "title": i18n.tr("老师模式 · 边操作边确认", "Teacher mode · explain, act, confirm"),
            "text": i18n.tr("讲解师已就位，等你开始讲解。", "The instructor is ready when you are."),
            "detail": i18n.tr(
                "我会把每一步“具体怎么做”详细写在悬浮讲解卡里，用真实鼠标指向对应位置，并在每步后先确认你是否听懂。",
                "I’ll explain exactly how to do each step in this floating card, point the real cursor at the right spot, and check in with you after every step.",
            ),
            "nextText": i18n.tr("完成后先确认：这一步听懂了吗？", "After each step: did that make sense?"),
            "status": "待命中",
            "tone": "idle",
            "holdMs": 0,
            "index": None,
            "total": None,
            "paused": False,
        })
        self._reposition()
        self.show()
        self.raise_()
        self._fade_in()

    def apply_state(self, state: dict) -> None:
        previous = self._state or {}
        new_state = dict(previous)
        new_state.update(state or {})
        changed_line = (
            new_state.get("seq") != previous.get("seq")
            or new_state.get("text") != previous.get("text")
            or new_state.get("title") != previous.get("title")
        )
        was_paused = bool(previous.get("paused", False))
        now_paused = bool(new_state.get("paused", False))
        hold = float(new_state.get("holdMs") or 0)
        if changed_line:
            self._progress = 0.0 if hold > 0 else 1.0
            self._last_tick = time.monotonic()
        elif was_paused and not now_paused:
            # Resume from the frozen value.
            self._last_tick = time.monotonic()
        self._state = new_state
        self._timer.start()
        self.update()

    def set_click_through(self, value: bool) -> None:
        self._click_through = bool(value)
        try:
            winapi.set_click_through(int(self.winId()), self._click_through)
        except Exception:
            pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._styled:
            self._styled = True
            QTimer.singleShot(0, self._apply_style)
        self._timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def _apply_style(self) -> None:
        try:
            winapi.apply_overlay_style(int(self.winId()), click_through=self._click_through, no_activate=True)
        except Exception:
            pass

    # ---- animation -------------------------------------------------------
    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.2, max(0.0, now - self._last_tick))
        self._last_tick = now
        self._pulse += dt
        if not self.isVisible():
            return
        hold = float(self._state.get("holdMs") or 0)
        if hold > 0 and not self._state.get("paused") and self._progress < 1.0:
            self._progress = min(1.0, self._progress + dt * 1000.0 / hold)
        self.update()

    # ---- painting --------------------------------------------------------
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        st = self._state
        accent = tone_color(str(st.get("tone") or "idle"))
        card = QRectF(20, 12, self.width() - 40, self.height() - 38)
        _paint_card(p, card, 24.0, accent)
        left = card.left() + 28
        right = card.right() - 28

        # Header: brand capsule + lesson title, status/step right-aligned.
        header_font = ui_font(17, QFont.Weight.DemiBold)
        y_header = card.top() + 30
        # brand capsule
        brand = i18n.tr("讲解师", "Live instructor")
        brand_w = _tracked_width(brand, header_font) + 40
        brand_rect = QRectF(left, card.top() + 13, brand_w, 32)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 26))
        p.drawRoundedRect(brand_rect, 16, 16)
        # live dot
        dot_alpha = int(180 + 60 * math.sin(self._pulse * 3.2))
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), dot_alpha))
        p.drawEllipse(QPointF(brand_rect.left() + 17, brand_rect.center().y()), 4.0, 4.0)
        _draw_tracked_text(p, brand_rect.left() + 28, brand_rect.center().y() + 5.5, brand, header_font, accent.lighter(120))

        title = str(st.get("title") or "").strip()
        if title:
            title_font = ui_font(17, QFont.Weight.Normal)
            title_x = brand_rect.right() + 14
            max_title_w = max(80.0, right - 260 - title_x)
            fm = QFontMetricsF(title_font)
            title_text = fm.elidedText(title, Qt.TextElideMode.ElideRight, max_title_w)
            p.setFont(title_font)
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(title_x, y_header + 5.5), title_text)

        # right side: status and step label.
        index, total = st.get("index"), st.get("total")
        step_text = ""
        if total:
            step_text = f"{int(index or 1):02d} / {int(total):02d}"
        elif index:
            step_text = f"{int(index):02d}"
        small_font = ui_font(16, QFont.Weight.DemiBold)
        right_cursor = right - 34  # reserve close button
        if step_text:
            sw = QFontMetricsF(small_font).horizontalAdvance(step_text)
            p.setFont(small_font)
            p.setPen(QColor(170, 187, 214))
            p.drawText(QRectF(right_cursor - sw, card.top() + 13, sw, 32), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, step_text)
            right_cursor -= sw + 16
        status = i18n.localize_status(str(st.get("status") or "").strip())
        if status:
            status_font = ui_font(16, QFont.Weight.DemiBold)
            sw = QFontMetricsF(status_font).horizontalAdvance(status)
            p.setFont(status_font)
            p.setPen(accent.lighter(120))
            p.drawText(QRectF(right_cursor - sw, card.top() + 13, sw, 32), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, status)
            right_cursor -= sw + 12

        # close button (visible and clickable unless click-through is on).
        cx, cy = right - 8, card.top() + 29
        self._close_rect = QRectF(cx - 14, cy - 14, 28, 28)
        hovered = self._close_rect.contains(QPointF(self.mapFromGlobal(self.cursor().pos())))
        p.setBrush(QColor(255, 255, 255, 24 if hovered else 10))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(self._close_rect)
        p.setPen(QPen(QColor(188, 202, 224, 220 if hovered else 165), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx - 4.5, cy - 4.5), QPointF(cx + 4.5, cy + 4.5))
        p.drawLine(QPointF(cx + 4.5, cy - 4.5), QPointF(cx - 4.5, cy + 4.5))

        # Headline: one-line karaoke-style highlight for the core action.
        # The main body below is the detailed explanation, not a song lyric.
        text = str(st.get("text") or "").strip() or "…"
        main_left = left + 2
        main_width = right - left - 44
        size = 32
        main_font = ui_font(size, QFont.Weight.DemiBold)
        while size > 22:
            fm = QFontMetricsF(main_font)
            if fm.horizontalAdvance(text) <= main_width:
                break
            size -= 2
            main_font = ui_font(size, QFont.Weight.DemiBold)
        fm = QFontMetricsF(main_font)
        if fm.horizontalAdvance(text) > main_width:
            text = fm.elidedText(text, Qt.TextElideMode.ElideRight, main_width)
        text_w = fm.horizontalAdvance(text)
        baseline = card.top() + 84 + (fm.ascent() - fm.descent()) / 2.0
        base_path = QPainterPath()
        base_path.addText(0, 0, main_font, text)
        base_p = QColor(168, 184, 208, 225)
        p.save()
        p.translate(main_left, baseline)
        p.fillPath(base_path, base_p)
        if self._progress > 0.002:
            clip = QPainterPath()
            clip.addRect(QRectF(-4, -size * 1.30, (text_w + 8) * self._progress, size * 2.6))
            p.save()
            p.setClipPath(clip)
            bright = QColor(247, 251, 255)
            if str(st.get("tone") or "") in ("error", "mismatch"):
                bright = QColor(255, 222, 226)
            p.fillPath(base_path, bright)
            p.restore()
        p.restore()

        # Detailed how-to explanation: the primary content of this card.
        detail = str(st.get("detail") or "").strip()
        detail_top = card.top() + 104
        detail_bottom = card.bottom() - 66
        detail_width = right - left - 16
        detail_height = max(40.0, detail_bottom - detail_top)
        if detail:
            # Small vertical accent bar marks this as the explanation block.
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 165))
            p.drawRoundedRect(QRectF(left + 1, detail_top + 5, 3.0, 22.0), 1.5, 1.5)
            detail_font, detail_text = _fit_wrapped(detail, detail_width - 12, detail_height, [22, 21, 20, 19, 18], QFont.Weight.Normal)
            p.setFont(detail_font)
            p.setPen(QColor(214, 226, 245, 244))
            p.save()
            p.setClipRect(QRectF(left + 10, detail_top - 1, detail_width, detail_height + 2))
            p.drawText(QRectF(left + 14, detail_top, detail_width - 14, detail_height), _wrap_flags(), detail_text)
            p.restore()
        else:
            fallback = i18n.tr("讲解师会在这里详细说明这一步具体怎么做。", "The instructor will explain exactly how to do this step here.")
            p.setFont(ui_font(21, QFont.Weight.Normal))
            p.setPen(QColor(146, 163, 191, 215))
            p.drawText(QRectF(left + 14, detail_top, detail_width, detail_height), _wrap_flags(), fallback)

        # Footer hint / next-step preview.
        preview_font = ui_font(17, QFont.Weight.Normal)
        default_preview = i18n.tr("完成后先确认：这一步听懂了吗？", "After each step: did that make sense?")
        preview = str(st.get("nextText") or "").strip()
        if not preview:
            preview = default_preview
        preview_text = i18n.tr(f"下一步提示  ·  {preview}", f"Next  ·  {preview}") if (st.get("index") and preview != default_preview) else preview
        pfm = QFontMetricsF(preview_font)
        preview_text = pfm.elidedText(preview_text, Qt.TextElideMode.ElideRight, right - left - 6)
        p.setFont(preview_font)
        p.setPen(QColor(128, 147, 177, 230))
        p.drawText(QRectF(left, card.bottom() - 52, right - left, 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, preview_text)

        # Progress bar / track.
        bar_x, bar_w = left, right - left
        bar_y = card.bottom() - 17
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 24))
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, 4), 2, 2)
        fill_w = bar_w * max(0.0, min(1.0, self._progress))
        if fill_w > 0.5:
            grad = QLinearGradient(bar_x, 0, bar_x + bar_w, 0)
            grad.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 230))
            grad.setColorAt(1.0, QColor(accent.lighter(130).red(), accent.lighter(130).green(), accent.lighter(130).blue(), 240))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(bar_x, bar_y, fill_w, 4), 2, 2)
        # subtle rank ticks on the track.
        for frac in (0.25, 0.5, 0.75):
            x = bar_x + bar_w * frac
            p.setPen(QPen(QColor(8, 13, 27, 160), 1.2))
            p.drawLine(QPointF(x, bar_y), QPointF(x, bar_y + 4))
        p.end()

    # ---- interaction -----------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if self._close_rect.contains(pos):
                if self._on_close is not None:
                    self._on_close()
                else:
                    self.hide()
                return
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_origin = None
        super().mouseReleaseEvent(event)


class _QuestionDragHandle(QLabel):
    """Small visible drag grip for the question popup."""

    def __init__(self, text: str, parent: QWidget):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self._drag_origin = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint() - self.window().pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_origin is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.window().move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_origin is not None:
            self._drag_origin = None
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            win = self.window()
            if hasattr(win, "_reassert_topmost"):
                win._reassert_topmost()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class QuestionOverlay(QWidget):
    """Classroom confirmation popup: the teacher must wait for a choice."""

    option_clicked = Signal(str)
    fill_submitted = Signal(str)

    def __init__(self):
        # accept_focus=True: a real learner clicks these buttons / types answers.
        super().__init__(None, _topmost_tool_flags(False, accept_focus=True))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setObjectName("jiangjieshiQuestion")
        self._styled = False
        self._view: dict | None = None
        self._buttons: list[QPushButton] = []
        self._drag_origin = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 14, 26, 28)
        outer.setSpacing(0)
        self.card = QFrame(self)
        self.card.setObjectName("card")
        outer.addWidget(self.card)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(48)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 190))
        self.card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(34, 24, 34, 26)
        card_layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.dot = QLabel("●", self.card)
        self.dot.setObjectName("dot")
        header.addWidget(self.dot)
        self.header_label = QLabel("课堂确认", self.card)
        self.header_label.setObjectName("header")
        header.addWidget(self.header_label)
        header.addStretch(1)
        self.drag_hint = _QuestionDragHandle(i18n.tr("⋮⋮ 可拖动", "⋮⋮ Drag"), self.card)
        self.drag_hint.setObjectName("dragHint")
        self.drag_hint.setToolTip(i18n.tr("按住这里或卡片空白处拖动弹窗", "Drag from here or any blank part of the card"))
        header.addWidget(self.drag_hint)
        self.step_tag = QLabel("先确认，再继续", self.card)
        self.step_tag.setObjectName("tag")
        header.addWidget(self.step_tag)
        card_layout.addLayout(header)

        self.question_label = QLabel("", self.card)
        self.question_label.setObjectName("question")
        self.question_label.setWordWrap(True)
        card_layout.addWidget(self.question_label)

        self.hint_label = QLabel("", self.card)
        self.hint_label.setObjectName("hint")
        self.hint_label.setWordWrap(True)
        card_layout.addWidget(self.hint_label)

        # Fill-in-the-blank input row (hidden for ordinary choice questions).
        self.fill_row = QWidget(self.card)
        fill_layout = QHBoxLayout(self.fill_row)
        fill_layout.setContentsMargins(0, 2, 0, 2)
        fill_layout.setSpacing(12)
        self.fill_edit = QLineEdit(self.fill_row)
        self.fill_edit.setObjectName("answer")
        self.fill_edit.setClearButtonEnabled(True)
        self.fill_edit.returnPressed.connect(self._submit_fill)
        fill_layout.addWidget(self.fill_edit, 1)
        self.submit_btn = QPushButton(i18n.tr("提交答案", "Submit answer"), self.fill_row)
        self.submit_btn.setObjectName("primary")
        self.submit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.submit_btn.clicked.connect(self._submit_fill)
        fill_layout.addWidget(self.submit_btn)
        card_layout.addWidget(self.fill_row)
        self.feedback_label = QLabel("", self.card)
        self.feedback_label.setObjectName("feedback")
        self.feedback_label.setWordWrap(True)
        card_layout.addWidget(self.feedback_label)
        self.fill_row.hide()
        self.feedback_label.hide()
        self.card.setCursor(Qt.CursorShape.OpenHandCursor)

        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(12)
        self.grid.setContentsMargins(0, 6, 0, 0)
        card_layout.addLayout(self.grid)

        self.footer_label = QLabel("也可以在 DSH 聊天框里直接告诉我你的问题。", self.card)
        self.footer_label.setObjectName("footer")
        card_layout.addWidget(self.footer_label)
        # Labels pass mouse events through to the card/overlay so dragging works
        # from the question, hint, header and empty card areas. Interactive
        # widgets (buttons, input, drag grip) still receive their own events.
        for label in (self.header_label, self.step_tag, self.question_label, self.hint_label, self.footer_label, self.feedback_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.setStyleSheet(
            """
            QFrame#card {
                background-color: rgba(12, 19, 37, 248);
                border: 1px solid rgba(98, 221, 197, 105);
                border-radius: 24px;
            }
            QLabel#dot { color: #56E0C5; font-size: 18px; }
            QLabel#header { color: #7DEBD6; font-size: 19px; font-weight: 700; }
            QLabel#tag { color: rgba(157, 178, 210, 230); font-size: 16px; }
            QLabel#question { color: #F4F8FF; font-size: 27px; font-weight: 700; padding-top: 3px; }
            QLabel#hint { color: rgba(172, 190, 220, 235); font-size: 18px; }
            QLabel#footer { color: rgba(122, 144, 178, 225); font-size: 15px; padding-top: 2px; }
            QLabel#dragHint {
                color: rgba(140, 166, 200, 220);
                font-size: 14px;
                padding: 2px 8px;
                border: 1px solid rgba(120, 150, 190, 60);
                border-radius: 8px;
                margin-right: 4px;
            }
            QLabel#feedback {
                color: #FFD08A;
                background-color: rgba(255, 186, 96, 24);
                border: 1px solid rgba(255, 186, 96, 80);
                border-radius: 10px;
                padding: 9px 12px;
                font-size: 18px;
            }
            QLineEdit#answer {
                background-color: rgba(255, 255, 255, 16);
                color: #F4F8FF;
                border: 1px solid rgba(150, 177, 220, 105);
                border-radius: 14px;
                padding: 12px 16px;
                font-size: 22px;
                selection-background-color: #2B9E8A;
                selection-color: #061420;
            }
            QLineEdit#answer:focus { border-color: #56E0C5; }
            QPushButton {
                background-color: rgba(255, 255, 255, 15);
                color: #EAF2FF;
                border: 1px solid rgba(150, 177, 220, 70);
                border-radius: 14px;
                padding: 13px 20px;
                font-size: 20px;
                font-weight: 600;
                text-align: center;
                min-height: 30px;
            }
            QPushButton:hover {
                background-color: rgba(86, 224, 197, 38);
                border-color: rgba(86, 224, 197, 185);
            }
            QPushButton:pressed { background-color: rgba(86, 224, 197, 68); }
            QPushButton#primary {
                background-color: #56E0C5;
                color: #071522;
                border: 1px solid #86F2DF;
                font-weight: 700;
            }
            QPushButton#primary:hover { background-color: #76EFDB; }
            QPushButton#warm {
                background-color: rgba(255, 186, 96, 26);
                border-color: rgba(255, 186, 96, 135);
                color: #FFE0B4;
            }
            QPushButton#warm:hover { background-color: rgba(255, 186, 96, 55); }
            """
        )
        self.setFixedWidth(960)

    def _submit_fill(self) -> None:
        if self.fill_edit.isEnabled():
            self.fill_submitted.emit(self.fill_edit.text())

    # ---- dragging anywhere on the card ------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.card.geometry().contains(event.position().toPoint()):
            self._drag_origin = event.globalPosition().toPoint() - self.pos()
            self.card.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_origin is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_origin is not None:
            self._drag_origin = None
            self.card.setCursor(Qt.CursorShape.OpenHandCursor)
            self._reassert_topmost()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def hideEvent(self, event) -> None:
        self._drag_origin = None
        self.card.setCursor(Qt.CursorShape.OpenHandCursor)
        super().hideEvent(event)

    def _apply_style(self) -> None:
        try:
            winapi.apply_overlay_style(int(self.winId()), click_through=False, no_activate=False)
        except Exception:
            pass

    def _reassert_topmost(self) -> None:
        if not self.isVisible():
            return
        try:
            winapi.apply_overlay_style(int(self.winId()), click_through=False, no_activate=False)
        except Exception:
            pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._styled = True
        QTimer.singleShot(0, self._apply_style)
        # NOTE: deliberately no periodic HWND_TOPMOST reassert loop here.
        # Windows 11 Start menu / Win+X and Alt-Tab are also topmost surfaces;
        # reasserting every few hundred milliseconds yanked this window above
        # them and covered system UI. A normal top-level Qt Window + one-time
        # HWND_TOPMOST stays above external normal windows without fighting
        # the shell.

    def _position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        w = min(960, max(680, avail.width() - 120))
        if self.width() != w:
            self.setFixedWidth(w)
        self.adjustSize()
        h = self.height()
        x = avail.x() + (avail.width() - w) // 2
        y = avail.y() + avail.height() - LYRIC_HEIGHT - 26 - h - 20
        y = max(avail.y() + 60, y)
        self.move(int(x), int(y))

    def reply_text(self) -> str:
        """Current text in the shared answer/reply input (used by choice+reply)."""
        return self.fill_edit.text() if self.fill_row.isVisible() else ""

    def render_view(self, view: dict) -> None:
        self._view = dict(view)
        phase = str(view.get("phase") or "understanding")
        fill = view.get("input") if isinstance(view.get("input"), dict) else None
        reply = view.get("reply") if isinstance(view.get("reply"), dict) else None
        idx = view.get("index")
        total = view.get("total")
        self.drag_hint.setText(i18n.tr("⋮⋮ 可拖动", "⋮⋮ Drag"))
        self.drag_hint.setToolTip(i18n.tr("按住这里或卡片空白处拖动弹窗", "Drag from here or any blank part of the card"))
        step_progress = i18n.tr(
            f"第 {int(idx or 1)} 步 / 共 {int(total or 1)} 步",
            f"Step {int(idx or 1)} of {int(total or 1)}",
        ) if total else ""
        if phase == "detail":
            self.header_label.setText(str(view.get("title") or i18n.tr("卡在哪儿了？", "Where are you stuck?")))
            self.step_tag.setText(i18n.tr("讲解师想听你的真实反馈", "The instructor wants your honest feedback"))
        elif phase == "choice":
            self.header_label.setText(str(view.get("title") or i18n.tr("请选择", "Choose one")))
            default_tag = i18n.tr(
                "选一个处理方式，也可以写下还有哪里不会" if reply else "按你的真实想法选就好",
                "Choose an option, or tell me what's still unclear" if reply else "Pick what fits you best",
            )
            self.step_tag.setText(str(view.get("tag") or default_tag))
        elif fill:
            self.header_label.setText(i18n.tr("轮到你试试 · 填空", "Your turn · Fill in the blank"))
            self.step_tag.setText(step_progress or i18n.tr("填写答案，或点一个提示", "Type an answer or pick a hint"))
        else:
            self.header_label.setText(i18n.tr("课堂确认 · 听懂了吗？", "Check-in · Did that make sense?"))
            self.step_tag.setText(step_progress or i18n.tr("先确认，再继续", "Confirm before we continue"))
        self.question_label.setText(str(view.get("question") or i18n.tr("这一步听懂了吗？", "Did that make sense?")))
        self.hint_label.setText(str(view.get("hint") or ""))
        self.hint_label.setVisible(bool(str(view.get("hint") or "").strip()))
        self.footer_label.setText(str(view.get("footer") or ""))

        options = list(view.get("options") or [])
        if fill or reply:
            self.fill_row.show()
            self.fill_edit.setEnabled(True)
            self.submit_btn.setEnabled(True)
            self.fill_edit.setText("")
            if fill:
                self.fill_edit.setPlaceholderText(str(fill.get("placeholder") or i18n.tr("把你的答案写在这里…", "Type your answer here…")))
                self.submit_btn.setText(i18n.tr("提交答案", "Submit answer"))
                feedback = str(fill.get("feedback") or "")
                self.feedback_label.setText(feedback)
                self.feedback_label.setVisible(bool(feedback))
                # In a fill question the answer is typed; keep only help buttons.
                options = [o for o in options if str(o.get("id")) in ("repeat", "not_understood", "pause")]
            else:
                self.fill_edit.setPlaceholderText(str(reply.get("placeholder") or i18n.tr("还有哪里不会？可以在这里写一句…", "What's still unclear? Ask here…")))
                self.submit_btn.setText(str(reply.get("button") or i18n.tr("发送问题", "Send question")))
                self.feedback_label.hide()
        else:
            self.fill_row.hide()
            self.feedback_label.hide()
            self.submit_btn.setText(i18n.tr("提交答案", "Submit answer"))

        # Clear previous buttons.
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._buttons = []
        for i, opt in enumerate(options):
            oid = str(opt.get("id") or f"option_{i}")
            btn = QPushButton(str(opt.get("label") or oid), self.card)
            style = str(opt.get("style") or "")
            if style == "primary":
                btn.setObjectName("primary")
            elif style == "warm":
                btn.setObjectName("warm")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, value=oid: self.option_clicked.emit(value))
            self.grid.addWidget(btn, i // 2, i % 2)
            self._buttons.append(btn)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)
        self.adjustSize()
        self._position()
        self.show()
        self.raise_()
        self._reassert_topmost()
        try:
            self.activateWindow()
        except Exception:
            pass
        if fill or reply:
            QTimer.singleShot(0, self.fill_edit.setFocus)

    def show_fill_result(self, result: dict) -> None:
        """Show inline grading feedback for a wrong fill answer (correct hides)."""
        feedback = str(result.get("feedback") or "")
        if feedback:
            self.feedback_label.setText(feedback)
            self.feedback_label.show()
        self.adjustSize()
        self._position()
        self.raise_()
        self._reassert_topmost()
        if self.fill_edit.isEnabled():
            self.fill_edit.setFocus()
            self.fill_edit.selectAll()


class CursorHalo(QWidget):
    """A click-through 96px halo that follows the *actual* cursor every frame."""

    SIZE = 96

    def __init__(self):
        super().__init__(None, _topmost_tool_flags(True))
        _make_translucent(self, True)
        self.setFixedSize(self.SIZE, self.SIZE)
        self._state = "idle"
        self._styled = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._center: tuple[int, int] | None = None

    def _apply_style(self) -> None:
        try:
            winapi.apply_overlay_style(int(self.winId()), click_through=True, no_activate=True)
        except Exception:
            pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._apply_style)
        self._timer.start()
        self._follow()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def set_alignment(self, state: str) -> None:
        self._state = state or "idle"
        self.update()

    def _follow(self) -> None:
        try:
            x, y = winapi.get_cursor_pos()
        except Exception:
            return
        if self._center != (x, y):
            self._center = (x, y)
            self.move(x - self.SIZE // 2, y - self.SIZE // 2)

    def _tick(self) -> None:
        self._phase += 0.08
        self._follow()
        if self.isVisible():
            self.update()

    def paintEvent(self, _event) -> None:
        if self.visibleRegion().isEmpty():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        c = QPointF(self.SIZE / 2.0, self.SIZE / 2.0)
        accent = tone_color(self._state)
        pulse = 0.5 + 0.5 * math.sin(self._phase * 2.2)
        outer = 42.0 + 1.6 * pulse
        grad = QRadialGradient(c, outer)
        grad.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 42))
        grad.setColorAt(0.62, QColor(accent.red(), accent.green(), accent.blue(), 16))
        grad.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawEllipse(c, outer, outer)
        # soft inner fill
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 18))
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 205), 2.2))
        p.drawEllipse(c, 25.0, 25.0)
        # pulsing outer ring
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), int(90 + 90 * (1 - pulse))), 1.2))
        p.drawEllipse(c, 30.0 + 3.0 * pulse, 30.0 + 3.0 * pulse)
        # tiny center dot so the hotspot is unmistakable
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(247, 251, 255, 235))
        p.drawEllipse(c, 3.2, 3.2)
        p.end()


class TargetOverlay(QWidget):
    """Click-through full-desktop outline that follows a visible target window.

    The outline disappears while the target window is minimized, off-screen,
    partially covered, or behind another application window. It follows the
    target window's live geometry when the learner drags it. Our own floating
    card/popups are ignored by the occlusion test so they never hide the
    instructor's own target outline.
    """

    presentedChanged = Signal(bool)

    def __init__(self):
        super().__init__(None, _topmost_tool_flags(True))
        _make_translucent(self, True)
        self.vx, self.vy, self.vw, self.vh = winapi.virtual_screen_rect()
        self.setGeometry(self.vx, self.vy, max(1, self.vw), max(1, self.vh))
        self._styled = False
        self._target: dict | None = None
        self._alignment = "idle"
        self._presented = False
        self._target_hwnd = 0
        self._base_window_rect: list[int] = [0, 0, 0, 0]
        self._base_target_rect: list[int] = [0, 0, 0, 0]
        self._base_point: list[int] = [0, 0]
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)

    def _apply_style(self) -> None:
        try:
            winapi.apply_overlay_style(int(self.winId()), click_through=True, no_activate=True)
        except Exception:
            pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._apply_style)

    def is_target_presented(self) -> bool:
        return bool(self._presented)

    def _set_presented(self, presented: bool) -> None:
        presented = bool(presented)
        if presented == self._presented:
            return
        self._presented = presented
        self.presentedChanged.emit(presented)

    @staticmethod
    def _following_rect(base_window: list[int], base_target: list[int], current_window: list[int]) -> list[int]:
        """Translate a target rect by the same delta as its window (pure helper)."""
        if [int(v) for v in base_target] == [int(v) for v in base_window]:
            # Whole-window target: follow both movement and resizes exactly.
            return [int(v) for v in current_window]
        dx0 = int(base_target[0]) - int(base_window[0])
        dy0 = int(base_target[1]) - int(base_window[1])
        dx1 = int(base_target[2]) - int(base_window[0])
        dy1 = int(base_target[3]) - int(base_window[1])
        cx, cy = int(current_window[0]), int(current_window[1])
        return [cx + dx0, cy + dy0, cx + dx1, cy + dy1]

    def set_target(self, target: dict | None, alignment: str = "idle") -> None:
        self._alignment = alignment
        if not target:
            self._target = None
            self._target_hwnd = 0
            self._timer.stop()
            self.hide()
            self._set_presented(False)
            return
        self._target = dict(target)
        window = self._target.get("window") if isinstance(self._target.get("window"), dict) else {}
        self._target_hwnd = int(window.get("hwnd") or 0)
        base_window = window.get("rect") or winapi.get_window_rect(self._target_hwnd) or self._target.get("rect") or [0, 0, 0, 0]
        base_target = self._target.get("rect") or base_window
        point = self._target.get("point") or [0, 0]
        self._base_window_rect = [int(v) for v in base_window]
        self._base_target_rect = [int(v) for v in base_target]
        self._base_point = [int(v) for v in point]
        self._timer.start()
        self._tick()

    def _tick(self) -> None:
        target = self._target
        if not target or not self._target_hwnd:
            self._timer.stop()
            self.hide()
            self._set_presented(False)
            return
        hwnd = self._target_hwnd
        if not winapi.is_window(hwnd) or not winapi.is_window_visible(hwnd) or winapi.is_iconic(hwnd):
            self.hide()
            self._set_presented(False)
            return
        current_window = winapi.get_window_rect(hwnd)
        if not current_window:
            self.hide()
            self._set_presented(False)
            return
        current_rect = self._following_rect(self._base_window_rect, self._base_target_rect, list(current_window))
        point = [
            int(current_window[0]) + (self._base_point[0] - self._base_window_rect[0]),
            int(current_window[1]) + (self._base_point[1] - self._base_window_rect[1]),
        ]
        target["rect"] = current_rect
        target["point"] = point
        if isinstance(target.get("window"), dict):
            target["window"]["rect"] = list(current_window)
            target["window"]["foreground"] = winapi.get_foreground_window() == hwnd
        presented = winapi.window_is_fully_presented(hwnd, current_rect, ignore_pids={os.getpid()})
        if presented:
            if not self.isVisible():
                self.show()
            self._set_presented(True)
            self.update()
        else:
            if self.isVisible():
                self.hide()
            self._set_presented(False)

    def paintEvent(self, _event) -> None:
        target = self._target
        if not target:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        accent = tone_color(self._alignment)
        rect = target.get("rect")
        if not rect or len(rect) != 4:
            p.end()
            return
        l, t, r, b = [int(v) for v in rect]
        local = QRectF(l - self.vx - 5, t - self.vy - 5, (r - l) + 10, (b - t) + 10)
        radius = 14.0
        # halo stroke + inner translucent fill
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 18))
        p.drawRoundedRect(local, radius, radius)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for width, alpha in ((9.0, 26), (4.0, 72)):
            p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), alpha), width))
            p.drawRoundedRect(local, radius, radius)
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 248), 2.6))
        p.drawRoundedRect(local, radius, radius)
        # corner ticks make the exact target bounds readable at a glance.
        tick = 16.0
        p.setPen(QPen(accent.lighter(120), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(local.left() - 2, local.top() + tick), QPointF(local.left() - 2, local.top() - 2))
        p.drawLine(QPointF(local.left() - 2, local.top() - 2), QPointF(local.left() + tick, local.top() - 2))
        p.drawLine(QPointF(local.right() + 2, local.bottom() - tick), QPointF(local.right() + 2, local.bottom() + 2))
        p.drawLine(QPointF(local.right() + 2, local.bottom() + 2), QPointF(local.right() - tick, local.bottom() + 2))

        # target center crosshair
        pt = target.get("point")
        if pt and len(pt) == 2:
            px, py = float(pt[0] - self.vx), float(pt[1] - self.vy)
            p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 210), 1.7))
            p.drawLine(QPointF(px - 10, py), QPointF(px + 10, py))
            p.drawLine(QPointF(px, py - 10), QPointF(px, py + 10))

        # Label chip
        label = str(target.get("label") or "目标")
        suffix = {"aligned": " · 已对齐", "moving": " · 引导中", "mismatch": " · 未对齐"}.get(self._alignment, "")
        text = f"目标 · {label}{suffix}"
        font = ui_font(19, QFont.Weight.DemiBold)
        fm = QFontMetricsF(font)
        max_w = max(220.0, self.width() - 160.0)
        text = fm.elidedText(text, Qt.TextElideMode.ElideRight, max_w - 28)
        tw = fm.horizontalAdvance(text)
        chip_w = tw + 28
        chip_h = 38.0
        chip_x = max(24.0, min(float(local.left()), float(self.width() - chip_w - 24)))
        if local.top() - chip_h - 12 >= 16:
            chip_y = local.top() - chip_h - 12
        else:
            chip_y = local.bottom() + 12
        chip = QRectF(chip_x, chip_y, chip_w, chip_h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 242))
        p.drawRoundedRect(chip, 11, 11)
        p.setFont(font)
        p.setPen(DARK)
        p.drawText(chip.adjusted(14, 0, -14, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        p.end()
