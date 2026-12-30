# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""讲解师 desktop bridge entry point.

Run from the plugin root as::

    python -u -m bridge.jiangjieshi_host

Protocol: newline-delimited JSON on stdin/stdout. The DSH Host plugin is the
only intended caller. Overlay rendering runs on the Qt main thread; mouse/UIA
work runs on the RPC worker thread; UI updates are marshalled synchronously.
"""
from __future__ import annotations

import os
import sys

# These must be set before importing PySide6. Together with per-monitor DPI
# awareness they make Qt coordinates, UIA rectangles and Win32 cursor
# coordinates identical physical pixels on scaled displays.
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
os.environ["QT_SCALE_FACTOR"] = "1"
os.environ["QT_SCREEN_SCALE_FACTORS"] = "1"

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge import winapi

DPI_MODE = winapi.enable_dpi_awareness()

import json
import threading
import time
import traceback

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication

from bridge.overlays import CursorHalo, LyricsOverlay, QuestionOverlay, TargetOverlay
from bridge.qa import QuestionController
from bridge.service import InstructorService
from bridge.tts import SpeechEngine


def _log(message: str) -> None:
    try:
        sys.stderr.write(f"[jiangjieshi] {message}\n")
        sys.stderr.flush()
    except Exception:
        pass


class UiBridge(QObject):
    request = Signal(object)


class UiState(QObject):
    """Runs exclusively on the Qt main thread; updates overlays synchronously."""

    def __init__(self, app: QApplication, bridge: UiBridge, qa: QuestionController):
        super().__init__()
        self.app = app
        self.qa = qa
        # Assigned by main() after the service exists. It must update backend
        # state without calling ui_call (we are already on the Qt thread).
        self.on_user_close = None
        self._user_closed_ui = False
        self._halo_active = False
        self.lyrics = LyricsOverlay(on_close=self._end_lesson_from_card_close)
        self.question = QuestionOverlay()
        self.halo = CursorHalo()
        self.target_overlay = TargetOverlay()
        self.target_overlay.presentedChanged.connect(self._on_target_presentation_changed)
        self.question.option_clicked.connect(self.on_option, Qt.ConnectionType.QueuedConnection)
        self.question.fill_submitted.connect(self.on_fill_submitted, Qt.ConnectionType.QueuedConnection)
        bridge.request.connect(self.handle, Qt.ConnectionType.QueuedConnection)

    def _on_target_presentation_changed(self, presented: bool) -> None:
        """Keep the cursor halo tied to target visibility (hide when occluded)."""
        if self._user_closed_ui or not self._halo_active:
            return
        if presented:
            self.halo.show()
            self.halo.raise_()
        else:
            self.halo.hide()

    def show_welcome(self) -> None:
        self.lyrics.show_welcome()

    def _end_lesson_from_card_close(self) -> None:
        """The learner clicked the × on the explanation card: end everything."""
        self._user_closed_ui = True
        try:
            self.lyrics.hide()
        except Exception:
            pass
        try:
            self.question.hide()
        except Exception:
            pass
        try:
            self.halo.hide()
        except Exception:
            pass
        try:
            self.target_overlay.set_target(None)
            self.target_overlay.hide()
        except Exception:
            pass
        callback = self.on_user_close
        if callable(callback):
            try:
                callback()
            except Exception:
                _log(f"user close callback failed: {traceback.format_exc()}")

        # Closing the explanation card with × ends the whole lesson AND shuts
        # down the background instructor process: cancel any waiting popup,
        # close every overlay window, then quit the Qt bridge. The Host's
        # Bridge will lazily start a fresh process only when a new lesson is
        # explicitly requested later. A short delay lets the waiting
        # teacher_check request receive LESSON_ENDED_BY_USER before exit.
        def _shutdown_entire_bridge() -> None:
            try:
                self.qa.cancel("ended_by_user")
            except Exception:
                pass
            for window in (self.question, self.lyrics, self.halo, self.target_overlay):
                try:
                    window.hide()
                    window.close()
                except Exception:
                    pass
            QTimer.singleShot(0, self.app.quit)

        QTimer.singleShot(180, _shutdown_entire_bridge)

    def on_option(self, option_id: str) -> None:
        try:
            view = self.qa.active_view()
            text = self.question.reply_text() if isinstance(view, dict) and view.get("reply") else None
            next_view = self.qa.choose(option_id, text=text)
        except Exception as exc:
            _log(f"choose failed: {exc}")
            return
        if next_view is None:
            self.question.hide()
        else:
            self.question.render_view(next_view)

    def on_fill_submitted(self, text: str) -> None:
        try:
            view = self.qa.active_view()
            if isinstance(view, dict) and view.get("phase") == "choice" and view.get("reply"):
                result = self.qa.submit_reply(text)
            else:
                result = self.qa.submit_fill(text)
        except Exception as exc:
            _log(f"fill/reply submit failed: {exc}")
            return
        if result.get("resolved"):
            self.question.hide()
        else:
            self.question.show_fill_result({"feedback": result.get("feedback") or "还没有提交成功，请再检查一下。"})

    def handle(self, req: dict) -> None:
        op = req.get("op")
        result = {"ok": True}
        try:
            if op == "reset_user_close":
                self._user_closed_ui = False
            elif op == "show_lyrics":
                if self._user_closed_ui:
                    result = {"ok": True, "ignored": "user_closed"}
                else:
                    state = req.get("state") or {}
                    self.lyrics.apply_state(state)
                    if not self.lyrics.isVisible():
                        self.lyrics.show()
                    self.lyrics.raise_()
                    self.target_overlay.raise_()
            elif op == "lyrics_show":
                if not self._user_closed_ui:
                    if not self.lyrics.isVisible():
                        self.lyrics.show()
                    self.lyrics.raise_()
                else:
                    result = {"ok": True, "ignored": "user_closed"}
            elif op == "hide_lyrics":
                self.lyrics.set_click_through(False)
                self.lyrics.hide()
            elif op == "lyrics_click_through":
                self.lyrics.set_click_through(bool(req.get("value")))
            elif op == "refresh_welcome":
                if self.lyrics.isVisible() and not self._user_closed_ui:
                    self.lyrics.show_welcome()
            elif op == "refresh_question":
                view = self.qa.active_view()
                if view is not None and not self._user_closed_ui:
                    self.question.render_view(view)
            elif op == "show_question":
                view = self.qa.active_view()
                if view is not None and not self._user_closed_ui:
                    self.question.render_view(view)
                else:
                    self.question.hide()
            elif op == "hide_question":
                self.question.hide()
            elif op == "annotation_set":
                active = bool(req.get("active"))
                target = req.get("target")
                alignment = str(req.get("alignment") or "idle")
                self._halo_active = bool(active)
                if active:
                    self.halo.set_alignment(alignment)
                    if target:
                        self.target_overlay.set_target(target, alignment)
                        # The target outline hides by itself when the target
                        # window is occluded/behind; keep the halo in sync.
                        if self.target_overlay.is_target_presented():
                            self.halo.show()
                            self.halo.raise_()
                        else:
                            self.halo.hide()
                    else:
                        self.target_overlay.set_target(None)
                        self.halo.show()
                        self.halo.raise_()
                else:
                    self.halo.hide()
                    self.target_overlay.set_target(None)
            elif op == "shutdown":
                try:
                    self.qa.cancel("ended")
                except Exception:
                    pass
                for window in (self.question, self.lyrics, self.halo, self.target_overlay):
                    try:
                        window.hide()
                        window.close()
                    except Exception:
                        pass
                QTimer.singleShot(0, self.app.quit)
            elif op == "shutdown_from_worker":
                QTimer.singleShot(0, self.app.quit)
            else:
                result = {"ok": False, "error": f"unknown ui op: {op}"}
        except Exception as exc:
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            _log(f"UI op {op!r} failed: {traceback.format_exc()}")
        req["result"] = result
        done = req.get("done")
        if done is not None:
            done.set()


class RpcWorker(threading.Thread):
    def __init__(self, bridge: UiBridge, service: InstructorService, ui: UiState):
        super().__init__(name="jiangjieshi-rpc", daemon=True)
        self.bridge = bridge
        self.service = service
        self.ui = ui
        self._write_lock = threading.Lock()

    def write(self, obj: dict) -> None:
        data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        with self._write_lock:
            try:
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
            except Exception:
                pass

    def run(self) -> None:
        from bridge import targeting
        targeting.init_uia()
        screen = winapi.screen_info()
        self.write({
            "event": "ready",
            "data": {
                "dpiAwareness": DPI_MODE,
                "coordinateSpace": "physical-screen-pixels",
                "screen": screen,
                "pid": os.getpid(),
            },
        })
        try:
            for raw in sys.stdin.buffer:
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                request_id = None
                try:
                    request = json.loads(line)
                    request_id = request.get("id")
                    method = str(request.get("method") or "")
                    params = request.get("params") or {}
                    t0 = time.time()
                    result = self.service.dispatch(method, params)
                    if not isinstance(result, dict):
                        result = {"ok": False, "code": "BAD_RESULT", "message": "non-object result", "data": {}}
                    self.write({"id": request_id, "result": result, "elapsedMs": round((time.time() - t0) * 1000, 1)})
                    if method == "shutdown":
                        self._shutdown = True
                        break
                except Exception as exc:
                    _log(f"RPC failure: {traceback.format_exc()}")
                    self.write({"id": request_id, "result": {"ok": False, "code": "RPC_ERROR", "message": str(exc), "data": {}}})
        except Exception:
            _log(f"stdin loop failed: {traceback.format_exc()}")
        finally:
            targeting.uninit_uia()
            if not getattr(self, "_shutdown", False):
                self.bridge.request.emit({"op": "shutdown_from_worker"})


def main() -> int:
    config = {}
    raw = os.environ.get("JIANGJIESHI_CONFIG", "").strip()
    if raw:
        try:
            config = json.loads(raw)
        except Exception:
            config = {}
    app = QApplication(sys.argv)
    app.setApplicationName("Jiangjieshi")
    app.setOrganizationName("DSH-Local")
    app.setQuitOnLastWindowClosed(False)
    bridge = UiBridge()
    qa = QuestionController()
    ui = UiState(app, bridge, qa)
    tts = SpeechEngine(bool(config.get("voice", True)))

    def ui_call(op: str, **kwargs) -> dict:
        req = {"op": op, "done": threading.Event(), "result": {}}
        req.update(kwargs)
        bridge.request.emit(req)
        if not req["done"].wait(4.0):
            return {"ok": False, "error": f"UI timeout for {op}"}
        return req.get("result") or {}

    service = InstructorService(ui_call, qa, tts, config=config, root=str(ROOT))
    ui.on_user_close = service.user_closed
    worker = RpcWorker(bridge, service, ui)
    # The lyric window appears as soon as the plugin is activated.
    QTimer.singleShot(0, ui.show_welcome)
    worker.start()
    code = app.exec()
    try:
        tts.cleanup()
    except Exception:
        pass
    return int(code or 0)


if __name__ == "__main__":
    raise SystemExit(main())
