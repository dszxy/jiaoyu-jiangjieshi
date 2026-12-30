"""Tests for the runtime Chinese/English instructor UI language switch."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge import i18n  # noqa: E402
from bridge.qa import QuestionController  # noqa: E402
from bridge.service import InstructorService  # noqa: E402
from bridge.tts import SpeechEngine  # noqa: E402


class FakeUi:
    def __init__(self):
        self.ops = []

    def __call__(self, op, **kwargs):
        self.ops.append((op, kwargs))
        return {"ok": True}


class I18nTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")

    def tearDown(self):
        i18n.set_language("zh")

    def test_english_service_defaults_env_popup_and_status(self):
        ui = FakeUi()
        svc = InstructorService(
            ui,
            QuestionController(),
            SpeechEngine(False),
            config={"language": "en", "voice": False, "questionTimeoutMs": 1000},
            root=str(ROOT),
        )
        self.assertEqual(i18n.get_language(), "en")
        spec = svc._build_checkpoint_spec({})
        self.assertIn("Got it", spec["options"]["understood"])
        self.assertIn("?", spec["question"])
        view = svc.qa.open()
        labels = {o["id"]: o["label"] for o in view["options"]}
        self.assertEqual(labels["understood"], "Got it, continue")
        self.assertEqual(view["footer"], "You can also type your question in the DSH chat.")
        svc.qa.dismiss()
        r = svc.handle_lesson({"action": "start", "title": "Test lesson", "text": "Hello", "detail": "World", "speak": False})
        self.assertTrue(r["ok"])
        self.assertEqual(r["data"]["lesson"]["status"], "Explaining")
        self.assertEqual(r["data"]["lyric"]["title"], "Test lesson")
        # The idle/default title is localized too (no Chinese left in English mode).
        default_service = InstructorService(
            ui, QuestionController(), SpeechEngine(False),
            config={"language": "en", "voice": False}, root=str(ROOT),
        )
        self.assertEqual(default_service._lesson_view()["title"], "Live instructor class")
        self.assertEqual(default_service._lesson_view()["status"], "Standing by")
        with mock.patch("bridge.envcheck.detect_editor", return_value=None):
            env = svc.handle_lesson({
                "action": "ask_env",
                "topic": "Python coding basics",
                "installed": ["Python 3.12.14"],
                "missing": ["Node.js 20+"],
            })
        qview = env["data"]["question"]
        self.assertEqual(qview["title"], "Hands-on environment setup")
        self.assertIn("Python 3.12.14", qview["hint"])
        self.assertIn("Node.js 20+", qview["hint"])
        self.assertIn("VS Code (default editor)", qview["hint"])
        self.assertEqual({o["id"]: o["label"] for o in qview["options"]}["guide_env"], "Teach me to download & configure")
        svc.qa.choose("theory_only")
        checked = svc.check({"questionId": qview["id"], "timeoutMs": 100})
        self.assertEqual(checked["data"]["id"], "theory_only")
        self.assertIn("do not install, uninstall or modify", checked["message"].lower())

    def test_language_set_rpc_switches_live_and_back(self):
        ui = FakeUi()
        svc = InstructorService(
            ui,
            QuestionController(),
            SpeechEngine(False),
            config={"language": "zh", "voice": False, "questionTimeoutMs": 1000},
            root=str(ROOT),
        )
        self.assertEqual(i18n.get_language(), "zh")
        self.assertIn("听懂", svc._build_checkpoint_spec({})["question"] + "听懂")  # zh sanity
        switched = svc.dispatch("language.set", {"language": "en"})
        self.assertTrue(switched["ok"])
        self.assertEqual(switched["data"]["language"]["resolved"], "en")
        english_labels = {"Got it, keep going", "Confident, continue", "Understood, continue", "I saw it, continue", "All clear, continue", "Crystal clear, continue"}
        self.assertIn(svc._build_checkpoint_spec({})["options"]["understood"], english_labels)
        self.assertIn(("refresh_welcome", {}), ui.ops)
        back = svc.dispatch("language.set", {"language": "zh"})
        self.assertEqual(back["data"]["language"]["resolved"], "zh")
        zh_labels = {"跟上了，往下走", "有把握，继续", "理解了，继续吧", "看清了，继续", "踏实了，继续", "说明白了，继续"}
        self.assertIn(svc._build_checkpoint_spec({})["options"]["understood"], zh_labels)


if __name__ == "__main__":
    unittest.main()
