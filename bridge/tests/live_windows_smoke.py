"""Live Windows smoke test (manual): real cursor, focus, UIA click, question popup.

Run from the plugin root with the plugin venv:
    python -m bridge.tests.live_windows_smoke [--keep-screenshots]
It launches a separate Qt target window and the bridge, performs two real
button clicks, verifies the target's own state changed, clicks the classroom
confirmation buttons through UI Automation, and shuts everything down.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ART = ROOT / "runtime" / "live-test"
ART.mkdir(parents=True, exist_ok=True)


class LineRpc:
    def __init__(self, proc):
        self.proc = proc
        self.next_id = 1

    def call(self, method, params=None, timeout=30.0):
        rid = self.next_id
        self.next_id += 1
        self.proc.stdin.write(json.dumps({"id": rid, "method": method, "params": params or {}}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("bridge stdout closed")
            msg = json.loads(line)
            if msg.get("id") == rid:
                return msg["result"]
        raise TimeoutError(method)


def snap(path: str):
    from PIL import ImageGrab
    ImageGrab.grab(all_screens=True).save(str(ART / path))


def main():
    sys.path.insert(0, str(ROOT))
    from bridge import winapi
    import uiautomation as auto

    winapi.enable_dpi_awareness()
    auto.SetGlobalSearchTimeout(1.5)
    auto.InitializeUIAutomationInCurrentThread()

    env = os.environ.copy()
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "JIANGJIESHI_CONFIG": json.dumps({"voice": False}), "QT_ENABLE_HIGHDPI_SCALING": "0", "QT_SCALE_FACTOR": "1", "QT_SCREEN_SCALE_FACTORS": "1"})
    target = subprocess.Popen([sys.executable, "-m", "bridge.tests.fixture_target"], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    bridge = None
    results = {}
    try:
        time.sleep(1.6)
        bridge = subprocess.Popen([sys.executable, "-u", "-m", "bridge.jiangjieshi_host"], cwd=str(ROOT), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        ready = json.loads(bridge.stdout.readline())
        assert ready.get("event") == "ready", ready
        bridge_pid = ready["data"]["pid"]
        rpc = LineRpc(bridge)
        time.sleep(0.8)

        def find_button_in_bridge(name, timeout=5.0):
            deadline = time.time() + timeout
            root = auto.GetRootControl()
            while time.time() < deadline:
                for w in root.GetChildren():
                    try:
                        if w.ProcessId != bridge_pid:
                            continue
                    except Exception:
                        continue
                    stack = [(w, 0)]
                    visited = 0
                    while stack and visited < 500:
                        ctrl, depth = stack.pop(0)
                        visited += 1
                        try:
                            if ctrl.ControlTypeName == "ButtonControl" and (ctrl.Name or "").strip() == name:
                                return ctrl
                            if depth < 7:
                                for ch in ctrl.GetChildren():
                                    stack.append((ch, depth + 1))
                        except Exception:
                            pass
                time.sleep(0.2)
            raise TimeoutError(f"question button not found: {name}")

        def click_question(name):
            btn = find_button_in_bridge(name)
            btn.GetPattern(auto.PatternId.InvokePattern).Invoke()
            time.sleep(0.4)

        r = rpc.call("lesson.handle", {"action": "start", "title": "讲解师真实操作验收", "text": "先认识测试靶窗：两个按钮各司其职", "detail": "接下来我会把鼠标移到靶窗里的“开始演示”按钮并点击。注意看：蓝色光圈中心是真实指针，青绿色边框是目标按钮；只有两者完全对齐、窗口在最前面时，点击才会发生。", "index": 1, "total": 2, "nextText": "先看清这一页，再开始第一步"})
        assert r["ok"], r
        results["start"] = r["code"]

        r = rpc.call("teacher.step", {
            "title": "讲解师真实操作验收", "index": 1, "total": 2,
            "text": "第一步：点击“开始演示”按钮",
            "detail": "把鼠标移到靶窗中间的绿色“开始演示”按钮并单击左键。点对了，窗口中间的状态文字会从“尚未点击”变成“已点击‘开始演示’”。移动时不要抢鼠标；如果提示未对齐，我会停下，不会点错位置。",
            "target": {"window": "讲解师对齐测试靶窗", "control": "开始演示", "role": "button"},
            "action": "click", "focus": True, "checkpoint": True, "speak": False,
        }, timeout=40)
        results["step1"] = r
        assert r["ok"] and r["data"]["alignment"]["aligned"] is True, r
        assert r["data"]["awaitingFeedback"] is True, r
        time.sleep(0.6)
        snap("live-step1-question.png")
        # Verify the fixture's own text changed (real click landed on the right button).
        target_window = auto.WindowControl(searchDepth=1, Name="讲解师对齐测试靶窗")
        status_texts = []
        for ctrl in target_window.GetChildren():
            pass
        stack = [(target_window, 0)]
        while stack:
            ctrl, depth = stack.pop(0)
            try:
                if ctrl.ControlTypeName == "TextControl" and ctrl.Name:
                    status_texts.append(ctrl.Name)
                if depth < 5:
                    for ch in ctrl.GetChildren():
                        stack.append((ch, depth + 1))
            except Exception:
                pass
        results["fixtureTexts"] = status_texts
        assert any("已点击“开始演示”" in t for t in status_texts), status_texts

        # Blind advance must be rejected while the checkpoint is unanswered.
        blocked = rpc.call("teacher.step", {"title": "讲解师真实操作验收", "index": 2, "total": 2, "text": "盲讲下一步", "detail": "不应被允许", "target": {"window": "讲解师对齐测试靶窗", "control": "确认结果", "role": "button"}, "action": "move", "speak": False})
        results["blocked"] = {"ok": blocked["ok"], "code": blocked["code"]}
        assert blocked["ok"] is False and blocked["code"] == "FEEDBACK_PENDING", blocked

        q1 = r["data"]["question"]
        understood_label = next(o["label"] for o in q1["options"] if o["id"] == "understood")
        results["step1Question"] = {"question": q1["question"], "understoodLabel": understood_label}
        click_question(understood_label)
        r = rpc.call("question.wait", {"questionId": q1["id"], "timeoutMs": 2000})
        results["answer1"] = r
        assert r["ok"] and r["data"]["id"] == "understood", r

        r = rpc.call("teacher.step", {
            "title": "讲解师真实操作验收", "index": 2, "total": 2,
            "text": "第二步：点击“确认结果”按钮",
            "detail": "这一次把鼠标移到靶窗下方的“确认结果”按钮并单击。正确完成时，状态文字会变为“已点击‘确认结果’”。点完后不要急着结束，先在弹窗里告诉我：这一步你是听懂了，还是想让我换个方式再讲为什么？",
            "target": {"window": "讲解师对齐测试靶窗", "control": "确认结果", "role": "button"},
            "action": "click", "focus": True, "checkpoint": True, "speak": False,
        }, timeout=40)
        results["step2"] = r
        assert r["ok"] and r["data"]["alignment"]["aligned"] is True and r["data"]["awaitingFeedback"] is True, r
        time.sleep(0.5)
        q2 = r["data"]["question"]
        results["step2Question"] = {"question": q2["question"], "options": [o["label"] for o in q2["options"]]}
        # Exercise the second-level "where are you stuck?" popup using the wording
        # chosen by the rotating/custom question variant, not a hard-coded label.
        not_understood_label = next(o["label"] for o in q2["options"] if o["id"] == "not_understood")
        click_question(not_understood_label)
        snap("live-step2-detail-question.png")
        time.sleep(0.2)
        status = rpc.call("lesson.handle", {"action": "status"})
        detail_view = status["data"]["question"]["pending"]
        assert detail_view and detail_view["phase"] == "detail", status
        results["step2DetailQuestion"] = {"question": detail_view["question"], "options": [o["label"] for o in detail_view["options"]]}
        why_label = next(o["label"] for o in detail_view["options"] if o["id"] == "why")
        click_question(why_label)
        r = rpc.call("question.wait", {"questionId": q2["id"], "timeoutMs": 2000})
        results["answer2"] = r
        assert r["ok"] and r["data"]["id"] == "not_understood" and r["data"]["detail"]["id"] == "why", r
        end = rpc.call("lesson.handle", {"action": "end"})
        results["end"] = end["code"]
        snap("live-end.png")
        return results
    finally:
        if bridge is not None:
            try:
                if bridge.poll() is None:
                    bridge.stdin.write(json.dumps({"id": 9999, "method": "shutdown", "params": {}}) + "\n")
                    bridge.stdin.flush()
                    bridge.wait(timeout=3)
            except Exception:
                try:
                    bridge.kill()
                except Exception:
                    pass
            err = bridge.stderr.read() if bridge and bridge.stderr else ""
            if err.strip():
                print("BRIDGE STDERR:", err[-3000:], file=sys.stderr)
        try:
            target.terminate()
            target.wait(timeout=3)
        except Exception:
            try:
                target.kill()
            except Exception:
                pass
        auto.UninitializeUIAutomationInCurrentThread()


if __name__ == "__main__":
    out = main()
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
