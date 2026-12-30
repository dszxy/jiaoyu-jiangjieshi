"""Unit tests for the classroom feedback state machine."""
from __future__ import annotations

import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge.qa import PendingQuestionError, QuestionController, QuestionError, DEFAULT_QUESTION, normalize_answer  # noqa: E402


class QuestionControllerTests(unittest.TestCase):
    def setUp(self):
        self.qa = QuestionController()

    def test_understood_flow(self):
        view = self.qa.open("这一步听懂了吗？")
        self.assertEqual(view["phase"], "understanding")
        self.assertEqual([o["id"] for o in view["options"]], ["understood", "repeat", "not_understood", "pause"])
        self.assertTrue(self.qa.has_unanswered())
        self.assertIsNone(self.qa.choose("understood"))
        answer = self.qa.wait(view["id"], 100)
        self.assertEqual(answer["id"], "understood")
        self.assertFalse(answer["timedOut"])
        self.assertFalse(self.qa.has_unanswered())

    def test_pending_question_blocks_new_question(self):
        first = self.qa.open()
        with self.assertRaises(PendingQuestionError) as ctx:
            self.qa.open("另一个问题")
        self.assertEqual(ctx.exception.code, "FEEDBACK_PENDING")
        self.assertEqual(ctx.exception.view["id"], first["id"])

    def test_detail_phase_for_not_understood(self):
        view = self.qa.open()
        detail = self.qa.choose("not_understood")
        self.assertIsNotNone(detail)
        self.assertEqual(detail["phase"], "detail")
        self.assertEqual([o["id"] for o in detail["options"]], ["how", "why", "where", "chat"])
        # Still unanswered until a detail choice is made.
        self.assertTrue(self.qa.has_unanswered())
        self.assertIsNone(self.qa.choose("where"))
        answer = self.qa.wait(view["id"], 100)
        self.assertEqual(answer["id"], "not_understood")
        self.assertEqual(answer["detail"], {"id": "where", "label": "没看清鼠标/位置"})

    def test_invalid_choice_keeps_question_open(self):
        view = self.qa.open()
        nxt = self.qa.choose("bogus")
        self.assertEqual(nxt["id"], view["id"])
        self.assertTrue(self.qa.has_unanswered())

    def test_wait_timeout_clears_pending(self):
        view = self.qa.open()
        start = time.monotonic()
        answer = self.qa.wait(view["id"], 80)
        self.assertTrue(answer["timedOut"])
        self.assertEqual(answer["id"], "timeout")
        self.assertLess(time.monotonic() - start, 2.0)
        self.assertFalse(self.qa.has_unanswered())
        # A new step/question is allowed after the timeout was delivered.
        view2 = self.qa.open("再来一次")
        self.assertNotEqual(view["id"], view2["id"])

    def test_wait_blocks_until_click_in_another_thread(self):
        view = self.qa.open()
        result = {}

        def waiter():
            result["answer"] = self.qa.wait(view["id"], 2000)

        t = threading.Thread(target=waiter)
        t.start()
        time.sleep(0.1)
        self.assertNotIn("answer", result)
        self.qa.choose("repeat")
        t.join(timeout=2)
        self.assertEqual(result["answer"]["id"], "repeat")

    def test_already_answered_wait_returns_immediately(self):
        view = self.qa.open()
        self.qa.choose("pause")
        answer = self.qa.wait(view["id"], 5000)
        self.assertEqual(answer["id"], "pause")

    def test_wait_without_pending_raises(self):
        with self.assertRaises(QuestionError) as ctx:
            self.qa.wait(None, 100)
        self.assertEqual(ctx.exception.code, "NO_PENDING_QUESTION")

    def test_dismiss_releases_waiter(self):
        view = self.qa.open()
        result = {}

        def waiter():
            result["answer"] = self.qa.wait(view["id"], 2000)

        t = threading.Thread(target=waiter)
        t.start()
        time.sleep(0.08)
        self.assertTrue(self.qa.dismiss())
        t.join(timeout=2)
        self.assertEqual(result["answer"]["id"], "dismissed")
        self.assertFalse(self.qa.has_unanswered())

    def test_default_question_is_explicit(self):
        view = self.qa.open()
        self.assertEqual(view["question"], DEFAULT_QUESTION)

    def test_custom_labels_and_detail_wording(self):
        view = self.qa.open(
            "刚才指的那个按钮，你找到规律了吗？",
            options={"understood": "会了，继续", "not_understood": "我卡在这里"},
            detail_options={"why": "原因没想通"},
            detail_question="具体卡在哪一点？",
            detail_hint="只说你卡住的那一点。",
            detail_title="咱们拆开看",
        )
        labels = {o["id"]: o["label"] for o in view["options"]}
        self.assertEqual(labels["understood"], "会了，继续")
        self.assertEqual(labels["not_understood"], "我卡在这里")
        detail = self.qa.choose("not_understood")
        self.assertEqual(detail["question"], "具体卡在哪一点？")
        self.assertEqual(detail["title"], "咱们拆开看")
        detail_labels = {o["id"]: o["label"] for o in detail["options"]}
        self.assertEqual(detail_labels["why"], "原因没想通")
        self.qa.choose("why")
        answer = self.qa.wait(view["id"], 100)
        self.assertEqual(answer["label"], "我卡在这里")
        self.assertEqual(answer["detail"]["label"], "原因没想通")

    def test_fill_mode_retries_and_accepts_normalized_answer(self):
        view = self.qa.open(
            "填空：x²+8x+12=(x+2)(x+6)，请写出完整结果。",
            fill={"answers": ["(x+2)(x+6)", "(x+6)(x+2)"], "placeholder": "(x+?)(x+?)"},
        )
        self.assertEqual(view["mode"], "fill")
        self.assertIn("input", view)
        self.assertEqual(view["input"]["placeholder"], "(x+?)(x+?)")
        self.assertNotIn("understood", [o["id"] for o in view["options"]])
        self.assertEqual([o["id"] for o in view["options"]], ["repeat", "not_understood", "pause"])
        first = self.qa.submit_fill("(x+1)(x+12)")
        self.assertFalse(first["resolved"])
        self.assertFalse(first["correct"])
        self.assertEqual(first["attempts"], 1)
        self.assertTrue(self.qa.has_unanswered())
        blank = self.qa.submit_fill("   ")
        self.assertFalse(blank["resolved"])
        self.assertEqual(blank["attempts"], 1)  # empty input is not counted as an attempt
        self.assertEqual(self.qa.submit_fill("  (x + 6)(x + 2) " )["resolved"], True)
        answer = self.qa.wait(view["id"], 500)
        self.assertEqual(answer["id"], "understood")
        self.assertTrue(answer["correct"])
        self.assertEqual(answer["input"], "(x + 6)(x + 2)")
        self.assertEqual(answer["attempts"], 2)
        self.assertEqual(answer["mode"], "fill")

    def test_fill_help_button_still_resolves_with_attempt_info(self):
        view = self.qa.open("填空：2+2=?", fill={"answers": ["4"]})
        self.qa.submit_fill("5")
        self.assertIsNone(self.qa.choose("repeat"))
        answer = self.qa.wait(view["id"], 500)
        self.assertEqual(answer["id"], "repeat")
        self.assertEqual(answer["input"], "5")
        self.assertEqual(answer["attempts"], 1)

    def test_answer_normalization_is_forgiving_about_formatting(self):
        self.assertEqual(normalize_answer("x² + 8x + 12 = (x + 2)(x + 6)"), "(x+2)(x+6)")
        self.assertEqual(normalize_answer("（x＋6）×（x＋2）。"), "(x+6)(x+2)")
        self.assertEqual(normalize_answer("(x − 2)(x − 3)"), "(x-2)(x-3)")

    def test_generic_decision_choice_returns_selected_id(self):
        view = self.qa.open_choice(
            "今天的现场笔记要保留还是删除？",
            [
                {"id": "keep", "label": "保留笔记", "style": "primary"},
                {"id": "delete", "label": "删除笔记"},
                {"id": "later", "label": "先保留，稍后决定"},
            ],
            title="笔记处理",
            tag="请选择",
        )
        self.assertEqual(view["phase"], "choice")
        self.assertEqual([o["id"] for o in view["options"]], ["keep", "delete", "later"])
        self.assertIsNone(self.qa.choose("delete"))
        answer = self.qa.wait(view["id"], 500)
        self.assertEqual(answer["id"], "delete")
        self.assertEqual(answer["label"], "删除笔记")
        self.assertEqual(answer["phase"], "choice")

    def test_closing_reply_can_send_a_question_without_choosing_notes(self):
        view = self.qa.open_choice(
            "笔记保留还是删除？还有哪里不会也可以写下来。",
            [{"id": "keep", "label": "保留笔记"}, {"id": "delete", "label": "删除笔记"}],
            reply={"placeholder": "还有哪里不会？", "button": "发送问题"},
        )
        self.assertEqual(view["reply"], {"placeholder": "还有哪里不会？", "button": "发送问题"})
        empty = self.qa.submit_reply("   ")
        self.assertFalse(empty["resolved"])
        self.assertTrue(self.qa.has_unanswered())
        sent = self.qa.submit_reply("为什么定义域要看分母？")
        self.assertTrue(sent["resolved"])
        answer = self.qa.wait(view["id"], 100)
        self.assertEqual(answer["id"], "followup")
        self.assertEqual(answer["label"], "还有哪里不会")
        self.assertEqual(answer["message"], "为什么定义域要看分母？")
        self.assertEqual(answer["followupText"], "为什么定义域要看分母？")
        self.assertEqual(answer["mode"], "reply")

    def test_typing_a_question_then_choosing_an_option_returns_both(self):
        view = self.qa.open_choice(
            "笔记保留还是删除？",
            [{"id": "keep", "label": "保留笔记"}, {"id": "delete", "label": "删除笔记"}],
            reply=True,
        )
        self.assertIn("placeholder", view["reply"])
        self.assertIsNone(self.qa.choose("keep", text="值域我还不懂"))
        answer = self.qa.wait(view["id"], 100)
        self.assertEqual(answer["id"], "keep")
        self.assertEqual(answer["label"], "保留笔记")
        self.assertEqual(answer["followupText"], "值域我还不懂")
        self.assertEqual(answer["phase"], "choice")


if __name__ == "__main__":
    unittest.main()
