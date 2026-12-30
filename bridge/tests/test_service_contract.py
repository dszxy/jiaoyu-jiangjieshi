"""Contract tests for alignment, mandatory detailed explanation and feedback gate."""
from __future__ import annotations

import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge import winapi  # noqa: E402
from bridge.qa import QuestionController  # noqa: E402
from bridge.service import InstructorService  # noqa: E402
from bridge.tts import SpeechEngine  # noqa: E402


class FakeUi:
    def __init__(self):
        self.ops = []

    def __call__(self, op, **kwargs):
        self.ops.append((op, kwargs))
        return {"ok": True}


def make_service():
    ui = FakeUi()
    qa = QuestionController()
    svc = InstructorService(ui, qa, SpeechEngine(False), config={"checkpointDefault": True, "questionTimeoutMs": 1000, "voice": False}, root=str(ROOT))
    return svc, ui, qa


class ServiceContractTests(unittest.TestCase):
    def test_checkpoint_wording_rotates_and_accepts_custom_question(self):
        svc, _, _ = make_service()
        first = svc._build_checkpoint_spec({})
        second = svc._build_checkpoint_spec({})
        third = svc._build_checkpoint_spec({})
        self.assertEqual(len({first["question"], second["question"], third["question"]}), 3)
        self.assertNotEqual(first["detail_question"], second["detail_question"])
        custom = svc._build_checkpoint_spec({
            "question": "刚才绿色按钮和蓝色光圈对齐的那一刻，你觉得为什么要多这一步？",
            "options": {"understood": "明白了，继续", "repeat": "再演示一次"},
            "detailOptions": {"why": "原因还想再听一遍"},
        })
        self.assertTrue(custom["question"].startswith("刚才绿色按钮"))
        self.assertEqual(custom["options"]["understood"], "明白了，继续")
        self.assertEqual(custom["options"]["repeat"], "再演示一次")
        self.assertEqual(custom["detail_options"]["why"], "原因还想再听一遍")
        # A fresh question with custom wording still opens and reports that wording.
        view = svc.qa.open(custom["question"], options=custom["options"], detail_options=custom["detail_options"], detail_question=custom["detail_question"])
        self.assertEqual(view["question"], custom["question"])
        self.assertEqual({o["id"]: o["label"] for o in view["options"]}["understood"], "明白了，继续")

    def test_step_requires_detail(self):
        svc, _, _ = make_service()
        r = svc.step({"text": "核心动作", "target": {"window": "不存在的窗口"}})
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "DETAIL_REQUIRED")
        # No lyric/UI should be emitted for an invalid call.
        svc, ui, _ = make_service()
        r = svc.step({"text": "核心动作", "detail": "   ", "target": {"window": "x"}})
        self.assertEqual(r["code"], "DETAIL_REQUIRED")
        self.assertEqual(ui.ops, [])

    def test_pending_feedback_blocks_next_step_and_say(self):
        svc, _, qa = make_service()
        view = qa.open("上一步听懂了吗？")
        r = svc.step({"text": "下一步", "detail": "做法", "target": {"window": "x"}})
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "FEEDBACK_PENDING")
        self.assertEqual(r["data"]["pendingQuestion"]["id"], view["id"])
        r2 = svc.handle_lesson({"action": "say", "text": "插一句"})
        self.assertEqual(r2["code"], "FEEDBACK_PENDING")

    def test_answered_feedback_must_be_collected_before_next_step(self):
        svc, _, qa = make_service()
        view = qa.open()
        qa.choose("repeat")
        # Answered but not collected: step must direct the model to teacher_check.
        r = svc.step({"text": "下一步", "detail": "做法", "target": {"window": "x"}})
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "FEEDBACK_READY")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertTrue(check["ok"])
        self.assertEqual(check["data"]["id"], "repeat")
        self.assertEqual(check["code"], "ANSWERED")

    def test_detail_and_understood_messages_are_actionable(self):
        svc, _, qa = make_service()
        view = qa.open()
        qa.choose("not_understood")
        qa.choose("why")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertEqual(check["data"]["id"], "not_understood")
        self.assertEqual(check["data"]["detail"]["id"], "why")
        self.assertIn("不要进入下一步", check["message"])

    def test_check_timeout_closes_card_and_tells_model_to_ask_in_chat(self):
        svc, ui, qa = make_service()
        view = qa.open()
        check = svc.check({"questionId": view["id"], "timeoutMs": 50})
        self.assertTrue(check["ok"])
        self.assertEqual(check["code"], "TIMEOUT")
        self.assertTrue(check["data"]["timedOut"])
        self.assertIn(("hide_question", {}), ui.ops)
        self.assertIn("自然口语", check["message"])
        self.assertIn("聊天里", check["message"])
        self.assertIn("不要继续下一步", check["message"])

    def test_fill_spec_overrides_prompt_and_model_gets_correct_input(self):
        svc, ui, qa = make_service()
        spec = svc._build_checkpoint_spec({
            "question": "会被覆盖的问题",
            "fill": {
                "answers": ["(x+2)(x+6)", "(x+6)(x+2)"],
                "prompt": "填空：x²+8x+12=(x+__)(x+__)，写出完整结果。",
                "hint": "找乘积是12、和是8的两个数。",
                "placeholder": "(x+?)(x+?)",
                "wrong": "检查一下乘积和一次项系数。",
            },
        })
        self.assertEqual(spec["question"], "填空：x²+8x+12=(x+__)(x+__)，写出完整结果。")
        self.assertEqual(spec["hint"], "找乘积是12、和是8的两个数。")
        self.assertEqual(spec["fill"]["answers"], ["(x+2)(x+6)", "(x+6)(x+2)"])
        view = qa.open(spec["question"], fill=spec["fill"], hint=spec["hint"])
        self.assertEqual(view["mode"], "fill")
        wrong = qa.submit_fill("(x+1)(x+12)")
        self.assertFalse(wrong["resolved"])
        self.assertTrue(qa.has_unanswered())
        # Wrong answers must not produce a pending-answer that lets the lesson advance.
        r = svc.step({"text": "下一步", "detail": "做法", "target": {"window": "x"}})
        self.assertEqual(r["code"], "FEEDBACK_PENDING")
        qa.submit_fill("（x + 6）（x + 2）")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertTrue(check["ok"])
        self.assertEqual(check["data"]["id"], "understood")
        self.assertTrue(check["data"]["correct"])
        self.assertEqual(check["data"]["attempts"], 2)
        self.assertIn("填空题作答正确", check["message"])

    def test_fill_validation_happens_before_any_ui(self):
        svc, ui, _ = make_service()
        r = svc.step({"text": "填空", "detail": "写出答案", "fill": {"answers": []}, "target": {"window": "x"}})
        self.assertEqual(r["code"], "FILL_ANSWERS_REQUIRED")
        r2 = svc.step({"text": "填空", "detail": "写出答案", "fill": {"answers": ["4"]}, "checkpoint": False, "target": {"window": "x"}})
        self.assertEqual(r2["code"], "FILL_NEEDS_CHECKPOINT")
        self.assertEqual(ui.ops, [])

    def test_ask_choice_for_notes_keep_or_delete(self):
        svc, ui, qa = make_service()
        r = svc.handle_lesson({
            "action": "ask",
            "question": "今天的现场笔记要保留还是删除？",
            "options": [
                {"id": "keep", "label": "保留笔记", "style": "primary"},
                {"id": "delete", "label": "删除笔记"},
                {"id": "later", "label": "先保留，稍后决定"},
            ],
            "title": "笔记处理",
        })
        self.assertTrue(r["ok"])
        self.assertEqual(r["code"], "AWAITING_CHOICE")
        view = r["data"]["question"]
        self.assertEqual(view["phase"], "choice")
        self.assertIn(("show_question", {}), ui.ops)
        self.assertTrue(qa.has_unanswered())
        # While the choice is pending, a new step and a new ask are both blocked.
        blocked = svc.handle_lesson({"action": "ask", "question": "另一个选择", "options": ["A", "B"]})
        self.assertEqual(blocked["code"], "FEEDBACK_PENDING")
        qa.choose("delete")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertEqual(check["data"]["id"], "delete")
        self.assertEqual(check["data"]["label"], "删除笔记")
        self.assertIn("删除笔记", check["message"])

    def test_ask_with_reply_captures_question_alone_or_with_option(self):
        svc, _, qa = make_service()
        r = svc.handle_lesson({
            "action": "ask",
            "question": "笔记保留还是删除？还有哪里不会也可以写下来。",
            "options": [
                {"id": "keep", "label": "保留笔记", "style": "primary"},
                {"id": "delete", "label": "删除笔记"},
            ],
            "reply": {"placeholder": "还有哪里不会？", "button": "发送问题"},
        })
        self.assertTrue(r["ok"])
        view = r["data"]["question"]
        self.assertEqual(view["reply"]["button"], "发送问题")
        qa.submit_reply("为什么定义域要看分母？")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertEqual(check["data"]["id"], "followup")
        self.assertEqual(check["data"]["followupText"], "为什么定义域要看分母？")
        self.assertIn("先在聊天里认真回答这个问题", check["message"])
        self.assertIn("不要擅自删除笔记", check["message"])
        # If the learner types a question AND picks an option, both are returned.
        r2 = svc.handle_lesson({
            "action": "ask",
            "question": "笔记保留还是删除？",
            "options": [{"id": "keep", "label": "保留笔记"}, {"id": "delete", "label": "删除笔记"}],
            "reply": True,
        })
        view2 = r2["data"]["question"]
        qa.choose("delete", text="值域我还没懂")
        check2 = svc.check({"questionId": view2["id"], "timeoutMs": 100})
        self.assertEqual(check2["data"]["id"], "delete")
        self.assertEqual(check2["data"]["followupText"], "值域我还没懂")
        self.assertIn("删除笔记", check2["message"])
        self.assertIn("请先在聊天里认真回答这个问题", check2["message"])
        self.assertIn("值域我还没懂", check2["message"])

    def test_ask_env_requires_precheck_and_offers_choices_when_missing(self):
        svc, ui, qa = make_service()
        # Precondition: without an actual check result, no popup is created.
        unchecked = svc.handle_lesson({"action": "ask_env", "topic": "51 单片机串口实验"})
        self.assertEqual(unchecked["code"], "ENV_CHECK_REQUIRED")
        self.assertEqual(ui.ops, [])
        r = svc.handle_lesson({
            "action": "ask_env",
            "topic": "51 单片机串口实验",
            "needs": ["Keil C51", "STC-ISP", "USB 转串口驱动"],
            "installed": ["Keil C51"],
            "missing": ["STC-ISP", "USB 转串口驱动"],
        })
        self.assertTrue(r["ok"])
        self.assertEqual(r["code"], "AWAITING_CHOICE")
        view = r["data"]["question"]
        self.assertEqual(view["phase"], "choice")
        self.assertEqual(view["title"], "实操环境准备")
        self.assertIn("51 单片机串口实验", view["question"])
        self.assertIn("已检测到已安装：Keil C51", view["hint"])
        self.assertIn("还需准备：STC-ISP；USB 转串口驱动", view["hint"])
        self.assertEqual([o["id"] for o in view["options"]], ["setup_env", "guide_env", "env_plan", "theory_only", "later"])
        self.assertEqual({o["id"]: o["label"] for o in view["options"]}["guide_env"], "教我下载并配置环境")
        self.assertIn(("show_question", {}), ui.ops)
        self.assertEqual(svc.handle_lesson({"action": "ask_env", "topic": "另一门", "installed": [], "missing": []})["code"], "FEEDBACK_PENDING")
        qa.choose("setup_env")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertEqual(check["data"]["id"], "setup_env")
        self.assertIn("同意现在搭建实操环境", check["message"])
        self.assertIn("检查已有环境", check["message"])
        self.assertIn("不要盲目覆盖", check["message"])
        # env_plan / theory_only / later branches also return explicit instructions.
        for oid, needle in [("guide_env", "当堂一步步教如何下载、安装和配置"), ("env_plan", "不要立即安装"), ("theory_only", "不要安装、卸载或修改"), ("later", "不要安装或修改环境")]:
            r2 = svc.handle_lesson({"action": "ask_env", "topic": "Web 安全靶场", "installed": ["Python 3.12"], "missing": ["Burp Suite"]})
            view2 = r2["data"]["question"]
            qa.choose(oid)
            check2 = svc.check({"questionId": view2["id"], "timeoutMs": 100})
            self.assertEqual(check2["data"]["id"], oid)
            self.assertIn(needle, check2["message"])
        bad = svc.handle_lesson({"action": "ask_env", "topic": "x", "needs": {"a": 1}})
        self.assertEqual(bad["code"], "BAD_NEEDS")
        bad2 = svc.handle_lesson({"action": "ask_env", "topic": "x", "installed": {"a": 1}, "missing": []})
        self.assertEqual(bad2["code"], "BAD_ENV_CHECK")

    def test_ask_env_ready_branch_when_no_components_missing(self):
        svc, _, qa = make_service()
        r = svc.handle_lesson({
            "action": "ask_env",
            "topic": "51 单片机串口实验",
            "installed": ["Keil C51 9.60", "STC-ISP", "USB 转串口驱动"],
            "missing": [],
        })
        view = r["data"]["question"]
        self.assertEqual(view["title"], "实操环境已就绪")
        self.assertEqual(view["tag"], "技术实操 · 环境检查通过")
        self.assertIn("已经就绪", view["question"])
        self.assertIn("已检测通过：Keil C51 9.60；STC-ISP；USB 转串口驱动", view["hint"])
        self.assertEqual([o["id"] for o in view["options"]], ["start_practice", "review_env", "theory_only", "later"])
        self.assertNotIn("setup_env", [o["id"] for o in view["options"]])
        qa.choose("start_practice")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertEqual(check["data"]["id"], "start_practice")
        self.assertIn("不要再安装或重装已有环境", check["message"])
        self.assertIn("直接开始实操", check["message"])
        # Review-existing-result branch.
        r2 = svc.handle_lesson({"action": "ask_env", "topic": "Web 安全靶场", "installed": ["Burp Suite", "Python 3.12"], "missing": []})
        qa.choose("review_env")
        check2 = svc.check({"questionId": r2["data"]["question"]["id"], "timeoutMs": 100})
        self.assertEqual(check2["data"]["id"], "review_env")
        self.assertIn("检测结果", check2["message"])
        self.assertIn("不需要重复安装", check2["message"])

    def test_ask_env_uses_vscode_as_default_editor_for_code_topics(self):
        svc, _, qa = make_service()
        # Code topic + caller omitted VS Code: the plugin probes it. Simulate a
        # machine where VS Code is not installed for this branch.
        with mock.patch("bridge.envcheck.detect_editor", return_value=None):
            r = svc.handle_lesson({
                "action": "ask_env",
                "topic": "Python 爬虫入门",
                "installed": ["Python 3.12.14"],
                "missing": [],
            })
        view = r["data"]["question"]
        self.assertEqual(view["title"], "实操环境准备")
        self.assertIn("VS Code（默认编辑器）", view["hint"])
        self.assertIn("已检测到已安装：Python 3.12.14", view["hint"])
        self.assertIn("默认使用 VS Code", view["footer"])
        qa.choose("theory_only")
        svc.check({"questionId": view["id"], "timeoutMs": 100})
        # If VS Code was actually detected, the ready branch is used (no install prompt).
        r4 = svc.handle_lesson({
            "action": "ask_env",
            "topic": "Python 入门",
            "installed": ["VS Code 1.105", "Python 3.12.14"],
            "missing": [],
        })
        self.assertEqual(r4["data"]["question"]["title"], "实操环境已就绪")
        self.assertIn("VS Code 1.105", r4["data"]["question"]["hint"])
        qa.choose("later")
        svc.check({"questionId": r4["data"]["question"]["id"], "timeoutMs": 100})
        # A non-code topic keeps its own toolchain and does not get VS Code forced in.
        r2 = svc.handle_lesson({
            "action": "ask_env",
            "topic": "51 单片机串口实验",
            "needs": ["Keil C51"],
            "installed": ["Keil C51 9.60"],
            "missing": [],
        })
        self.assertNotIn("VS Code", r2["data"]["question"]["hint"])
        self.assertEqual(r2["data"]["question"]["title"], "实操环境已就绪")
        qa.choose("later")
        svc.check({"questionId": r2["data"]["question"]["id"], "timeoutMs": 100})
        # defaultCodeEditor is configurable; missing it defaults to vscode.
        ui = FakeUi()
        qa2 = QuestionController()
        svc2 = InstructorService(ui, qa2, SpeechEngine(False), config={"defaultCodeEditor": "pycharm"}, root=str(ROOT))
        with mock.patch("bridge.envcheck.detect_editor", return_value=None):
            r3 = svc2.handle_lesson({
                "action": "ask_env",
                "topic": "Java 后端项目",
                "needs": ["JDK 17"],
                "installed": ["JDK 17"],
                "missing": [],
            })
        self.assertIn("pycharm（默认编辑器）", r3["data"]["question"]["hint"])
        self.assertIn("JDK 17", r3["data"]["question"]["hint"])
        self.assertIn("默认使用 pycharm", r3["data"]["question"]["footer"])

    def test_user_close_button_ends_lesson_and_blocks_further_work(self):
        svc, ui, qa = make_service()
        r0 = svc.handle_lesson({"action": "start", "title": "关闭自检", "text": "讲解中", "detail": "详细做法", "speak": False})
        self.assertTrue(r0["ok"])
        r = svc.handle_lesson({"action": "ask", "question": "还有哪里不会？", "options": [{"id": "a", "label": "A"}]})
        view = r["data"]["question"]
        result = {}

        def waiter():
            result["check"] = svc.check({"questionId": view["id"], "timeoutMs": 3000})

        t = threading.Thread(target=waiter)
        t.start()
        time.sleep(0.1)
        svc.user_closed()  # what the card's × invokes on the Qt thread
        t.join(timeout=2)
        self.assertFalse(t.is_alive())
        check = result.get("check")
        self.assertIsNotNone(check)
        self.assertFalse(check["ok"])
        self.assertEqual(check["code"], "LESSON_ENDED_BY_USER")
        self.assertIn("本轮到此为止", check["message"])
        self.assertFalse(qa.has_unanswered())
        self.assertFalse(svc.lesson["active"])
        self.assertTrue(svc.lesson["endedByUser"])
        self.assertEqual(svc.lesson["status"], "已结束（用户关闭）")
        # After the learner closes the card, no further step/say/control/check may run.
        self.assertEqual(svc.check({"timeoutMs": 100})["code"], "LESSON_ENDED_BY_USER")
        step = svc.step({"text": "下一步", "detail": "做法", "target": {"window": "不存在的窗口"}})
        self.assertEqual(step["code"], "LESSON_ENDED_BY_USER")
        say = svc.handle_lesson({"action": "say", "text": "还要继续吗？"})
        self.assertEqual(say["code"], "LESSON_ENDED_BY_USER")
        ctrl = svc.control({"action": "move", "x": 100, "y": 100})
        self.assertEqual(ctrl["code"], "LESSON_ENDED_BY_USER")
        # Only an explicit new lesson start (a new user request) may reopen teaching.
        r2 = svc.handle_lesson({"action": "start", "title": "新课", "text": "新开始", "detail": "可以开始了吗", "speak": False})
        self.assertTrue(r2["ok"])
        self.assertFalse(svc.ended_by_user)
        self.assertFalse(svc.lesson["endedByUser"])
        self.assertIn(("reset_user_close", {}), ui.ops)

    def test_point_pointer_verification_detects_mismatch(self):
        svc, _, _ = make_service()
        target = {"kind": "point", "point": [800, 600], "rect": None, "label": "point"}
        with mock.patch.object(winapi, "virtual_screen_rect", return_value=(0, 0, 2560, 1600)), \
             mock.patch.object(winapi, "top_window_at", return_value=0):
            ok = svc._verify_pointer(target, (802, 598))
            bad = svc._verify_pointer(target, (812, 598))
        self.assertTrue(ok["aligned"])
        self.assertEqual(ok["errorPx"], 2)
        self.assertFalse(bad["aligned"])
        self.assertEqual(bad["errorPx"], 12)

    def test_window_alignment_requires_rect_foreground_and_top_window(self):
        svc, _, _ = make_service()
        target = {
            "kind": "window",
            "point": [500, 500],
            "rect": [400, 400, 600, 600],
            "label": "Fixture",
            "window": {"hwnd": 4242, "title": "Fixture"},
        }
        with mock.patch.object(winapi, "virtual_screen_rect", return_value=(0, 0, 2560, 1600)), \
             mock.patch.object(winapi, "root_window", side_effect=lambda h: h), \
             mock.patch.object(winapi, "get_foreground_window", return_value=4242), \
             mock.patch.object(winapi, "top_window_at", return_value=4242), \
             mock.patch.object(winapi, "is_window", return_value=True), \
             mock.patch.object(winapi, "window_title", return_value="Fixture"), \
             mock.patch.object(winapi, "window_pid", return_value=1), \
             mock.patch.object(winapi, "process_name", return_value="fixture.exe"), \
             mock.patch.object(winapi, "get_window_rect", return_value=(400, 400, 600, 600)):
            good = svc._verify_pointer(target, (500, 500))
            self.assertTrue(good["aligned"])
            self.assertTrue(good["insideTargetRect"])
            self.assertTrue(good["foregroundMatched"])
            self.assertTrue(good["pointerWindowMatched"])
        with mock.patch.object(winapi, "virtual_screen_rect", return_value=(0, 0, 2560, 1600)), \
             mock.patch.object(winapi, "root_window", side_effect=lambda h: h), \
             mock.patch.object(winapi, "get_foreground_window", return_value=4242), \
             mock.patch.object(winapi, "top_window_at", return_value=9999), \
             mock.patch.object(winapi, "is_window", return_value=True), \
             mock.patch.object(winapi, "window_title", return_value="覆盖窗口"), \
             mock.patch.object(winapi, "window_pid", return_value=1), \
             mock.patch.object(winapi, "process_name", return_value="cover.exe"), \
             mock.patch.object(winapi, "get_window_rect", return_value=(400, 400, 600, 600)):
            blocked = svc._verify_pointer(target, (500, 500))
            self.assertFalse(blocked["aligned"])
            self.assertFalse(blocked["pointerWindowMatched"])
            self.assertEqual(blocked["pointerWindow"]["title"], "覆盖窗口")


if __name__ == "__main__":
    unittest.main()
