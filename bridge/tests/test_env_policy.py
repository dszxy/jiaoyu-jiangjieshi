"""Environment-gate and default-editor policy tests (VS Code vs specialised tools)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge.qa import QuestionController, QuestionError  # noqa: E402
from bridge.service import InstructorService, classify_env_topic  # noqa: E402
from bridge.tts import SpeechEngine  # noqa: E402


class FakeUi:
    def __init__(self):
        self.ops = []

    def __call__(self, op, **kwargs):
        self.ops.append((op, kwargs))
        return {"ok": True}


def make_service(config: dict | None = None):
    ui = FakeUi()
    qa = QuestionController()
    cfg = {"checkpointDefault": True, "questionTimeoutMs": 1000, "voice": False}
    cfg.update(config or {})
    svc = InstructorService(ui, qa, SpeechEngine(False), config=cfg, root=str(ROOT))
    return svc, ui, qa


class EnvironmentPolicyTests(unittest.TestCase):
    def test_coding_start_say_and_step_blocked_until_env_popup_answered(self):
        svc, ui, qa = make_service()
        start = svc.handle_lesson({
            "action": "start", "title": "Python 基础第一课：输出与变量",
            "text": "开始 Python 第一课", "detail": "今天学 print 和变量", "speak": False,
        })
        self.assertEqual(start["code"], "ENV_CONFIRM_REQUIRED")
        self.assertEqual(ui.ops, [])
        self.assertFalse(svc.lesson["active"])
        # say / step must not bypass the gate by implicitly starting the lesson.
        say = svc.handle_lesson({"action": "say", "text": "print 输出文字", "detail": "Python 基础", "speak": False})
        self.assertEqual(say["code"], "ENV_CONFIRM_REQUIRED")
        self.assertFalse(svc.lesson["active"])
        step = svc.step({"text": "写第一行 Python", "detail": "在编辑器里输入 print", "speak": False})
        self.assertEqual(step["code"], "ENV_CONFIRM_REQUIRED")
        self.assertEqual(svc.seq, 0)

        with mock.patch("bridge.envcheck.detect_vscode", return_value=None), \
                mock.patch("bridge.envcheck.detect_python", return_value="Python 3.14.0"):
            env = svc.handle_lesson({"action": "ask_env", "topic": "Python 基础（写代码）"})
        self.assertTrue(env["ok"])
        self.assertEqual(env["code"], "AWAITING_CHOICE")
        view = env["data"]["question"]
        self.assertEqual(view["title"], "实操环境准备")
        self.assertIn("Python 3.14.0", view["hint"])
        self.assertIn("VS Code（默认编辑器）", view["hint"])
        self.assertIn("官方安装包", view["footer"])
        self.assertIn("启动安装向导", view["footer"])
        self.assertIn("教我下载并配置环境", view["footer"])
        self.assertEqual([o["id"] for o in view["options"]], ["setup_env", "guide_env", "env_plan", "theory_only", "later"])
        qa.choose("guide_env")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertEqual(check["data"]["id"], "guide_env")
        self.assertIn("https://code.visualstudio.com/Download", check["message"])
        self.assertIn("下载", check["message"])
        self.assertIn("安装包", check["message"])
        self.assertIn("启动安装向导", check["message"])
        self.assertIn("Add to PATH", check["message"])
        self.assertEqual(svc.env_choice, "guide_env")

        with mock.patch("bridge.service.envcheck.detect_vscode", return_value="VS Code"), \
                mock.patch("bridge.service.envcheck.chinese_language_pack_installed", return_value=True):
            started = svc.handle_lesson({
                "action": "start", "title": "Python 基础第一课：输出与变量",
                "text": "开始 Python 第一课", "detail": "今天学 print 和变量", "speak": False,
            })
        self.assertTrue(started["ok"])
        self.assertTrue(svc.lesson["active"])
        self.assertIsNone(svc.env_choice)
        # A new coding lesson needs a new environment confirmation.
        again = svc.handle_lesson({"action": "start", "title": "Python 第二课", "text": "继续", "detail": "写函数", "speak": False})
        self.assertEqual(again["code"], "ENV_CONFIRM_REQUIRED")

    def test_coding_auto_probe_ready_with_detected_vscode_and_python(self):
        svc, _, qa = make_service()
        with mock.patch("bridge.envcheck.detect_vscode", return_value="VS Code 1.105.1"), \
                mock.patch("bridge.envcheck.detect_python", return_value="Python 3.14.0"):
            env = svc.handle_lesson({"action": "ask_env", "topic": "Python 基础"})
        self.assertTrue(env["ok"])
        view = env["data"]["question"]
        self.assertEqual(view["title"], "实操环境已就绪")
        self.assertIn("VS Code 1.105.1", view["hint"])
        self.assertIn("Python 3.14.0", view["hint"])
        self.assertIn("默认使用 VS Code", view["footer"])
        self.assertEqual([o["id"] for o in view["options"]], ["start_practice", "review_env", "theory_only", "later"])
        qa.choose("start_practice")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        self.assertEqual(check["data"]["id"], "start_practice")
        self.assertEqual(svc.env_choice, "start_practice")
        with mock.patch("bridge.service.envcheck.detect_vscode", return_value="VS Code"), \
                mock.patch("bridge.service.envcheck.chinese_language_pack_installed", return_value=True):
            started = svc.handle_lesson({
                "action": "start", "title": "Python 基础", "text": "开始", "detail": "print 和变量", "speak": False,
            })
        self.assertTrue(started["ok"])

    def test_coding_caller_omitted_editor_is_probed_not_assumed_missing(self):
        svc, _, qa = make_service()
        with mock.patch("bridge.envcheck.detect_editor", return_value="VS Code 1.105.1"):
            env = svc.handle_lesson({
                "action": "ask_env", "topic": "Python 基础",
                "installed": ["Python 3.12.14"], "missing": [],
            })
        view = env["data"]["question"]
        self.assertEqual(view["title"], "实操环境已就绪")
        self.assertIn("VS Code 1.105.1", view["hint"])
        self.assertNotIn("还需准备", view["hint"])
        qa.dismiss()

    def test_specialized_security_and_mcu_do_not_force_vscode_but_explicit_code_true_does(self):
        svc, _, qa = make_service()
        # Packet capture tool (Wireshark) uses its own toolchain.
        r = svc.handle_lesson({
            "action": "ask_env", "topic": "网络安全抓包实战（Wireshark）",
            "needs": ["Wireshark"], "installed": ["Wireshark 4.2"], "missing": [],
        })
        view = r["data"]["question"]
        self.assertEqual(view["title"], "实操环境已就绪")
        self.assertIn("Wireshark 4.2", view["hint"])
        self.assertNotIn("VS Code（默认编辑器）", view["hint"])
        self.assertIn("不套用写代码默认的 VS Code", view["footer"])
        qa.dismiss()
        # MCU programming with another IDE/interpreter stays on Keil/STC-ISP toolchain.
        r2 = svc.handle_lesson({
            "action": "ask_env", "topic": "51 单片机写程序", "needs": ["Keil C51", "STC-ISP"],
            "installed": ["Keil C51 9.60"], "missing": ["STC-ISP"],
        })
        view2 = r2["data"]["question"]
        self.assertEqual(view2["title"], "实操环境准备")
        self.assertIn("还需准备：STC-ISP", view2["hint"])
        self.assertNotIn("VS Code", view2["hint"])
        self.assertIn("不套用写代码默认的 VS Code", view2["footer"])
        qa.dismiss()
        # A specialised topic with no caller arrays and no needs still requires a real check.
        unchecked = svc.handle_lesson({"action": "ask_env", "topic": "51 单片机写程序"})
        self.assertEqual(unchecked["code"], "ENV_CHECK_REQUIRED")
        # Explicit code=true opts a Python packet-capture scripting lesson into the VS Code coding rule.
        with mock.patch("bridge.envcheck.detect_editor", return_value=None):
            r3 = svc.handle_lesson({
                "action": "ask_env", "topic": "Python 抓包脚本", "code": True,
                "installed": ["Python 3.12.14"], "missing": [],
            })
        view3 = r3["data"]["question"]
        self.assertIn("VS Code（默认编辑器）", view3["hint"])
        self.assertIn("默认使用 VS Code", view3["footer"])

    def test_non_code_science_lessons_use_notepad_without_env_gate(self):
        # Physics / chemistry / maths: Notepad live whiteboard, no VS Code
        # requirement and no environment popup gate.
        profile = classify_env_topic("物理化学 · 理想气体状态方程")
        self.assertEqual(profile["kind"], "general")
        self.assertFalse(profile["handsOn"])
        self.assertEqual(profile["recommendedSurface"], "notepad")
        self.assertEqual(classify_env_topic("Python 基础")["recommendedSurface"], "vscode")
        self.assertEqual(classify_env_topic("51 单片机写程序")["recommendedSurface"], "specialized")
        svc, ui, qa = make_service()
        start = svc.handle_lesson({
            "action": "start", "title": "物理化学 · 理想气体状态方程",
            "text": "在记事本里推导 pV=nRT", "detail": "先用记事本写下公式和各符号含义，再代入计算。",
            "speak": False,
        })
        self.assertTrue(start["ok"])
        self.assertTrue(svc.lesson["active"])
        self.assertIsNone(svc.env_choice)
        # No environment popup was opened for this non-code lesson.
        self.assertFalse(any(op == "show_question" for op, _ in ui.ops))
        # The next non-code lesson can also start without any env confirmation.
        again = svc.handle_lesson({
            "action": "start", "title": "物理 · 牛顿第二定律",
            "text": "在记事本里写 F=ma", "detail": "用记事本现场推导公式。",
            "speak": False,
        })
        self.assertTrue(again["ok"])

    def test_vscode_english_ui_language_pack_popup_and_gate(self):
        svc, ui, qa = make_service()
        with mock.patch("bridge.service.envcheck.detect_vscode", return_value="VS Code"), \
                mock.patch("bridge.service.envcheck.detect_python", return_value="Python 3.14.0"), \
                mock.patch("bridge.service.envcheck.chinese_language_pack_installed", return_value=False):
            env = svc.handle_lesson({"action": "ask_env", "topic": "Python 基础"})
            view = env["data"]["question"]
            qa.choose("start_practice")
            svc.check({"questionId": view["id"], "timeoutMs": 100})
            blocked = svc.handle_lesson({
                "action": "start", "title": "Python 基础", "text": "开始", "detail": "print 和变量", "speak": False,
            })
            self.assertEqual(blocked["code"], "VSCODE_LANG_CONFIRM_REQUIRED")
            lang = svc.handle_lesson({"action": "vscode_lang"})
            self.assertTrue(lang["ok"])
            self.assertEqual(lang["code"], "AWAITING_CHOICE")
            lview = lang["data"]["question"]
            self.assertEqual(lview["title"], "VS Code 中文语言包")
            self.assertIn("中文语言包", lview["question"])
            self.assertEqual([o["id"] for o in lview["options"]], ["install_zh_pack", "keep_en"])
            qa.choose("install_zh_pack")
            checked = svc.check({"questionId": lview["id"], "timeoutMs": 100})
            self.assertEqual(checked["data"]["id"], "install_zh_pack")
            self.assertIn("MS-CEINTL.vscode-language-pack-zh-hans", checked["message"])
            self.assertIn("重启", checked["message"])
            self.assertIn("Python 环境", checked["message"])
            self.assertEqual(svc.vscode_lang_choice, "install_zh_pack")
            started = svc.handle_lesson({
                "action": "start", "title": "Python 基础", "text": "开始", "detail": "print 和变量", "speak": False,
            })
            self.assertTrue(started["ok"])
            # If the Chinese pack is already installed, no popup/gate is needed.
            ui2 = FakeUi()
            qa2 = QuestionController()
            svc2 = InstructorService(ui2, qa2, SpeechEngine(False), config={"questionTimeoutMs": 1000, "voice": False}, root=str(ROOT))
            with mock.patch("bridge.service.envcheck.detect_vscode", return_value="VS Code"), \
                    mock.patch("bridge.service.envcheck.chinese_language_pack_installed", return_value=True), \
                    mock.patch("bridge.service.envcheck.detect_python", return_value="Python 3.14.0"):
                env2 = svc2.handle_lesson({"action": "ask_env", "topic": "Python 基础"})
                qa2.choose("start_practice")
                svc2.check({"questionId": env2["data"]["question"]["id"], "timeoutMs": 100})
                started2 = svc2.handle_lesson({"action": "start", "title": "Python 基础", "text": "开始", "detail": "print", "speak": False})
                self.assertTrue(started2["ok"])

    def test_fill_example_and_practice_must_be_different_problems(self):
        svc, _, _ = make_service()
        with self.assertRaises(QuestionError) as ctx:
            svc._build_checkpoint_spec({"fill": {
                "answers": ["(x+2)(x+3)"], "prompt": "因式分解 x²+5x+6",
                "example": {"prompt": "因式分解 x²+5x+6", "answer": "(x+2)(x+3)"},
            }})
        self.assertEqual(ctx.exception.code, "FILL_SAME_AS_EXAMPLE")
        # New prompt text but the same answer as the example is still rejected.
        with self.assertRaises(QuestionError) as ctx2:
            svc._build_checkpoint_spec({"fill": {
                "answers": ["3"], "prompt": "新题：5-2 等于几？",
                "example": {"prompt": "解方程 x+2=5，求 x", "answer": "x=3"},
            }})
        self.assertEqual(ctx2.exception.code, "FILL_SAME_AS_EXAMPLE")
        # A genuinely new practice problem with a different answer is accepted.
        spec = svc._build_checkpoint_spec({"fill": {
            "answers": ["(x+3)(x+4)"], "prompt": "练习：因式分解 x²+7x+12",
            "hint": "仿照例题：找两个数，乘积是常数项、和是一次项系数",
            "example": {"prompt": "例题：因式分解 x²+5x+6", "answer": "(x+2)(x+3)"},
        }})
        self.assertEqual(spec["fill"]["answers"], ["(x+3)(x+4)"])
        self.assertEqual(spec["fill"]["example"]["answer"], "(x+2)(x+3)")
        self.assertNotIn("x²+5x+6", spec["question"])

    def test_specialized_computer_tech_teaches_live_plan_example_and_new_exercise(self):
        svc, ui, qa = make_service()
        r = svc.handle_lesson({
            "action": "ask_env", "topic": "逆向工程入门（x64dbg 动态调试）",
            "needs": ["x64dbg"], "installed": ["x64dbg"], "missing": [],
        })
        self.assertTrue(r["ok"])
        self.assertEqual(r["data"]["question"]["title"], "实操环境已就绪")
        qa.choose("start_practice")
        check = svc.check({"questionId": r["data"]["question"]["id"], "timeoutMs": 100})
        msg = check["message"]
        self.assertIn("实际启动并操作", msg)
        self.assertIn("先说明方案", msg)
        self.assertIn("完整例题", msg)
        self.assertIn("新练习题", msg)
        self.assertIn("不能把例题本身当成练习题", msg)
        # Specialised hands-on lesson starts only after that environment popup answer.
        started = svc.handle_lesson({
            "action": "start", "title": "逆向工程入门（x64dbg 动态调试）",
            "text": "先观察程序入口", "detail": "用 x64dbg 加载样本并观察寄存器。", "speak": False,
        })
        self.assertTrue(started["ok"])
        self.assertEqual(classify_env_topic("逆向工程入门")["kind"], "specialized")
        self.assertEqual(classify_env_topic("抓包软件实战")["kind"], "specialized")

    def test_guide_env_message_explains_official_site_download_and_installer(self):
        svc, _, qa = make_service()
        with mock.patch("bridge.envcheck.detect_vscode", return_value=None), \
                mock.patch("bridge.envcheck.detect_python", return_value="Python 3.14.0"):
            env = svc.handle_lesson({"action": "ask_env", "topic": "Python 基础"})
        view = env["data"]["question"]
        qa.choose("guide_env")
        check = svc.check({"questionId": view["id"], "timeoutMs": 100})
        msg = check["message"]
        self.assertIn("code.visualstudio.com/Download", msg)
        self.assertIn("User Installer", msg)
        self.assertIn("下载", msg)
        self.assertIn("安装包", msg)
        self.assertIn("启动安装向导", msg)
        self.assertIn("Add to PATH", msg)
        self.assertIn("启动 VS Code", msg)
        self.assertIn("Shift+Enter", msg)
        self.assertIn("Ctrl+F5", msg)
        self.assertIn("Ctrl+`", msg)
        self.assertIn("Python 环境", msg)


if __name__ == "__main__":
    unittest.main()
