# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Teacher operations: synchronized lyric → target → mouse → checkpoint.

This module is intentionally Qt-free. It talks to the UI through a synchronous
`ui(op, **kwargs)` callable supplied by the bridge process and returns plain
JSON-serializable dictionaries.
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Callable

from . import envcheck, i18n, targeting, winapi
from .qa import PendingQuestionError, QuestionController, QuestionError, normalize_answer
from .tts import SpeechEngine


DEFAULT_HOLD_MS = 4800
DEFAULT_MOVE_MS = 520
POINTER_TOLERANCE_PX = 2
POINT_TOLERANCE_PX = 3

# Natural ways a teacher checks understanding. Semantic ids stay stable for
# teacher_check; the wording rotates when the model does not write a fresh,
# step-specific question. A real teacher does not repeat one sentence forever.
CHECKPOINT_VARIANTS = (
    {
        "question": "这一步跟上我的节奏了吗？哪里还觉得绕，直接点给我看。",
        "hint": "不用挑“标准答案”，选最接近你现在感觉的那项就好。",
        "options": {"understood": "跟上了，往下走", "repeat": "再用个例子说一遍", "not_understood": "有点卡，想再问一下", "pause": "先停一下，我消化消化"},
        "detail_title": "卡在哪儿了？",
        "detail_question": "是哪个地方让你犹豫了？点一个最接近的，或者直接在聊天框里告诉我。",
        "detail_hint": "你只需要说出卡住的点，我来把那一小步拆开讲，或者重新指给你看。",
        "detail_footer": "想自己组织语言？选最后一项，然后在 DSH 输入框里打出来就好。",
        "detail_options": {"how": "具体动作没看明白", "why": "不清楚为什么这样做", "where": "鼠标指的位置没看清", "chat": "我打字跟你说"},
    },
    {
        "question": "刚才这个操作，换你来做有把握吗？",
        "hint": "有哪一步不踏实就点出来，我们只补那一步。",
        "options": {"understood": "有把握，继续", "repeat": "再看你演示一次", "not_understood": "有点没底，想问一下", "pause": "等会儿，我先看看"},
        "detail_title": "没底的在哪一步？",
        "detail_question": "是手不知道怎么动，还是没搞清这样做的目的？告诉我就行。",
        "detail_hint": "别担心问得细，越具体我越能对准你的卡点。",
        "detail_footer": "也可以选“我直接说”，然后在聊天框里补充。",
        "detail_options": {"how": "不知道手该怎么操作", "why": "没搞懂这样做的原因", "where": "不确定该点哪里", "chat": "我直接说"},
    },
    {
        "question": "这样讲能理解吗？要不要我把其中某个细节再展开？",
        "hint": "如果能理解就直接继续；有细节想抠，点第二或第三项。",
        "options": {"understood": "理解了，继续吧", "repeat": "展开细节再讲一遍", "not_understood": "有个细节想问", "pause": "先暂停，我想想"},
        "detail_title": "哪个细节想展开？",
        "detail_question": "挑一个你最想弄明白的细节，或者直接打字告诉我。",
        "detail_hint": "我会围绕你选的这一点补充说明，不再从头重复。",
        "detail_footer": "还有别的细节？直接选最后一个在聊天框里说。",
        "detail_options": {"how": "具体操作细节", "why": "背后的原因", "where": "界面或位置细节", "chat": "我打字问"},
    },
    {
        "question": "看到鼠标刚才指的地方了吗？这一步你感觉清楚了吗？",
        "hint": "如果刚才一晃神没看清，完全没关系，点“再演示一次”就行。",
        "options": {"understood": "看清了，继续", "repeat": "没看清，再演示一次", "not_understood": "看清了但还有疑问", "pause": "先停一下"},
        "detail_title": "哪里让你犯糊涂了？",
        "detail_question": "是位置没看清、动作没跟上，还是不明白为什么点那里？",
        "detail_hint": "选最接近的，或者直接在聊天框里描述你看到的画面。",
        "detail_footer": "选最后一项后，直接在聊天框里打字告诉我。",
        "detail_options": {"how": "动作没跟上", "why": "不知道为什么点那里", "where": "鼠标位置没看清", "chat": "我在聊天框描述"},
    },
    {
        "question": "这一步做到这里，你那边还有没有不踏实的地方？",
        "hint": "我宁可多问一句，也不想让你带着疑问往下走。",
        "options": {"understood": "踏实了，继续", "repeat": "再讲慢一点", "not_understood": "还有点不踏实", "pause": "先歇一下"},
        "detail_title": "哪里还不踏实？",
        "detail_question": "把不踏实的地方点出来，或者用一句话告诉我你担心什么。",
        "detail_hint": "不管是操作步骤、判断标准，还是位置，我都可以再说明白一点。",
        "detail_footer": "想用自己的话说？选“我来描述”，然后在聊天框里输入。",
        "detail_options": {"how": "步骤没理清", "why": "判断标准没想通", "where": "位置不确定", "chat": "我来描述"},
    },
    {
        "question": "我说明白了吗？要是还有一点含糊，我们就换个说法再来。",
        "hint": "这里没有“必须听懂”的压力，真实反馈对我最重要。",
        "options": {"understood": "说明白了，继续", "repeat": "换个说法再讲", "not_understood": "还有点含糊", "pause": "先停一停"},
        "detail_title": "含糊的地方在哪？",
        "detail_question": "是操作没记住、原因没想通，还是位置对不上？",
        "detail_hint": "点一下最接近的情况，我会换一种更直白的讲法。",
        "detail_footer": "也可以选最后一项，直接在聊天框里说。",
        "detail_options": {"how": "操作没记住", "why": "原因没想通", "where": "位置对不上", "chat": "我换个说法问你"},
    },
)

CHECKPOINT_VARIANTS_EN = (
    {
        "question": "Are you keeping up with this step? If anything feels tangled, pick the closest option.",
        "hint": "There is no “correct” answer here — choose what matches how you feel right now.",
        "options": {"understood": "Got it, keep going", "repeat": "Show another example", "not_understood": "A bit stuck, can I ask?", "pause": "Pause for a moment"},
        "detail_title": "Where did it get stuck?",
        "detail_question": "Which part made you hesitate? Pick the closest one or type it in the chat.",
        "detail_hint": "Just name the stuck point and I’ll unpack that small step or point to it again.",
        "detail_footer": "Prefer your own words? Pick the last option and type it in the DSH input.",
        "detail_options": {"how": "I missed the exact action", "why": "I don’t see why we do this", "where": "I missed where the cursor was", "chat": "I’ll type it in chat"},
    },
    {
        "question": "After that demonstration, how confident do you feel doing it yourself?",
        "hint": "Tap any step that feels shaky and we’ll shore up just that part.",
        "options": {"understood": "Confident, continue", "repeat": "Show me once more", "not_understood": "A little unsure, I have a question", "pause": "Wait, let me look first"},
        "detail_title": "Which step feels uncertain?",
        "detail_question": "Is it unclear how to move, or why we do it this way? Tell me.",
        "detail_hint": "Don’t worry about asking for detail — specifics help me aim at the real snag.",
        "detail_footer": "You can also pick “I’ll just say it” and add a note in the chat.",
        "detail_options": {"how": "I don’t know how to do the action", "why": "I don’t get the reason behind it", "where": "I’m not sure where to click", "chat": "I’ll just say it"},
    },
    {
        "question": "Does this explanation make sense? Want me to expand any detail?",
        "hint": "If it clicks, continue; to dig into a detail, pick the second or third option.",
        "options": {"understood": "Understood, continue", "repeat": "Expand the details again", "not_understood": "I have a detail question", "pause": "Pause while I think"},
        "detail_title": "Which detail should I expand?",
        "detail_question": "Pick the detail you most want to understand, or type it to me.",
        "detail_hint": "I’ll focus on the point you picked instead of repeating everything from the top.",
        "detail_footer": "Any other detail? Pick the last option and tell me in the chat.",
        "detail_options": {"how": "The exact action details", "why": "The reason behind it", "where": "The UI or position details", "chat": "I’ll type my question"},
    },
    {
        "question": "Did you see where the cursor just pointed? Does this step feel clear now?",
        "hint": "If you blinked and missed it, no problem — pick “Show me once more”.",
        "options": {"understood": "I saw it, continue", "repeat": "I missed it, show me again", "not_understood": "I saw it but still have a question", "pause": "Pause for now"},
        "detail_title": "What made it confusing?",
        "detail_question": "Was it the position, the action, or why we click there?",
        "detail_hint": "Pick the closest option or describe what you saw in the chat.",
        "detail_footer": "Pick the last option and type your description in the chat.",
        "detail_options": {"how": "I lost track of the action", "why": "I don’t know why we click there", "where": "I missed the cursor position", "chat": "I’ll describe it in chat"},
    },
    {
        "question": "At this point, is anything still feeling unsettled on your side?",
        "hint": "I’d rather ask once more than let you move on with a doubt.",
        "options": {"understood": "All clear, continue", "repeat": "Go a little slower", "not_understood": "Something still feels off", "pause": "Take a short break"},
        "detail_title": "What still feels unsettled?",
        "detail_question": "Pick the unsettling part, or tell me in one sentence what worries you.",
        "detail_hint": "Whether it’s the steps, the criteria, or the position, I can make it clearer.",
        "detail_footer": "Want your own words? Pick “I’ll describe it” and type in the chat.",
        "detail_options": {"how": "The steps aren’t clear", "why": "The decision rule isn’t clear", "where": "I’m unsure about the position", "chat": "I’ll describe it"},
    },
    {
        "question": "Did I explain that clearly? If anything is still fuzzy, we’ll try another angle.",
        "hint": "There’s no pressure to say you got it — honest feedback matters most.",
        "options": {"understood": "Crystal clear, continue", "repeat": "Say it another way", "not_understood": "Still a little fuzzy", "pause": "Let’s pause here"},
        "detail_title": "What’s still fuzzy?",
        "detail_question": "Was it the action, the reason, or the position?",
        "detail_hint": "Pick the closest one and I’ll use a more direct explanation.",
        "detail_footer": "Or pick the last option and tell me in the chat.",
        "detail_options": {"how": "I didn’t remember the action", "why": "I didn’t follow the reason", "where": "The position doesn’t match", "chat": "Ask me another way"},
    },
)


CODE_TOPIC_PATTERN = re.compile(
    r"写代码|编程|代码|程序|脚本|软件开发|前端|后端|Python|Java(?:Script)?|TypeScript|"
    r"C\+\+|C#|Golang|Go\s*语言|Rust|Node\.?js|React|Vue|算法|开发|爬虫|数据分析|机器学习|"
    r"Django|Flask|FastAPI|SQL",
    re.IGNORECASE,
)

# Specialized security / MCU / other-tool workflows keep their own toolchain and
# editor. They still go through the environment check + popup, but must NOT get
# VS Code forced into their missing list just because the wording contains
# "程序/代码". The caller can explicitly pass code=true when the task really is
# writing code in VS Code.
SPECIALIZED_TOPIC_PATTERN = re.compile(
    r"抓包|Wireshark|Fiddler|Charles|Burp(?:p)?(?:\s*Suite)?|Nmap|sqlmap|Metasploit|Kali|"
    r"渗透|网络安全|网安|Web\s*安全|安全靶场|靶场|漏洞(?:扫描|挖掘|利用|分析)?|"
    r"逆向(?:工程)?|反编译|反汇编|脱壳|调试器|二进制分析|恶意(?:代码|软件)?分析|样本分析|"
    r"IDA(?:\s*Pro)?|Ghidra|x64dbg|OllyDbg|Cheat\s*Engine|Frida|"
    r"流量分析|协议分析|网络协议|HTTPS?\s*抓包|安全审计|电子取证|"
    r"数据库(?:管理|操作)?|虚拟机|VMware|VirtualBox|Docker|Git(?:操作|使用)?|Linux(?:系统|命令|操作)?|"
    r"PowerShell|注册表|"
    r"单片机|嵌入式|Keil(?:\s*C51)?|STC-ISP|Arduino|STM32|ESP32|ESP8266|C51|烧录|串口(?:通信|调试)?|"
    r"Proteus|Multisim|FPGA|Verilog|Vivado|Quartus|PLC|梯形图|"
    r"另一个解释器|其他解释器|专用解释器|专用IDE",
    re.IGNORECASE,
)


def classify_env_topic(topic: str, code: bool | None = None) -> dict:
    """Classify a lesson/topic for the environment prompt and editor policy.

    Priority when ``code`` is omitted: specialized toolchain keywords win over
    generic coding words (e.g. "单片机写程序" uses Keil/its own IDE, not the
    VS Code coding default). An explicit ``code: true/false`` overrides that.
    """
    text = str(topic or "")
    specialized_match = bool(SPECIALIZED_TOPIC_PATTERN.search(text))
    if code is None:
        code_topic = bool(CODE_TOPIC_PATTERN.search(text)) and not specialized_match
    else:
        code_topic = bool(code)
    specialized = specialized_match and not code_topic
    # Non-code, non-technical lessons (physics, chemistry, maths, etc.) are
    # deliberately NOT gated by VS Code or an environment popup: Notepad is the
    # default live whiteboard so a computer without VS Code can still follow
    # the lesson. Only code topics use VS Code by default; specialised tools
    # keep their own toolchain.
    surface = "vscode" if code_topic else ("specialized" if specialized else "notepad")
    return {
        "kind": "code" if code_topic else ("specialized" if specialized else "general"),
        "codeTopic": code_topic,
        "specialized": specialized,
        "handsOn": bool(code_topic or specialized),
        "recommendedSurface": surface,
    }


def _ok(data: dict | None = None, message: str = "", code: str = "OK") -> dict:
    return {"ok": True, "code": code, "message": message, "data": data or {}}


def _err(code: str, message: str, data: dict | None = None) -> dict:
    return {"ok": False, "code": code, "message": message, "data": data or {}}


def _public_target(target: dict | None) -> dict | None:
    if target is None:
        return None
    if isinstance(target, dict):
        return {k: _public_target(v) for k, v in target.items() if not str(k).startswith("_")}
    if isinstance(target, list):
        return [_public_target(v) for v in target]
    return target


def _window_brief(hwnd: int) -> dict | None:
    if not hwnd or not winapi.is_window(hwnd):
        return None
    return {
        "hwnd": int(hwnd),
        "title": winapi.window_title(hwnd),
        "process": winapi.process_name(winapi.window_pid(hwnd)),
        "rect": list(winapi.get_window_rect(hwnd) or []),
    }


class InstructorService:
    def __init__(self, ui: Callable[..., dict], qa: QuestionController, tts: SpeechEngine, config: dict | None = None, root: str | None = None):
        self.ui = ui
        self.qa = qa
        self.tts = tts
        self.config = dict(config or {})
        self.root = Path(root) if root else Path(__file__).resolve().parents[1]
        self.default_hold = int(self.config.get("defaultHoldMs") or DEFAULT_HOLD_MS)
        self.default_question_timeout = int(self.config.get("questionTimeoutMs") or 120_000)
        self.checkpoint_default = bool(self.config.get("checkpointDefault", True))
        self.default_code_editor = str(self.config.get("defaultCodeEditor") or "vscode").strip()
        # Unit tests omit language and stay deterministic (zh). The real bridge
        # always receives the configured language (auto/zh/en) from the Host.
        i18n.set_language(str(self.config["language"]) if "language" in self.config else "zh")
        self.seq = 0
        self.ended_by_user = False
        self.lesson = {
            "active": False,
            "endedByUser": False,
            "title": i18n.tr("讲解师课堂", "Live instructor class"),
            "index": 0,
            "total": 0,
            "text": "",
            "detail": "",
            "nextText": "",
            "status": "待命中",
            "tone": "idle",
            "paused": False,
            "holdMs": self.default_hold,
        }
        self.last_alignment: dict | None = None
        self.last_target: dict | None = None
        self._voice_pending: str | None = None
        self._checkpoint_style_index = 0
        # Set only after the learner answers an environment popup. A new
        # coding / specialized hands-on lesson cannot start until the agent has
        # actually checked the machine, shown ask_env and read that answer.
        self.env_choice: str | None = None
        # Learner's answer to the VS Code Chinese language-pack popup
        # (install_zh_pack / keep_en). Persists for this bridge session so a
        # declined pack is not asked again on every lesson.
        self.vscode_lang_choice: str | None = None
        # Kind of the most recent ask_env topic: code / specialized / general.
        # Used after the learner answers, so specialized security/RE/MCU lessons
        # get the hands-on, plan → worked example → new practice instructions.
        self.env_topic_kind: str | None = None

    # ---- common helpers ---------------------------------------------------
    def lyric_state(self) -> dict:
        l = self.lesson
        return {
            "seq": int(self.seq),
            "title": i18n.localize_title(l.get("title")) or i18n.tr("讲解师", "Live instructor"),
            "text": l.get("text") or "",
            "detail": l.get("detail") or "",
            "nextText": l.get("nextText") or "",
            "index": int(l.get("index") or 0) or None,
            "total": int(l.get("total") or 0) or None,
            "status": i18n.localize_status(l.get("status") or "正在讲解"),
            "tone": l.get("tone") or "normal",
            "holdMs": int(l.get("holdMs") or 0),
            "paused": bool(l.get("paused", False)),
        }

    def _push_lyric(self) -> None:
        try:
            self.ui("show_lyrics", state=self.lyric_state())
        except Exception:
            pass

    def _set_lesson_status(self, status: str, tone: str, paused: bool | None = None) -> None:
        self.lesson["status"] = status
        self.lesson["tone"] = tone
        if paused is not None:
            self.lesson["paused"] = paused
        self._push_lyric()

    def _speak(self, text: str, requested: bool | None = None) -> dict:
        allow = self.tts.enabled if requested is None else bool(requested) and self.tts.enabled
        if not allow:
            self._voice_pending = None
            return {"started": False, "error": None}
        started, error = self.tts.speak(text)
        return {"started": bool(started), "error": error}

    def _env_confirm_required_result(self, profile: dict) -> dict:
        kind = profile.get("kind")
        if kind == "specialized":
            message_zh = (
                "这是网安工具/单片机等专用实操课。开始前必须先实际检查本机对应工具链与编辑器"
                "（如抓包工具 Wireshark/Fiddler/Burp，或 Keil/STC-ISP/串口驱动/对应 IDE），"
                "把真实结果传给 teacher_lesson action=ask_env 的 installed/missing，等学习者在弹窗选择后，"
                "再调用 action=start。此类主题按自己的工具链单独处理，不套用写代码默认的 VS Code；"
                "只有确实是纯写代码才传 code=true 并使用 VS Code。不要先打开任何软件。"
            )
            message_en = (
                "This is a specialized security-tools / microcontroller hands-on lesson. Before starting, inspect the real toolchain "
                "(e.g. Wireshark/Fiddler/Burp for packet capture, or Keil/STC-ISP/serial drivers/the matching IDE), pass the actual "
                "results to teacher_lesson action=ask_env as installed/missing, wait for the learner's popup choice, then call "
                "action=start. These topics keep their own toolchain and do not use the VS Code coding default; only pass code=true "
                "and use VS Code when the task really is pure code writing. Do not open any application first."
            )
        else:
            message_zh = (
                "这是编程/写代码类实操课。开始讲解或打开任何编辑器之前，必须先实际检查本机环境"
                "（至少检查 Python/对应运行时、版本以及默认编辑器 VS Code 是否已安装），"
                "把真实结果传给 teacher_lesson action=ask_env 的 topic、installed、missing；"
                "等学习者在环境弹窗里选择并通过 teacher_check 拿到答案后，再调用 action=start。"
                "写代码类默认使用 VS Code，不要先打开 IDLE、终端 REPL、记事本或其他编辑器，也不要绕到插件页。"
                "这个门禁由插件强制：没有完成环境确认会一直返回 ENV_CONFIRM_REQUIRED。"
            )
            message_en = (
                "This is a coding hands-on lesson. Before starting the lesson or opening any editor, inspect the real environment "
                "(at least the Python/runtime version and whether the default editor VS Code is installed) and pass the actual results "
                "to teacher_lesson action=ask_env as topic/installed/missing. Wait for the learner's choice in the environment popup "
                "and read it via teacher_check, then call action=start. Coding uses VS Code by default — do not open IDLE, a terminal "
                "REPL, Notepad or another editor first. The plugin enforces this gate and keeps returning ENV_CONFIRM_REQUIRED until "
                "the environment confirmation is completed."
            )
        return _err(
            "ENV_CONFIRM_REQUIRED",
            i18n.tr(message_zh, message_en),
            {"envConfirmRequired": True, "topicKind": kind},
        )

    def _guard_env_confirmation_before_start(self, *parts: object) -> dict | None:
        """Require a completed ask_env popup before a new hands-on lesson.

        Non-technical lessons (e.g. live Notepad notes for math) are unaffected.
        The confirmation is consumed when the lesson starts so every new coding /
        specialized lesson goes through the check again.
        """
        profile = classify_env_topic(" ".join(str(p or "") for p in parts))
        if profile["handsOn"] and not self.env_choice:
            return self._env_confirm_required_result(profile)
        return None

    def _guard_vscode_language(self) -> dict | None:
        """If VS Code is installed in English (no zh-hans pack), ask first.

        Only coding lessons pass through here. Once the learner has answered
        the language-pack popup (install or keep English), the choice is
        remembered for the rest of this bridge session.
        """
        if self.vscode_lang_choice:
            return None
        try:
            if not envcheck.detect_vscode():
                return None
            if envcheck.chinese_language_pack_installed():
                return None
        except Exception:
            return None
        return _err(
            "VSCODE_LANG_CONFIRM_REQUIRED",
            i18n.tr(
                "检测到 VS Code 已安装，但当前没有中文语言包（界面为英文）。开始写代码课前请先调用 teacher_lesson action=vscode_lang；插件会探测并弹出“要不要下载安装中文语言包”选择框，等学习者选完并用 teacher_check 读取（install_zh_pack / keep_en）后，再重新调用 action=start / teacher_step。不要跳过询问，也不要擅自安装。",
                "VS Code is installed without the Chinese language pack (English UI). Before starting a coding lesson, call teacher_lesson action=vscode_lang; the plugin opens a popup asking whether to install the Chinese language pack. Wait for the learner's choice via teacher_check (install_zh_pack / keep_en), then retry action=start / teacher_step. Do not skip the prompt or install without asking.",
            ),
            {"vscodeLangConfirmRequired": True},
        )

    def _guard_feedback(self) -> None:
        status = self.qa.status()
        if status.get("pending") is not None:
            raise PendingQuestionError(status["pending"])
        if status.get("pendingId"):
            raise QuestionError(
                "FEEDBACK_READY",
                f"用户已经回答了上一步的课堂确认（{status['pendingId']}）。请先调用 teacher_check 获取回答，再决定是继续、重讲还是换一种讲法。",
                {"questionId": status["pendingId"]},
            )

    def _cleanup_question_ui(self) -> None:
        try:
            self.ui("hide_question")
        except Exception:
            pass

    def _build_checkpoint_spec(self, params: dict) -> dict:
        """Pick a natural checkpoint wording; the agent may override any part.

        A custom `question`/`options`/`detailOptions` lets the model ask about
        the concrete thing it just showed (button, result, common mistake).
        Without a custom question the built-in variants rotate every step, so
        the popup and its second-level prompt never sound like one fixed macro.
        """
        variants = CHECKPOINT_VARIANTS_EN if i18n.is_english() else CHECKPOINT_VARIANTS
        variant = variants[self._checkpoint_style_index % len(variants)]
        self._checkpoint_style_index += 1
        options = dict(variant["options"])
        raw_opts = params.get("options") if isinstance(params.get("options"), dict) else {}
        for key in ("understood", "repeat", "not_understood", "pause"):
            val = raw_opts.get(key)
            if isinstance(val, str) and val.strip():
                options[key] = val.strip()[:32]
        detail_options = dict(variant["detail_options"])
        raw_detail = params.get("detailOptions") if isinstance(params.get("detailOptions"), dict) else {}
        for key in ("how", "why", "where", "chat"):
            val = raw_detail.get(key)
            if isinstance(val, str) and val.strip():
                detail_options[key] = val.strip()[:32]
        question = str(params.get("question") or "").strip() or variant["question"]
        hint = str(params.get("hint") or "").strip() or variant["hint"]
        footer = str(params.get("footer") or "").strip() or i18n.tr("也可以直接在 DSH 聊天框里告诉我你的问题。", "You can also tell me your question in the DSH chat.")
        fill_spec = None
        raw_fill = params.get("fill")
        if isinstance(raw_fill, dict):
            answers = [str(a).strip() for a in (raw_fill.get("answers") or []) if str(a).strip()]
            if not answers:
                raise QuestionError("FILL_ANSWERS_REQUIRED", i18n.tr("填空题 fill.answers 至少需要一个可接受答案。", "fill.answers needs at least one accepted answer."))
            example_spec = None
            raw_example = raw_fill.get("example")
            if raw_example is not None:
                if not isinstance(raw_example, dict) or not str(raw_example.get("prompt") or "").strip() or not str(raw_example.get("answer") or "").strip():
                    raise QuestionError("FILL_EXAMPLE_INVALID", i18n.tr(
                        "fill.example 必须是 {prompt, answer} 对象，且 prompt 和 answer 都非空。",
                        "fill.example must be an object {prompt, answer} with both non-empty.",
                    ))
                example_spec = {"prompt": str(raw_example["prompt"]).strip(), "answer": str(raw_example["answer"]).strip()}
            fill_spec = {
                "answers": answers,
                "placeholder": str(raw_fill.get("placeholder") or i18n.tr("把你的答案写在这里…", "Type your answer here…")),
                "wrong": str(raw_fill.get("wrong") or i18n.tr("还差一点，再检查一下（比如乘积、符号或括号）。", "Not quite yet — check again (product, signs, brackets).")),
            }
            if str(raw_fill.get("prompt") or "").strip():
                question = str(raw_fill["prompt"]).strip()
            if str(raw_fill.get("hint") or "").strip():
                hint = str(raw_fill["hint"]).strip()
            footer = str(params.get("footer") or i18n.tr("在输入框里写下你的答案，按回车或点“提交答案”；答错可以继续修改重试。", "Type your answer in the box and press Enter or Submit; if it’s wrong, edit and try again.")).strip()
            if example_spec is not None:
                # A worked example teaches the method; the graded practice must
                # be a new problem with a different result, never a copy of the
                # example that can be answered by simply copying its answer.
                example_answer_norm = normalize_answer(example_spec["answer"])
                probe_norm = re.sub(r"\s+", "", question.lower())
                example_prompt_norm = re.sub(r"\s+", "", example_spec["prompt"].lower())
                same_answer = any(normalize_answer(a) == example_answer_norm for a in answers)
                if probe_norm == example_prompt_norm or same_answer:
                    raise QuestionError("FILL_SAME_AS_EXAMPLE", i18n.tr(
                        "例题和填空题不能是同一题或同一个答案。请先讲清例题的解题方法，再换一道数字/条件不同的新题作为练习，让学习者根据例题方法自己算出答案并填进去，不能直接照抄例题答案。",
                        "The worked example and the graded fill-in question cannot share the same prompt or answer. Explain the example's method first, then use a new practice problem with different numbers/conditions so the learner applies the method and enters their own answer instead of copying the example.",
                    ))
                fill_spec["example"] = example_spec
        return {
            "question": question,
            "hint": hint,
            "footer": footer,
            "options": options,
            "detail_options": detail_options,
            "detail_question": variant["detail_question"],
            "detail_hint": variant["detail_hint"],
            "detail_title": variant["detail_title"],
            "detail_footer": variant["detail_footer"],
            "fill": fill_spec,
        }

    # ---- lesson controls --------------------------------------------------
    def user_closed(self) -> None:
        """Thread-safe hook invoked on the Qt thread when the learner clicks ×.

        Must not call self.ui(...): the Qt main thread is the caller. It ends
        the current lesson, resolves any blocked teacher_check waiter and marks
        the session as user-ended so later step/control/say calls are refused.
        """
        self.ended_by_user = True
        try:
            self.qa.cancel("ended_by_user")
        except Exception:
            pass
        try:
            self.tts.stop()
        except Exception:
            pass
        self.lesson.update({
            "active": False,
            "paused": False,
            "text": "",
            "detail": "",
            "nextText": "",
            "status": "已结束（用户关闭）",
            "tone": "idle",
            "endedByUser": True,
        })
        self.last_target = None
        self.last_alignment = None

    def _user_ended_result(self) -> dict:
        return _err(
            "LESSON_ENDED_BY_USER",
            i18n.tr(
                "学习者已经点击讲解窗右上角的 × 结束了本堂课。不要继续任何后续步骤，不要重新弹出讲解窗或确认框，也不要再尝试讲解；本轮到此为止，只用简短自然的话表示已结束即可（不要继续提问或答后面的内容）。",
                "The learner clicked × on the floating lesson card and ended this lesson. Do not continue any remaining steps, do not reopen the overlay or popups, and do not try to teach further. End this turn now with only a brief, natural acknowledgement such as “Okay, the lesson is over.”",
            ),
            {"lesson": self._lesson_view(), "endedByUser": True},
        )

    # ---- lesson controls --------------------------------------------------
    def handle_lesson(self, params: dict) -> dict:
        action = str((params or {}).get("action") or "").strip().lower()
        # After the learner closed a lesson with ×, asking for a fresh
        # environment confirmation begins a new lesson attempt; clear the
        # closed state so the popup answer (teacher_check) and start can proceed.
        # Every other operation stays blocked until that start.
        if action == "ask_env" and self.ended_by_user:
            self.ended_by_user = False
            self.lesson["endedByUser"] = False
        if action == "start":
            default_title = i18n.tr("讲解师课堂", "Live instructor class")
            title = str(params.get("title") or default_title).strip()[:80] or default_title
            text = str(params.get("text") or i18n.tr(f"开始讲解：{title}", f"Starting lesson: {title}")).strip()[:160]
            detail = str(params.get("detail") or i18n.tr(
                "接下来我会一步一步说明具体怎么做，并用真实鼠标指向对应位置；每一步结束后先确认你是否听懂。",
                "I’ll walk you through each step, point the real cursor at the right spot, and check whether it made sense after every step.",
            )).strip()[:900]
            blocked = self._guard_env_confirmation_before_start(title, text, detail)
            if blocked is not None:
                return blocked
            if classify_env_topic(" ".join((title, text, detail)))["codeTopic"]:
                lang_blocked = self._guard_vscode_language()
                if lang_blocked is not None:
                    return lang_blocked
            self.ended_by_user = False
            self.ui("reset_user_close")
            self.qa.cancel("replaced")
            self._cleanup_question_ui()
            self.seq += 1
            self.lesson.update({
                "active": True,
                "endedByUser": False,
                "title": title,
                "index": int(params.get("index") or 0),
                "total": int(params.get("total") or 0),
                "text": text,
                "detail": detail,
                "nextText": str(params.get("nextText") or i18n.tr("完成后先确认：这一步听懂了吗？", "After each step: did that make sense?")).strip()[:300],
                "status": "正在讲解",
                "tone": "normal",
                "paused": False,
                "holdMs": int(params.get("holdMs") or self.default_hold),
            })
            self.tts.stop()
            self.ui("annotation_set", active=False, target=None, alignment="idle")
            self.ui("lyrics_click_through", value=False)
            self._push_lyric()
            self.ui("lyrics_show")
            voice = self._speak(f"{text}。{detail}" if detail else text, params.get("speak", True))
            # The completed environment confirmation belongs to this lesson
            # start only; a later new coding/specialized lesson asks again.
            self.env_choice = None
            return _ok({"lesson": self._lesson_view(), "lyric": self.lyric_state(), "voice": voice}, i18n.tr("课堂已开始，悬浮步骤讲解卡已显示。", "Lesson started — the floating step card is visible."))
        if self.ended_by_user and action not in {"end", "dismiss", "status"}:
            return self._user_ended_result()
        if action == "ask":
            try:
                self._guard_feedback()
            except QuestionError as exc:
                return _err(exc.code, exc.message, exc.data)
            question = str(params.get("question") or "").strip()
            options = params.get("options")
            if not question:
                return _err("QUESTION_REQUIRED", i18n.tr("action=ask 需要 question。", "action=ask requires question."))
            try:
                view = self.qa.open_choice(
                    question,
                    options if isinstance(options, list) else [],
                    title=str(params.get("title") or i18n.tr("请选择", "Choose one")).strip() or i18n.tr("请选择", "Choose one"),
                    hint=str(params.get("hint") or "").strip() or None,
                    footer=str(params.get("footer") or i18n.tr("也可以直接在 DSH 聊天框里告诉我你的选择。", "You can also tell me your choice in the DSH chat.")).strip(),
                    tag=str(params.get("tag") or i18n.tr("按你的真实想法选就好", "Pick what matches how you feel")).strip(),
                    reply=params.get("reply"),
                )
            except QuestionError as exc:
                return _err(exc.code, exc.message, exc.data)
            if self.lesson.get("active"):
                self._set_lesson_status("等待你的选择", "asking", True)
            self.ui("show_question")
            return _ok({"question": view, "awaitingFeedback": True}, i18n.tr("选择弹窗已弹出；请调用 teacher_check 等待学习者选择，再按选择处理。", "Choice popup opened; call teacher_check to wait for the learner's choice before proceeding."), code="AWAITING_CHOICE")
        if action == "ask_env":
            try:
                self._guard_feedback()
            except QuestionError as exc:
                return _err(exc.code, exc.message, exc.data)
            default_topic = i18n.tr("这个实操主题", "this hands-on topic")
            topic = str(params.get("topic") or default_topic).strip()[:80] or default_topic
            raw_needs = params.get("needs") or []
            if isinstance(raw_needs, str):
                raw_needs = [raw_needs]
            if not isinstance(raw_needs, list):
                return _err("BAD_NEEDS", i18n.tr("needs 必须是环境需求字符串数组。", "needs must be an array of environment requirement strings."))
            needs = [str(item).strip() for item in raw_needs if str(item).strip()][:8]
            # Precondition: the caller must actually inspect the machine first.
            raw_installed = params.get("installed")
            raw_missing = params.get("missing")
            checked = raw_installed is not None or raw_missing is not None
            if raw_installed is not None and not isinstance(raw_installed, (list, str)):
                return _err("BAD_ENV_CHECK", i18n.tr("installed 必须是已安装组件字符串数组。", "installed must be an array of installed-component strings."))
            if raw_missing is not None and not isinstance(raw_missing, (list, str)):
                return _err("BAD_ENV_CHECK", i18n.tr("missing 必须是缺失组件字符串数组。", "missing must be an array of missing-component strings."))
            raw_code = params.get("code")
            profile = classify_env_topic(topic, raw_code)
            code_topic = profile["codeTopic"]
            specialized_topic = profile["specialized"] and raw_code is None
            editor_raw = self.default_code_editor
            editor_norm = editor_raw.lower().replace(" ", "")
            editor_label = ""
            if editor_raw and editor_norm not in {"none", "off", "false", "0"}:
                editor_label = "VS Code" if editor_norm in {"vscode", "vscode.exe"} else editor_raw
            missing_editor_label = i18n.tr(f"{editor_label}（默认编辑器）", f"{editor_label} (default editor)")
            installed_src = [raw_installed] if isinstance(raw_installed, str) else (raw_installed or [])
            missing_src = [raw_missing] if isinstance(raw_missing, str) else (raw_missing or [])
            installed = [str(item).strip() for item in installed_src if str(item).strip()][:12]
            missing = [str(item).strip() for item in missing_src if str(item).strip()][:12]
            if not checked:
                # Coding lessons (and specialised topics with an explicit needs
                # list) can rely on the plugin's own read-only probe. It checks
                # VS Code/Python (or each listed tool) on this machine; the
                # caller may still pass its own verified arrays to override.
                if code_topic or needs:
                    probed = envcheck.probe_environment(topic, needs, code_topic, editor_label, missing_editor_label)
                    installed = probed["installed"][:12]
                    missing = probed["missing"][:12]
                else:
                    return _err("ENV_CHECK_REQUIRED", i18n.tr("调用 ask_env 前必须先实际检查本机环境。写代码类可直接不传 installed/missing，让插件自动检测 VS Code/Python；其他实操课请传 needs 供插件检测，或把真实检查结果分别传进 installed 和 missing 数组（两者至少提供一个，可为空数组）。", "Before ask_env you must inspect the real machine. For coding topics the plugin can probe VS Code/Python automatically when installed/missing are omitted; for other hands-on topics pass needs for the plugin to probe, or pass actual installed and missing arrays (at least one is required and may be empty)."))
            else:
                def _has_editor(items: list[str]) -> bool:
                    lowered = [s.lower() for s in items]
                    return any("vs code" in s or "vscode" in s for s in lowered)
                if code_topic and editor_label and not _has_editor(installed + missing + needs):
                    # The caller omitted the editor from its report: verify the
                    # actual machine instead of assuming it is missing.
                    detected_editor = envcheck.detect_editor(editor_label)
                    if detected_editor:
                        installed.append(detected_editor)
                    else:
                        missing.insert(0, missing_editor_label)
            ready = len(missing) == 0
            sep = i18n.tr("；", "; ")
            installed_text = sep.join(installed)
            missing_text = sep.join(missing)
            editor_note = ""
            if code_topic and editor_label:
                editor_note = i18n.tr(
                    f"编程/写代码类默认使用 {editor_label}；缺少 {editor_label} 时会从官网下载官方安装包并启动安装向导，选“现在搭建并实操”由我协助安装，选“教我下载并配置环境”则当堂一步步带你进官网下载安装包、启动安装包并完成安装。",
                    f" Coding lessons use {editor_label} by default; if {editor_label} is missing, its official installer is downloaded and launched, or pick “Teach me to download & configure” for a step-by-step official-site download and installer walkthrough.",
                )
            elif specialized_topic:
                editor_note = i18n.tr(
                    "这类网安工具/单片机等专用场景按实际工具链单独处理，不套用写代码默认的 VS Code；若确实是在 VS Code 写代码，请显式传 code=true。",
                    " Security tools / microcontroller toolchains are handled case by case and do not use the VS Code coding default; pass code=true explicitly only when the task really is coding in VS Code.",
                )
            if ready:
                hint = i18n.tr(f"已检测通过：{installed_text}", f"Check passed: {installed_text}") if installed_text else i18n.tr("已检测：没有发现缺失组件。", "Check passed: no missing components found.")
                if needs:
                    hint += i18n.tr(f"（目标需求：{sep.join(needs)}）", f" (Requirements: {sep.join(needs)})")
                footer = i18n.tr("已先检查现有环境且未发现缺失，无需重复安装；可以直接开始实操。", "Existing environment checked with nothing missing; no reinstall needed. You can start the hands-on demo right away.")
                footer += editor_note
                options = [
                    {"id": "start_practice", "label": i18n.tr("直接开始实操", "Start hands-on now"), "style": "primary"},
                    {"id": "review_env", "label": i18n.tr("先看检测结果", "Review check results"), "style": "warm"},
                    {"id": "theory_only", "label": i18n.tr("先只讲理论", "Theory only for now")},
                    {"id": "later", "label": i18n.tr("以后再说", "Later")},
                ]
                question = i18n.tr(f"检测完成：关于「{topic}」的实操环境已经就绪，要现在开始实操演示吗？", f"Check complete: the environment for “{topic}” is ready. Start the hands-on demo now?")
                title = i18n.tr("实操环境已就绪", "Environment ready")
                tag = i18n.tr("技术实操 · 环境检查通过", "Hands-on · Environment check passed")
            else:
                installed_desc = i18n.tr(f"已检测到已安装：{installed_text}", f"Detected installed: {installed_text}") if installed_text else i18n.tr("暂未检测到已安装组件", "No installed components detected yet")
                hint = i18n.tr(f"{installed_desc}；还需准备：{missing_text}", f"{installed_desc}; still needed: {missing_text}")
                footer = i18n.tr("已先检查现有环境：只补缺少的组件，不盲目覆盖已有安装。只有选择“现在搭建并实操”或“教我下载并配置环境”后才开始相应操作；其他选择不会安装或修改环境。", "Existing environment was checked first: only missing pieces will be added, without overwriting existing installs. Work begins only if you pick “Set it up and demonstrate” or “Teach me to download and configure”; other choices do not install or change anything.")
                footer += editor_note
                options = [
                    {"id": "setup_env", "label": i18n.tr("现在搭建并实操", "Set it up and demonstrate"), "style": "primary"},
                    {"id": "guide_env", "label": i18n.tr("教我下载并配置环境", "Teach me to download & configure"), "style": "warm"},
                    {"id": "env_plan", "label": i18n.tr("先看需要装什么", "Show what's needed first")},
                    {"id": "theory_only", "label": i18n.tr("先不搭建，只讲理论", "Skip setup, theory only")},
                    {"id": "later", "label": i18n.tr("以后再说", "Later")},
                ]
                question = i18n.tr(f"检测发现「{topic}」的实操环境还缺少部分组件：要我直接搭建，还是教你下载并配置？", f"The check found missing components for “{topic}”. Should I set them up directly, or teach you how to download and configure them?")
                title = i18n.tr("实操环境准备", "Hands-on environment setup")
                tag = i18n.tr("技术实操 · 环境确认", "Hands-on · Environment check")
            try:
                view = self.qa.open_choice(
                    question,
                    options,
                    title=title,
                    hint=hint,
                    footer=footer,
                    tag=tag,
                )
            except QuestionError as exc:
                return _err(exc.code, exc.message, exc.data)
            # A fresh environment prompt needs a fresh learner answer; a stale
            # env_choice from an earlier popup must not open the start gate.
            self.env_choice = None
            self.env_topic_kind = profile["kind"]
            if self.lesson.get("active"):
                self._set_lesson_status("等待你的环境选择", "asking", True)
            self.ui("show_question")
            if ready:
                return _ok({"question": view, "awaitingFeedback": True},
                           i18n.tr("环境预检结果为已就绪，弹窗只询问是否直接开始实操；请调用 teacher_check 等待选择（start_practice / review_env / theory_only / later），不要重复安装已有环境。", "The pre-check says the environment is ready; the popup only asks whether to start hands-on work. Call teacher_check and wait for start_practice / review_env / theory_only / later; do not reinstall existing components."),
                           code="AWAITING_CHOICE")
            return _ok({"question": view, "awaitingFeedback": True},
                       i18n.tr("环境预检发现缺失组件，弹窗已给出搭建 / 教学下载配置选择；请调用 teacher_check 等待学习者选择。只有 setup_env 才由助手直接安装搭建，guide_env 则是逐步教学；其他选择不修改环境。", "The pre-check found missing components; the popup offers direct setup or step-by-step guidance. Call teacher_check. Only setup_env lets the assistant install directly; guide_env means teaching; other choices leave the environment untouched."),
                       code="AWAITING_CHOICE")
        if action == "vscode_lang":
            try:
                self._guard_feedback()
            except QuestionError as exc:
                return _err(exc.code, exc.message, exc.data)
            vscode = envcheck.detect_vscode()
            if not vscode:
                return _err(
                    "VSCODE_NOT_INSTALLED",
                    i18n.tr("尚未检测到 VS Code。请先完成 VS Code 的下载安装，再调用 action=vscode_lang 检查界面语言并询问是否安装中文语言包。", "VS Code is not installed yet. Finish downloading/installing VS Code first, then call action=vscode_lang to check its UI language and ask about the Chinese language pack."),
                    {"vscodeInstalled": False},
                )
            if envcheck.chinese_language_pack_installed():
                return _ok(
                    {"chinesePackInstalled": True, "needsPrompt": False, "vscode": vscode},
                    i18n.tr("检测到 VS Code 已安装中文语言包，无需再弹窗询问，可以继续在 VS Code 中教学。", "The Chinese language pack is already installed, so no prompt is needed; continue teaching in VS Code."),
                )
            try:
                view = self.qa.open_choice(
                    i18n.tr(
                        "检测到 VS Code 已安装，但还没有中文语言包（界面默认是英文）。要下载并安装中文语言包吗？",
                        "VS Code is installed but the Chinese language pack is not installed (the UI defaults to English). Download and install the Chinese language pack?",
                    ),
                    [
                        {"id": "install_zh_pack", "label": i18n.tr("要，安装中文语言包", "Yes, install the Chinese language pack"), "style": "primary"},
                        {"id": "keep_en", "label": i18n.tr("不用，保留英文界面", "No, keep the English UI")},
                    ],
                    title=i18n.tr("VS Code 中文语言包", "VS Code Chinese language pack"),
                    hint=i18n.tr(
                        "中文语言包是 VS Code 官方扩展 Chinese (Simplified) Language Pack（MS-CEINTL.vscode-language-pack-zh-hans）；安装后按提示重启 VS Code 即可切换到中文界面。",
                        "The Chinese language pack is the official VS Code extension Chinese (Simplified) Language Pack (MS-CEINTL.vscode-language-pack-zh-hans); restart VS Code when prompted after installation.",
                    ),
                    footer=i18n.tr(
                        "选“要，安装中文语言包”：我会带你打开扩展面板或运行安装命令，并重启 VS Code；选“不用，保留英文界面”：不安装，继续用英文界面讲解（必要时解释英文菜单）。",
                        "Choose “Yes” to install via the Extensions view or the install command and then restart VS Code; choose “No” to keep the English UI and continue with English menu names explained when needed.",
                    ),
                    tag=i18n.tr("VS Code · 语言设置", "VS Code · Language"),
                )
            except QuestionError as exc:
                return _err(exc.code, exc.message, exc.data)
            self.vscode_lang_choice = None
            if self.lesson.get("active"):
                self._set_lesson_status("等待你的选择", "asking", True)
            self.ui("show_question")
            return _ok(
                {"question": view, "awaitingFeedback": True, "chinesePackInstalled": False, "vscode": vscode},
                i18n.tr("VS Code 当前为英文且未安装中文语言包，弹窗已询问是否下载安装；请调用 teacher_check 等待学习者选择（install_zh_pack / keep_en）。", "VS Code is in English without the Chinese language pack; the popup asks whether to install it. Call teacher_check and wait for install_zh_pack / keep_en."),
                code="AWAITING_CHOICE",
            )
        if action == "say":
            try:
                self._guard_feedback()
            except QuestionError as exc:
                return _err(exc.code, exc.message, exc.data)
            text = str(params.get("text") or "").strip()
            if not text:
                return _err("TEXT_REQUIRED", i18n.tr("text 不能为空。", "text cannot be empty."))
            if len(text) > 600:
                return _err("TEXT_TOO_LONG", i18n.tr("text 最长 600 个字符；请把讲解拆成更适合歌词条的短句。", "text is limited to 600 characters; split it into shorter lines for the card."))
            detail = str(params.get("detail") if params.get("detail") is not None else self.lesson.get("detail") or "").strip()
            if len(detail) > 900:
                return _err("DETAIL_TOO_LONG", i18n.tr("detail 最长 900 个字符；请把步骤拆成更小的教学单元。", "detail is limited to 900 characters; split it into smaller teaching units."))
            started_new_lesson = not bool(self.lesson.get("active"))
            if started_new_lesson:
                blocked = self._guard_env_confirmation_before_start(params.get("title"), text, detail)
                if blocked is not None:
                    return blocked
            say_profile = classify_env_topic(" ".join(str(p or "") for p in (
                params.get("title"), text, detail,
                self.lesson.get("title") if not started_new_lesson else "",
            )))
            if say_profile["codeTopic"]:
                lang_blocked = self._guard_vscode_language()
                if lang_blocked is not None:
                    return lang_blocked
            self.seq += 1
            if started_new_lesson:
                self.lesson["active"] = True
                self.lesson["title"] = str(params.get("title") or i18n.localize_title(self.lesson.get("title")) or i18n.tr("讲解师课堂", "Live instructor class"))
            if params.get("title"):
                self.lesson["title"] = str(params["title"])[:80]
            if params.get("total") is not None:
                self.lesson["total"] = int(params.get("total") or 0)
            if params.get("index") is not None:
                self.lesson["index"] = int(params.get("index") or 0)
            self.lesson.update({
                "text": text,
                "detail": detail,
                "nextText": str(params.get("nextText") if params.get("nextText") is not None else i18n.tr("完成后先确认：这一步听懂了吗？", "After each step: did that make sense?")).strip()[:300],
                "status": str(params.get("status") or "正在讲解"),
                "tone": str(params.get("tone") or "normal"),
                "paused": False,
                "holdMs": int(params.get("holdMs") or self.default_hold),
            })
            self.ui("annotation_set", active=False, target=None, alignment="idle")
            self.ui("lyrics_click_through", value=False)
            self._push_lyric()
            self.ui("lyrics_show")
            voice = self._speak(f"{text}。{detail}" if detail else text, params.get("speak", True))
            if started_new_lesson:
                self.env_choice = None
            return _ok({"lesson": self._lesson_view(), "lyric": self.lyric_state(), "voice": voice}, i18n.tr("悬浮步骤讲解卡已更新。", "Floating step card updated."))
        if action == "pause":
            self.lesson["paused"] = True
            self._set_lesson_status("已暂停", "warning", True)
            return _ok({"lesson": self._lesson_view(), "lyric": self.lyric_state()}, i18n.tr("已暂停歌词进度。", "Narration progress paused."))
        if action == "resume":
            self.lesson["paused"] = False
            self._set_lesson_status("正在讲解", "normal", False)
            return _ok({"lesson": self._lesson_view(), "lyric": self.lyric_state()}, i18n.tr("已继续讲解。", "Narration resumed."))
        if action == "dismiss":
            dismissed = self.qa.dismiss()
            self._cleanup_question_ui()
            if self.lesson.get("active") and not self.lesson.get("paused"):
                self._set_lesson_status("正在讲解" if not dismissed else "确认已关闭", "normal" if not dismissed else "warning")
            return _ok({"dismissed": dismissed, "lesson": self._lesson_view(), "question": self.qa.status()},
                       i18n.tr("课堂确认已关闭。", "Classroom check closed.") if dismissed else i18n.tr("当前没有待回答的课堂确认。", "There is no pending classroom check."))
        if action == "end":
            self.qa.cancel("ended")
            self._cleanup_question_ui()
            self.tts.stop()
            self.lesson.update({"active": False, "paused": False, "text": "", "detail": "", "nextText": "", "status": "已结束", "tone": "idle"})
            self.ui("lyrics_click_through", value=False)
            self.ui("hide_lyrics")
            self.ui("annotation_set", active=False, target=None, alignment="idle")
            self.last_target = None
            self.env_choice = None
            return _ok({"lesson": self._lesson_view()}, i18n.tr("讲解结束，悬浮步骤讲解卡与指针高亮已关闭。", "Lesson ended — the floating card and pointer highlights are closed."))
        if action == "status":
            return _ok({
                "lesson": self._lesson_view(),
                "lyric": self.lyric_state(),
                "question": self.qa.status(),
                "alignment": self.last_alignment,
                "target": _public_target(self.last_target),
                "voice": self.tts.status(),
            })
        return _err("BAD_ACTION", "action 必须是 start | say | ask | ask_env | pause | resume | dismiss | end | status。")

    def _lesson_view(self) -> dict:
        view = dict(self.lesson)
        view["status"] = i18n.localize_status(view.get("status"))
        view["title"] = i18n.localize_title(view.get("title"))
        return view

    def set_language(self, params: dict) -> dict:
        params = params or {}
        resolved = i18n.set_language(str(params.get("language") or params.get("mode") or "auto"))
        if self.lesson.get("active"):
            self._push_lyric()
            self.ui("refresh_question")
        else:
            self.ui("refresh_welcome")
        return _ok({"language": i18n.state(), "resolved": resolved}, i18n.tr("界面语言已切换。", "Interface language switched."))

    # ---- target preparation ----------------------------------------------
    def _prepare_target(self, target_spec: dict | None, direct_point: list[int] | tuple[int, int] | None, focus: bool, action: str) -> dict:
        if target_spec and direct_point:
            raise targeting.TargetError("AMBIGUOUS_TARGET", "target 与 x/y 坐标只能提供一种，避免指针与讲解目标不一致。")
        if target_spec:
            if not isinstance(target_spec, dict):
                raise targeting.TargetError("BAD_TARGET", "target 必须是对象，例如 {\"window\":\"...\",\"control\":\"开始检测\",\"role\":\"button\"}。")
            spec = dict(target_spec)
            t = targeting.resolve_target(spec)
            if focus and action != "none":
                hwnd = int(t["window"]["hwnd"])
                if not winapi.focus_window(hwnd):
                    raise targeting.TargetError(
                        "FOCUS_FAILED",
                        f"无法把目标窗口置前：{t['window'].get('title')!r}。指针未移动、未执行点击。",
                        {"window": t["window"]},
                    )
                time.sleep(0.12)
                # The window may have moved/restored after focus; resolve again so
                # the visual highlight and pointer use the same fresh rectangle.
                try:
                    t = targeting.resolve_target(spec, prefer_hwnd=hwnd)
                except targeting.TargetError as exc:
                    raise targeting.TargetError(
                        "TARGET_LOST_AFTER_FOCUS",
                        f"窗口置前后目标消失或控件不可见：{exc.message}",
                        {"window": {"hwnd": hwnd, "title": winapi.window_title(hwnd)}},
                    ) from exc
            return t
        if direct_point:
            if len(direct_point) != 2:
                raise targeting.TargetError("BAD_POINT", "x/y 必须同时提供。")
            try:
                x, y = int(direct_point[0]), int(direct_point[1])
            except Exception as exc:
                raise targeting.TargetError("BAD_POINT", "x/y 必须是整数物理像素坐标。") from exc
            vx, vy, vw, vh = winapi.virtual_screen_rect()
            if not (vx <= x < vx + vw and vy <= y < vy + vh):
                raise targeting.TargetError("POINT_OFFSCREEN", f"坐标 ({x}, {y}) 不在当前桌面范围内。")
            return {
                "kind": "point",
                "window": None,
                "control": None,
                "rect": None,
                "point": [x, y],
                "label": f"屏幕坐标 {x},{y}",
                "spec": None,
            }
        raise targeting.TargetError("TARGET_REQUIRED", "需要提供 target（窗口/控件），或同时提供屏幕物理坐标 x、y。")

    def _verify_pointer(self, target: dict, actual: tuple[int, int]) -> dict:
        req = target["point"]
        actual_list = [int(actual[0]), int(actual[1])]
        error = max(abs(actual_list[0] - int(req[0])), abs(actual_list[1] - int(req[1])))
        vx, vy, vw, vh = winapi.virtual_screen_rect()
        on_screen = vx <= actual_list[0] < vx + vw and vy <= actual_list[1] < vy + vh
        if target.get("kind") == "point":
            pwin = winapi.top_window_at(actual_list[0], actual_list[1])
            aligned = bool(error <= POINT_TOLERANCE_PX and on_screen)
            return {
                "aligned": aligned,
                "tolerancePx": POINT_TOLERANCE_PX,
                "requested": list(req),
                "actual": actual_list,
                "errorPx": int(error),
                "onScreen": bool(on_screen),
                "insideTargetRect": None,
                "foregroundMatched": None,
                "pointerWindowMatched": None,
                "pointerWindow": _window_brief(winapi.root_window(pwin) if pwin else 0),
                "coordinateSpace": "physical-screen-pixels",
                "verificationMethod": "GetCursorPos + virtual-screen bounds",
            }
        hwnd = winapi.root_window(int(target["window"]["hwnd"]))
        l, t, r, b = [int(v) for v in target["rect"]]
        inside = bool(l <= actual_list[0] <= r and t <= actual_list[1] <= b)
        foreground = winapi.get_foreground_window()
        foreground_ok = foreground == hwnd
        pwin = winapi.top_window_at(actual_list[0], actual_list[1])
        pwin_root = winapi.root_window(pwin) if pwin else 0
        window_ok = pwin_root == hwnd
        aligned = bool(error <= POINTER_TOLERANCE_PX and inside and foreground_ok and window_ok and on_screen)
        return {
            "aligned": aligned,
            "tolerancePx": POINTER_TOLERANCE_PX,
            "requested": list(req),
            "actual": actual_list,
            "errorPx": int(error),
            "onScreen": bool(on_screen),
            "insideTargetRect": bool(inside),
            "targetRect": [l, t, r, b],
            "foregroundMatched": bool(foreground_ok),
            "foregroundWindow": _window_brief(foreground),
            "pointerWindowMatched": bool(window_ok),
            "pointerWindow": _window_brief(pwin_root),
            "targetWindow": _window_brief(hwnd),
            "targetKind": target.get("kind"),
            "targetLabel": target.get("label"),
            "coordinateSpace": "physical-screen-pixels",
            "verificationMethod": "GetCursorPos + UIA BoundingRectangle + GetForegroundWindow + Z-order top window at point",
        }

    def _move_and_align(self, target: dict, duration_ms: int = DEFAULT_MOVE_MS) -> tuple[dict, list[int]]:
        before = list(winapi.get_cursor_pos())
        tx, ty = int(target["point"][0]), int(target["point"][1])
        actual = winapi.move_cursor_smooth(tx, ty, duration_ms=duration_ms)
        # Closed-loop landing: if Windows/background jitter left the real cursor
        # a few pixels off after the animation, re-assert the exact target and
        # re-read before verifying. We never fudge the coordinates in the report.
        for _ in range(2):
            if max(abs(actual[0] - tx), abs(actual[1] - ty)) <= 1:
                break
            winapi.set_cursor_pos(tx, ty)
            time.sleep(0.045)
            actual = winapi.get_cursor_pos()
        alignment = self._verify_pointer(target, actual)
        alignment["seq"] = int(self.seq)
        alignment["pointerBefore"] = before
        alignment["pointerAfter"] = [int(actual[0]), int(actual[1])]
        alignment["checkedAt"] = time.time()
        return alignment, before

    # ---- high-level teaching step ----------------------------------------
    def step(self, params: dict) -> dict:
        params = params or {}
        if self.ended_by_user:
            return self._user_ended_result()
        try:
            self._guard_feedback()
        except QuestionError as exc:
            return _err(exc.code, exc.message, exc.data)
        text = str(params.get("text") or "").strip()
        if not text:
            return _err("TEXT_REQUIRED", i18n.tr("每一步都需要一句核心动作标题 text。", "Each step needs a short action headline: text."))
        if len(text) > 160:
            return _err("TEXT_TOO_LONG", i18n.tr("text 是核心动作标题，最长 160 个字符；详细做法写在 detail 里。", "text is the short action headline (max 160 chars); put the detailed how-to in detail."))
        detail_text = str(params.get("detail") or "").strip()
        if not detail_text:
            return _err("DETAIL_REQUIRED", i18n.tr("每一步都必须提供 detail：详细说明这一步具体怎么做、看哪里、做完后应出现什么结果。", "Each step must provide detail: explain exactly what to do, where to look, and what should happen after."))
        if len(detail_text) > 900:
            return _err("DETAIL_TOO_LONG", i18n.tr("detail 最长 900 个字符；请拆成更小的教学步骤。", "detail is limited to 900 characters; split it into smaller teaching steps."))
        was_active = bool(self.lesson.get("active"))
        if not was_active:
            blocked = self._guard_env_confirmation_before_start(self.lesson.get("title"), params.get("title"), text, detail_text)
            if blocked is not None:
                return blocked
        step_profile = classify_env_topic(" ".join(str(p or "") for p in (
            self.lesson.get("title"), params.get("title"), text, detail_text,
        )))
        if step_profile["codeTopic"]:
            lang_blocked = self._guard_vscode_language()
            if lang_blocked is not None:
                return lang_blocked
        action = str(params.get("action") or "").strip().lower()
        target_spec = params.get("target")
        raw_x, raw_y = params.get("x"), params.get("y")
        if (raw_x is None) != (raw_y is None):
            return _err("BAD_POINT", "x 和 y 必须同时提供。")
        direct_point = [raw_x, raw_y] if raw_x is not None and raw_y is not None else None
        if not action:
            action = "move" if (target_spec or direct_point) else "none"
        if action not in {"none", "move", "hover", "click", "double_click", "right_click", "middle_click"}:
            return _err("BAD_ACTION", "step.action 必须是 none | move | hover | click | double_click | right_click | middle_click。")
        if action != "none" and target_spec is None and direct_point is None:
            return _err("TARGET_REQUIRED", f"action={action} 需要 target 或 x/y 坐标。")

        hold_ms = int(params.get("holdMs") or self.default_hold)
        self.seq += 1
        checked = bool(params.get("checkpoint", self.checkpoint_default))
        raw_fill = params.get("fill")
        if raw_fill is not None:
            if not isinstance(raw_fill, dict) or not any(str(a).strip() for a in (raw_fill.get("answers") or [])):
                return _err("FILL_ANSWERS_REQUIRED", i18n.tr("填空题 fill 必须是对象，且 answers 至少包含一个可接受答案（字符串数组）。", "fill must be an object with a non-empty answers string array."))
            if not checked:
                return _err("FILL_NEEDS_CHECKPOINT", i18n.tr("fill 填空题需要 checkpoint=true，才能弹出输入框并等待提交。", "fill questions need checkpoint=true so the input popup can wait for submission."))
        try:
            checkpoint_spec = self._build_checkpoint_spec(params) if checked else None
        except QuestionError as exc:
            return _err(exc.code, exc.message, exc.data)
        self.lesson.update({
            "active": True,
            "title": i18n.localize_title(str(params.get("title") or self.lesson.get("title") or i18n.tr("讲解师课堂", "Live instructor class")))[:80],
            "text": text,
            "detail": detail_text,
            "nextText": str(params.get("nextText") or i18n.tr("完成后先确认：这一步听懂了吗？", "After each step: did that make sense?")).strip()[:300],
            "status": "正在讲解",
            "tone": "normal",
            "paused": False,
            "holdMs": hold_ms,
        })
        if params.get("index") is not None:
            self.lesson["index"] = int(params.get("index") or 0)
        elif not self.lesson.get("index"):
            self.lesson["index"] = 1
        if params.get("total") is not None:
            self.lesson["total"] = int(params.get("total") or 0)
        if not was_active:
            # The environment confirmation opened this lesson; consume it now.
            self.env_choice = None
        self.ui("hide_question")
        self.ui("lyrics_click_through", value=False)
        self._push_lyric()
        self.ui("lyrics_show")
        spoken = f"{text}。{detail_text}"
        if checkpoint_spec is not None:
            # Narrate the explanation and the natural check-in in one utterance,
            # so the spoken question matches the popup that opens after the action.
            spoken = f"{spoken}。{checkpoint_spec['question']}"
        voice = self._speak(spoken, params.get("speak", True))
        if self.ended_by_user:
            return self._user_ended_result()

        # Resolve the target after the learner-facing line is visible.
        try:
            target = self._prepare_target(target_spec, direct_point, bool(params.get("focus", True)), action)
        except targeting.TargetError as exc:
            self._set_lesson_status("目标定位失败", "error", False)
            self.ui("annotation_set", active=False, target=None, alignment="mismatch")
            data = {"seq": int(self.seq), "lyric": self.lyric_state(), "voice": voice, "targetError": exc.data, "code": exc.code}
            return _err(exc.code, exc.message + " 指针未移动、未执行点击。", data)

        if action == "none":
            self.ui("lyrics_click_through", value=False)
            self.ui("annotation_set", active=True, target=_public_target(target), alignment="moving")
            alignment = {
                "seq": int(self.seq),
                "aligned": None,
                "requested": None,
                "actual": list(winapi.get_cursor_pos()),
                "errorPx": None,
                "pointerBefore": list(winapi.get_cursor_pos()),
                "pointerAfter": list(winapi.get_cursor_pos()),
                "targetKind": target.get("kind"),
                "targetLabel": target.get("label"),
                "verificationMethod": "no pointer action requested (action=none)",
                "checkedAt": time.time(),
            }
            self.last_alignment = alignment
            self.last_target = _public_target(target)
            self._set_lesson_status("目标已标出 · 等待讲解", "normal", False)
            return self._finish_step(params, checked, target, alignment, action, voice, before=None, checkpoint_spec=checkpoint_spec)

        if self.ended_by_user:
            return self._user_ended_result()
        # Keep the lyric bubble from intercepting the real mouse while the
        # pointer travels and clicks through that region.
        self.ui("lyrics_click_through", value=True)
        self.ui("annotation_set", active=True, target=_public_target(target), alignment="moving")
        alignment, before = self._move_and_align(target, duration_ms=int(params.get("moveMs") or DEFAULT_MOVE_MS))
        if not alignment["aligned"]:
            self.ui("lyrics_click_through", value=False)
            self.ui("annotation_set", active=True, target=_public_target(target), alignment="mismatch")
            self.last_alignment = alignment
            self.last_target = _public_target(target)
            self._set_lesson_status("对齐失败 · 未执行点击", "error", False)
            reason_bits = []
            if alignment.get("errorPx", 0) > alignment.get("tolerancePx", 2):
                reason_bits.append(f"指针偏差 {alignment.get('errorPx')}px")
            if alignment.get("insideTargetRect") is False:
                reason_bits.append("指针不在目标矩形内")
            if alignment.get("foregroundMatched") is False:
                reason_bits.append("目标窗口不在前台")
            if alignment.get("pointerWindowMatched") is False:
                pw = (alignment.get("pointerWindow") or {}).get("title") or "未知窗口"
                reason_bits.append(f"指针下方窗口是 {pw!r}")
            reason_detail = "；".join(reason_bits) or "对齐校验未通过"
            return _err(
                "ALIGNMENT_MISMATCH",
                f"指针与目标未对齐（{reason_detail}）。已停止，未执行点击；请不要继续下一步，先重新观察窗口再试。",
                {"seq": int(self.seq), "lyric": self.lyric_state(), "voice": voice, "alignment": alignment, "target": _public_target(target), "action": action},
            )

        if self.ended_by_user:
            self.ui("lyrics_click_through", value=False)
            return self._user_ended_result()
        self.ui("annotation_set", active=True, target=_public_target(target), alignment="aligned")
        after_info: dict = {"action": action, "clicked": False}
        button, count = "left", 1
        if action == "click":
            button, count = "left", 1
        elif action == "double_click":
            button, count = "left", 2
        elif action == "right_click":
            button, count = "right", 1
        elif action == "middle_click":
            button, count = "middle", 1
        if action in {"click", "double_click", "right_click", "middle_click"}:
            winapi.mouse_click(button, count)
            time.sleep(0.14 if count == 1 else 0.20)
            after_info.update({"clicked": True, "button": button, "count": count})
        elif action == "hover":
            hover_ms = max(100, min(int(params.get("hoverMs") or 700), 5000))
            time.sleep(hover_ms / 1000.0)
            after_info["hoveredMs"] = hover_ms
        self.ui("lyrics_click_through", value=False)
        pointer_after = list(winapi.get_cursor_pos())
        after_info["pointerAfter"] = pointer_after
        after_info["foregroundAfter"] = _window_brief(winapi.get_foreground_window())
        if target.get("window"):
            hwnd = winapi.root_window(int(target["window"]["hwnd"]))
            after_info["targetExistsAfter"] = winapi.is_window(hwnd)
        else:
            after_info["targetExistsAfter"] = None
        alignment["pointerAfter"] = pointer_after
        alignment["clicked"] = after_info["clicked"]
        self.last_alignment = alignment
        self.last_target = _public_target(target)
        # Keep the outline only if the target survived the action.
        overlay_target = _public_target(target) if after_info.get("targetExistsAfter") is not False else None
        self.ui("annotation_set", active=True, target=overlay_target, alignment="aligned")
        self._set_lesson_status("已对齐" + ("并点击" if after_info["clicked"] else ""), "success", False)
        return self._finish_step(params, checked, target, alignment, action, voice, before=before, after_info=after_info, checkpoint_spec=checkpoint_spec)

    def _finish_step(self, params: dict, checked: bool, target: dict, alignment: dict, action: str, voice: dict, before, after_info: dict | None = None, checkpoint_spec: dict | None = None) -> dict:
        if self.ended_by_user:
            return self._user_ended_result()
        data = {
            "seq": int(self.seq),
            "lyric": self.lyric_state(),
            "action": action,
            "alignment": alignment,
            "target": _public_target(target),
            "voice": voice,
            "awaitingFeedback": False,
            "question": None,
        }
        if after_info is not None:
            data["after"] = after_info
        if checked:
            spec = checkpoint_spec or self._build_checkpoint_spec(params)
            view = self.qa.open(
                spec.get("question"),
                hint=spec.get("hint"),
                footer=spec.get("footer"),
                index=int(self.lesson.get("index") or 0) or None,
                total=int(self.lesson.get("total") or 0) or None,
                title=self.lesson.get("title") or "课堂确认",
                options=spec.get("options"),
                detail_options=spec.get("detail_options"),
                detail_question=spec.get("detail_question"),
                detail_hint=spec.get("detail_hint"),
                detail_title=spec.get("detail_title"),
                detail_footer=spec.get("detail_footer"),
                fill=spec.get("fill"),
            )
            self.lesson["status"] = "等待课堂确认"
            self.lesson["tone"] = "asking"
            self._push_lyric()
            self.ui("show_question")
            data["question"] = view
            data["awaitingFeedback"] = True
            data["message"] = "已对齐并完成本步；课堂确认弹窗已弹出。下一步前必须先调用 teacher_check 等待回答。"
            return _ok(data, data["message"], code="AWAITING_FEEDBACK")
        self.lesson["status"] = "本步完成"
        self.lesson["tone"] = "success"
        self._push_lyric()
        data["message"] = "已对齐并完成本步（未启用课堂确认）。"
        return _ok(data, data["message"])

    # ---- waiting for a learner's answer ----------------------------------
    def check(self, params: dict) -> dict:
        params = params or {}
        if self.ended_by_user:
            self._cleanup_question_ui()
            return self._user_ended_result()
        qid = params.get("questionId")
        timeout_ms = params.get("timeoutMs")
        if timeout_ms is None:
            timeout_ms = self.default_question_timeout
        try:
            timeout_ms = max(200, min(int(timeout_ms), 600_000))
        except Exception:
            timeout_ms = self.default_question_timeout
        try:
            answer = self.qa.wait(str(qid) if qid else None, timeout_ms)
        except QuestionError as exc:
            return _err(exc.code, exc.message, exc.data)
        self._cleanup_question_ui()
        if self.ended_by_user or answer.get("id") == "ended_by_user":
            return self._user_ended_result()
        if answer.get("timedOut"):
            if self.lesson.get("active"):
                self._set_lesson_status("等待你的回答", "warning", True)
            return _ok(answer, i18n.tr(
                "学习者没有在限定时间内完成弹窗确认。请用自然口语在聊天里针对刚讲的内容追问（不要机械复读固定句），并等待用户输入；不要继续下一步。",
                "The learner did not finish the popup confirmation in time. Ask a natural, content-specific follow-up in the chat (no fixed phrase), wait for their reply, and do not advance yet.",
            ), code="TIMEOUT")
        aid = str(answer.get("id") or "")
        if aid in {"ended", "cancelled", "replaced"}:
            return _ok(answer, i18n.tr("课堂确认已取消。", "Classroom check cancelled."), code="CANCELLED")
        if aid == "understood" and answer.get("correct") is True:
            if self.lesson.get("active"):
                self._set_lesson_status("填空正确 · 可以继续", "success", False)
            return _ok(answer, i18n.tr(
                f"学习者填空题作答正确：{answer.get('input', '')}（第 {answer.get('attempts', 1)} 次提交）。可以进入下一步，先具体肯定他答对的地方，再继续讲解。",
                f"The learner answered the fill-in correctly: {answer.get('input', '')} (submission {answer.get('attempts', 1)}). You may move on; first acknowledge specifically what they got right.",
            ), code="ANSWERED")
        messages = {
            "understood": i18n.tr(
                "学习者已确认听懂，可以进入下一步；仍需根据其后续问题调整讲解。",
                "The learner confirmed they understood and may continue. Still adapt to any follow-up questions.",
            ),
            "repeat": i18n.tr(
                "学习者要求再讲一遍。不要进入下一步：换一种说法或重新指出位置，然后再次课堂确认。",
                "The learner asked to see it again. Do not advance: explain another way or point again, then check in again.",
            ),
            "not_understood": i18n.tr(
                f"学习者还有疑问（{((answer.get('detail') or {}).get('label') or '未具体说明')}）。不要进入下一步：先针对这个疑问解释；若需要更具体信息，请直接在聊天中追问。",
                f"The learner still has a question ({((answer.get('detail') or {}).get('label') or 'not specified')}). Do not advance: explain that point first, and ask in the chat if you need specifics.",
            ),
            "pause": i18n.tr(
                "学习者选择先暂停。停止推进步骤，等待对方准备好后再继续。",
                "The learner chose to pause. Stop advancing and wait until they are ready.",
            ),
        }
        env_messages = {
            "setup_env": i18n.tr(
                "学习者同意现在搭建实操环境。先检查已有环境、版本和占用情况，优先复用已有工具；不要盲目覆盖、全局安装或改动无关项目。缺 VS Code 时先说明将做什么，然后打开官网 https://code.visualstudio.com/Download 获取官方 Windows 安装包（不要用第三方下载站），下载完成后启动安装包并按安装向导完成安装，勾选 Add to PATH / Open with Code，安装后启动 VS Code 验证版本。安装/改配置的每一步都要用 teacher_step 指向真实按钮或位置并等待确认，失败时停下解释。写代码类默认在 VS Code 中演示和操作；网安抓包、单片机等专用主题使用各自工具链/IDE（如 Wireshark、Keil、STC-ISP），不套用 VS Code 默认。",
                "The learner agreed to set up the environment now. Inspect what already exists, reuse existing tools where possible, and avoid blind overwrites/global installs or touching unrelated projects. If VS Code is missing, briefly explain the plan, open the official page https://code.visualstudio.com/Download and get the official Windows installer (no third-party download sites), launch the downloaded installer, complete the setup wizard, keep Add to PATH / Open with Code enabled, then launch VS Code and verify its version. Point at each real button/position with teacher_step and wait for confirmation; stop and explain on failure. Coding lessons use VS Code by default; security packet-capture and microcontroller topics keep their own toolchains/IDEs (e.g. Wireshark, Keil, STC-ISP) instead of the VS Code default.",
            ),
            "guide_env": i18n.tr(
                "学习者选择“教我下载并配置环境”：请当堂一步步教如何下载、安装和配置，先确认操作系统、已有软件、版本和磁盘需求。缺 VS Code 时按这个顺序带做：1）打开浏览器进 VS Code 官网 https://code.visualstudio.com/Download；2）指出 Windows 的 User Installer（x64）下载按钮，让学习者点击下载；3）打开“下载”文件夹确认 .exe 安装包已下载完成；4）双击/右击打开安装包启动安装向导；5）逐步讲解并让学习者勾选接受协议、保持默认位置与组件、勾选 Add to PATH 和 Open with Code，点击“安装”并等待完成；6）启动 VS Code 验证能正常打开。每一步都用 teacher_step 指向真实按钮/输入位置，teacher_check 确认后再继续，并检查每步结果、解释为什么这样做。其他缺失组件也优先官方来源或明确可靠途径。未经确认不要下载未知来源或改动无关环境。写代码类默认在 VS Code 中演示和操作；网安抓包、单片机等专用主题使用各自工具链/IDE（如 Wireshark、Keil、STC-ISP），不套用 VS Code 默认。",
                "The learner chose “Teach me to download & configure”. Teach the download, install and configuration step by step on the spot: confirm OS, existing software, versions and disk needs first. If VS Code is missing, walk through this exact order: 1) open https://code.visualstudio.com/Download in the browser; 2) point out the Windows User Installer (x64) download button and have the learner click it; 3) open the Downloads folder and confirm the .exe installer finished downloading; 4) double-click / open the installer to launch the setup wizard; 5) explain and have the learner accept the agreement, keep the default location/components, keep Add to PATH and Open with Code checked, click Install and wait for completion; 6) launch VS Code and verify it opens. Point at every real button/input with teacher_step, wait for teacher_check confirmation before continuing, check each result and explain why. Other missing components use official or clearly trustworthy sources too. Do not fetch unknown sources or touch unrelated environments without confirmation. Coding lessons use VS Code by default; security packet-capture and microcontroller topics keep their own toolchains/IDEs (e.g. Wireshark, Keil, STC-ISP) instead of the VS Code default.",
            ),
            "start_practice": i18n.tr(
                "环境预检已通过，学习者选择直接开始实操。不要再安装或重装已有环境；按计划开始现场实操演示，并用 teacher_step 逐步讲解、等待确认。写代码类默认在 VS Code 中演示和操作；网安抓包、单片机等专用主题使用各自工具链/IDE（如 Wireshark、Keil、STC-ISP），不套用 VS Code 默认。",
                "The environment pre-check passed and the learner chose to start hands-on work. Do not reinstall anything; begin the live hands-on demonstration, teaching step by step with teacher_step and waiting for confirmation. Coding lessons use VS Code by default; security packet-capture and microcontroller topics keep their own toolchains/IDEs (e.g. Wireshark, Keil, STC-ISP) instead of the VS Code default.",
            ),
            "review_env": i18n.tr(
                "学习者想先看已有环境的检测结果。把已检测到的组件及版本说明给学习者，解释为何不需要重复安装，再询问是否开始实操。",
                "The learner wants to review the check first. Explain which components and versions were detected and why no reinstall is needed, then ask whether to start the hands-on demo.",
            ),
            "env_plan": i18n.tr(
                "学习者想先了解环境要求。请先列出需要安装的软件、版本、用途、大致占用和步骤，不要立即安装；等学习者确认再决定是否调用 teacher_lesson action=ask_env 重新选择。",
                "The learner wants to see the requirements first. List the software, versions, purpose, approximate footprint and steps; do not install yet. After they confirm, call teacher_lesson action=ask_env again to choose.",
            ),
            "theory_only": i18n.tr(
                "学习者选择暂不搭建环境：不要安装、卸载或修改任何系统/项目配置；继续理论讲解或仅做模拟演示。",
                "The learner chose not to set up the environment: do not install, uninstall or modify any system/project settings; continue with theory or a simulated demo only.",
            ),
            "later": i18n.tr(
                "学习者选择以后再搭建环境：现在不要安装或修改环境，先结束本阶段。",
                "The learner chose to set up later: do not install or modify anything now; wrap up this stage.",
            ),
        }
        post_vscode = i18n.tr(
            "【安装 VS Code 后必做】1）调用 teacher_lesson action=vscode_lang 检查界面语言：若为英文且未装中文语言包，插件会弹窗让学习者选择要不要下载安装中文语言包（扩展 ID：MS-CEINTL.vscode-language-pack-zh-hans）；选“要”则带学习者打开 VS Code 扩展面板搜索 Chinese (Simplified) Language Pack 安装，或执行 code --install-extension MS-CEINTL.vscode-language-pack-zh-hans，安装后按提示重启/重新加载 VS Code；选“不用”则保留英文界面，不要擅自安装。2）剩下的 Python 环境：已有可用 Python 就检查版本并配置 VS Code 使用该 Python 解释器（必要时安装官方 Python 扩展）；缺少 Python 时，搭建模式由我直接下载官方安装包并安装配置 Python、勾选 Add python.exe to PATH、验证 python --version 并在 VS Code 中选好解释器；教学模式则弹窗/逐步带学习者到官网 python.org 下载安装包、启动安装包、按向导勾选 Add python.exe to PATH、验证版本并配置 VS Code；若还需学习者在“由我直接配置”和“教我一步步做”之间选择，调用 teacher_lesson action=ask_env 或 action=ask 弹窗确认。",
            "After VS Code is installed: 1) call teacher_lesson action=vscode_lang to check the UI language. If it is English without the Chinese pack, the plugin opens a popup asking whether to install the official Chinese language pack (extension ID MS-CEINTL.vscode-language-pack-zh-hans); if Yes, guide the learner through the Extensions view or run code --install-extension MS-CEINTL.vscode-language-pack-zh-hans, then restart/reload VS Code as prompted; if No, keep English and do not install it. 2) For the Python environment: if a working Python exists, verify its version and configure VS Code to use that interpreter (installing the official Python extension if needed); if Python is missing, in setup mode install/configure Python directly from the official installer (check Add python.exe to PATH, verify python --version, select the interpreter in VS Code), while in guide mode walk the learner step by step through downloading from python.org, launching the installer, checking Add python.exe to PATH, verifying the version and configuring VS Code; if the learner still needs to choose between “configure it for me” and “teach me step by step”, open a popup with teacher_lesson action=ask_env or action=ask.",
        )
        post_vscode += i18n.tr(
            " 3）代码演示不要只写不跑：每写到可运行的小段就实际运行并展示真实输出，遇到报错一起读错误并修正，再与学习者互动（让其预测输出、改一个值、回答填空题或自己运行确认）。同时必须教学习者在 VS Code 里怎样运行这一段/这一行代码并说明快捷键：先在扩展市场安装官方 Python 扩展并选好解释器；运行当前选中行/选区用 Shift+Enter（在 Python 交互窗口运行）；运行当前整个文件用 Ctrl+F5（Run Without Debugging），或点右上角 ▷ 运行按钮；也可以按 Ctrl+` 打开集成终端，进入文件所在文件夹输入 python 文件名.py 后回车。每一步用 teacher_step 指向真实按钮/菜单并等确认，再展示运行结果。",
            " 3) Never only display code without running it: actually run each small runnable piece, show the real output, read/fix errors together, and interact with the learner (predict output, change a value, answer a fill-in or run it). Also teach how to run the line/code inside VS Code and state the shortcuts: install the official Python extension and select an interpreter; run the selected line/selection with Shift+Enter (in the Python interactive window); run the whole file with Ctrl+F5 (Run Without Debugging) or the ▷ Run button at top right; or press Ctrl+` to open the integrated terminal, cd to the file folder and run python filename.py. Point at real buttons/menus with teacher_step and wait for confirmation before showing the result.",
        )
        if self.env_topic_kind == "specialized":
            post_vscode += i18n.tr(
                " 【专用技术实操：上手做、讲方案、例题演示、再出新练习】抓包、逆向工程、网络安全、单片机等课程不能只讲概念或让学习者自己看：必须实际启动并操作对应软件（Wireshark/Fiddler/Burp、Ghidra/x64dbg/IDA/Frida、Keil/STC-ISP 等）进行现场演示。1）先说明方案：目标、工具、每个阶段做什么、预期观察到的现象和结果；2）用一道完整例题边操作边讲解：teacher_step 指向真实菜单/按钮/输入区并等待确认，展示真实抓到的包/反汇编结果/寄存器/串口输出等并解释为什么；3）再给一道与例题条件/样本/数值不同的新练习题（或填空），让学习者先预测、自己动手操作或填答案，再实际验证并纠正；不能把例题本身当成练习题，不能直接照抄例题答案（fill.example 校验同样适用）；4）每一步确认并互动，出问题一起读错误/现象并排查。",
                " [Specialized hands-on tech: operate it, explain the plan, demonstrate an example, then set a new exercise] Packet capture, reverse engineering, security, MCU and similar lessons must not be theory-only or left for the learner to figure out: actually launch and operate the real tools (Wireshark/Fiddler/Burp, Ghidra/x64dbg/IDA/Frida, Keil/STC-ISP, etc.) live. 1) First state the plan: goal, tools, phases, expected observations/results. 2) Walk through one complete worked example while operating the tool: point at real menus/buttons/input areas with teacher_step, wait for confirmation, show the real captured packets / disassembly / registers / serial output and explain why. 3) Then give a new practice problem (or fill-in) with different conditions/samples/numbers from the example; have the learner predict, operate it themselves or enter an answer, then verify and correct it. Never use the example itself as the graded exercise and never let the learner copy the example answer (the fill.example validation applies here too). 4) Confirm at each step, interact, and debug errors/observations together.",
            )
        for key in ("setup_env", "guide_env", "start_practice"):
            env_messages[key] += post_vscode
        if aid in env_messages:
            # Remember that the learner actually answered the environment
            # popup; this is what opens the start gate for the next lesson.
            self.env_choice = aid
            if self.lesson.get("active"):
                if aid == "start_practice":
                    self._set_lesson_status("环境就绪 · 开始实操", "success", False)
                elif aid == "review_env":
                    self._set_lesson_status("先看检测结果", "warning", True)
                elif aid == "setup_env":
                    self._set_lesson_status("准备搭建环境", "warning", True)
                elif aid == "guide_env":
                    self._set_lesson_status("教学下载配置环境", "warning", True)
                elif aid == "env_plan":
                    self._set_lesson_status("先看环境要求", "warning", True)
                elif aid == "theory_only":
                    self._set_lesson_status("暂不搭建 · 理论继续", "success", False)
                else:
                    self._set_lesson_status("环境搭建暂缓", "warning", True)
            return _ok(answer, env_messages[aid], code="ANSWERED")
        if aid in {"install_zh_pack", "keep_en"}:
            self.vscode_lang_choice = aid
            if self.lesson.get("active"):
                if aid == "install_zh_pack":
                    self._set_lesson_status("准备搭建环境", "warning", True)
                else:
                    self._set_lesson_status("已收到选择", "success", False)
            if aid == "install_zh_pack":
                return _ok(answer, i18n.tr(
                    "学习者同意下载安装 VS Code 中文语言包。请通过扩展面板搜索并安装 Chinese (Simplified) Language Pack for Visual Studio Code（扩展 ID：MS-CEINTL.vscode-language-pack-zh-hans），或运行 code --install-extension MS-CEINTL.vscode-language-pack-zh-hans；安装后按提示重启/重新加载 VS Code，确认界面变为中文。安装过程用 teacher_step 指向真实按钮/输入位置并等待确认。之后继续处理 Python 环境：已有就配置解释器，缺少则按学习者的选择由我配置或一步步教学。",
                    "The learner agreed to install the VS Code Chinese language pack. Install the official Chinese (Simplified) Language Pack via the Extensions view or run code --install-extension MS-CEINTL.vscode-language-pack-zh-hans, then restart/reload VS Code as prompted and confirm the UI is Chinese. Point at real controls/inputs with teacher_step and wait for confirmation. Afterwards continue with the Python environment: use the existing interpreter or follow the learner's choice to configure Python for them or teach step by step.",
                ), code="ANSWERED")
            return _ok(answer, i18n.tr(
                "学习者选择保留 VS Code 英文界面，不要安装中文语言包。后续用英文界面名称/快捷键教学，并在需要时解释英文菜单的含义。接着处理 Python 环境：已有就配置解释器，缺少则按学习者的选择由我配置或一步步教学。",
                "The learner chose to keep the English VS Code UI. Do not install the Chinese language pack. Continue referring to English menu names/shortcuts and explain them when needed. Next handle the Python environment: use the existing interpreter or follow the learner's choice to configure Python or teach step by step.",
            ), code="ANSWERED")
        if aid == "followup":
            # The learner sent a free-text closing question instead of picking
            # a note option yet: answer it first, then ask about notes again.
            if self.lesson.get("active"):
                self._set_lesson_status("学习者还有问题", "warning", True)
            question_text = answer.get("followupText") or answer.get("message") or ""
            return _ok(answer, i18n.tr(
                f"学习者没有选择笔记处理，而是留下了一个问题：{question_text}。请先在聊天里认真回答这个问题；回答完后再次调用 teacher_lesson action=ask 询问笔记保留/删除（或先保留不动）。不要擅自删除笔记。",
                f"The learner did not choose a notes option yet and left a question: {question_text}. Answer it properly in the chat first; then call teacher_lesson action=ask again about keeping/deleting notes (or keep them untouched). Do not delete notes on your own.",
            ), code="ANSWERED")
        if aid not in messages:
            # Generic decision popup (e.g. keep/delete notes, A/B/C choices).
            if self.lesson.get("active"):
                self._set_lesson_status("已收到选择", "success", False)
            note = i18n.tr(
                f"学习者的选择是：{answer.get('label') or aid}（id={aid}）。请严格按这个选择继续处理；涉及删除、保存等动作前先核对目标对象。",
                f"The learner chose: {answer.get('label') or aid} (id={aid}). Follow that choice exactly; verify the target before any delete/save action.",
            )
            extra = answer.get("followupText") or answer.get("message")
            if extra:
                note += i18n.tr(
                    f" 另外，学习者还留下来一个问题：{extra}。请先在聊天里认真回答这个问题，再按上述选择处理笔记；删除前确认只关闭本次新建的记事本标签，不要动原有文件。",
                    f" They also left a question: {extra}. Answer it in the chat first, then handle the notes according to the choice; when deleting, close only the Notepad tab created for this lesson without touching existing files.",
                )
            return _ok(answer, note, code="ANSWERED")
        if aid == "understood":
            self._set_lesson_status("已确认 · 可以继续", "success", False)
        elif aid == "repeat":
            self._set_lesson_status("学习者要求再讲一遍", "warning", True)
        elif aid == "not_understood":
            self._set_lesson_status("学习者还有疑问", "warning", True)
        elif aid == "pause":
            self._set_lesson_status("已暂停", "warning", True)
        return _ok(answer, messages.get(aid, i18n.tr("已收到学习者反馈。", "Learner feedback received.")), code="ANSWERED")

    # ---- low-level computer control --------------------------------------
    def control(self, params: dict) -> dict:
        params = params or {}
        if self.ended_by_user:
            return self._user_ended_result()
        action = str(params.get("action") or "").strip().lower()
        try:
            if action == "screen_info":
                fg = winapi.get_foreground_window()
                return _ok({"screen": winapi.screen_info(), "foreground": _window_brief(fg), "voice": self.tts.status()})
            if action == "list_windows":
                ws = targeting.list_windows(
                    query=params.get("query") or params.get("window"),
                    process=params.get("process"),
                    limit=int(params.get("limit") or 40),
                )
                return _ok({"windows": ws})
            if action == "inspect_window":
                spec = params.get("target") if isinstance(params.get("target"), dict) else {
                    "window": params.get("window") or "",
                    "process": params.get("process") or "",
                }
                info = targeting.inspect_window(spec, max_controls=int(params.get("limit") or 80))
                info["window"].pop("className", None)
                return _ok(info)
            if action == "cursor_pos":
                x, y = winapi.get_cursor_pos()
                hwnd = winapi.top_window_at(x, y)
                return _ok({"cursor": [x, y], "window": _window_brief(hwnd), "screen": winapi.screen_info()})
            if action == "wait":
                ms = max(0, min(int(params.get("durationMs") or 0), 10_000))
                time.sleep(ms / 1000.0)
                return _ok({"waitedMs": ms})
            if action == "key":
                key = str(params.get("key") or "").strip()
                if not key:
                    return _err("KEY_REQUIRED", "action=key 需要 key。")
                winapi.press_key(key)
                return _ok({"key": key})
            if action == "hotkey":
                keys = params.get("keys")
                if not keys:
                    return _err("KEYS_REQUIRED", "action=hotkey 需要 keys，例如 [\"ctrl\",\"l\"]。")
                sent = winapi.hotkey(keys)
                return _ok({"keys": sent})
            if action == "type_text":
                text = str(params.get("text") or "")
                if len(text) > 2000:
                    return _err("TEXT_TOO_LONG", "单次 type_text 最长 2000 个字符。")
                winapi.type_text(text)
                return _ok({"typedCharacters": len(text)})
            if action == "screenshot":
                return self._screenshot()
            if action in {"move", "hover", "click", "double_click", "right_click", "middle_click", "drag", "scroll"}:
                return self._pointer_control(action, params)
            return _err("BAD_ACTION", "action 不受支持。")
        except targeting.TargetError as exc:
            return _err(exc.code, exc.message, exc.data)
        except Exception as exc:
            return _err("CONTROL_ERROR", f"{type(exc).__name__}: {exc}")

    def _pointer_control(self, action: str, params: dict) -> dict:
        target_spec = params.get("target")
        raw_x, raw_y = params.get("x"), params.get("y")
        direct_point = [raw_x, raw_y] if raw_x is not None and raw_y is not None else None
        if (raw_x is not None) != (raw_y is not None):
            return _err("BAD_POINT", "x 和 y 必须同时提供。")
        if target_spec is None and direct_point is None:
            return _err("TARGET_REQUIRED", f"action={action} 需要 target 或 x/y 坐标。")
        focus = bool(params.get("focus", True))
        target = self._prepare_target(target_spec, direct_point, focus, action)
        self.ui("lyrics_click_through", value=True)
        self.ui("annotation_set", active=True, target=_public_target(target), alignment="moving")
        try:
            alignment, before = self._move_and_align(target, duration_ms=int(params.get("moveMs") or DEFAULT_MOVE_MS))
            if not alignment["aligned"]:
                self.ui("annotation_set", active=True, target=_public_target(target), alignment="mismatch")
                self.last_alignment = alignment
                self.ui("lyrics_click_through", value=False)
                return _err("ALIGNMENT_MISMATCH", "指针没有与目标对齐，未执行后续输入动作。", {"alignment": alignment, "target": _public_target(target)})
            self.ui("annotation_set", active=True, target=_public_target(target), alignment="aligned")
            result: dict = {"alignment": alignment, "target": _public_target(target), "action": action, "pointerBefore": before}
            if action == "drag":
                to_x, to_y = params.get("toX"), params.get("toY")
                if to_x is None or to_y is None:
                    return _err("TO_POINT_REQUIRED", "action=drag 需要 toX、toY。")
                button = str(params.get("button") or "left")
                winapi.mouse_down(button)
                try:
                    end = winapi.move_cursor_smooth(int(to_x), int(to_y), duration_ms=int(params.get("dragMs") or 650))
                finally:
                    winapi.mouse_up(button)
                result.update({"from": alignment["requested"], "to": [int(end[0]), int(end[1])], "requestedTo": [int(to_x), int(to_y)], "button": button})
                return _ok(result, "拖动完成。")
            if action == "scroll":
                notches = int(params.get("amount") if params.get("amount") is not None else params.get("notches") or 0)
                winapi.mouse_scroll(notches)
                result["notches"] = notches
                return _ok(result, f"已滚动 {notches} 格。")
            button, count = "left", 1
            if action == "click":
                button, count = str(params.get("button") or "left"), 1
            elif action == "double_click":
                button, count = "left", 2
            elif action == "right_click":
                button, count = "right", 1
            elif action == "middle_click":
                button, count = "middle", 1
            if action in {"click", "double_click", "right_click", "middle_click"}:
                winapi.mouse_click(button, count)
                time.sleep(0.12)
                result.update({"clicked": True, "button": button, "count": count})
                result["foregroundAfter"] = _window_brief(winapi.get_foreground_window())
            elif action == "hover":
                ms = max(100, min(int(params.get("hoverMs") or 700), 5000))
                time.sleep(ms / 1000.0)
                result["hoveredMs"] = ms
            return _ok(result, "指针已对齐并完成动作。")
        finally:
            self.ui("lyrics_click_through", value=False)

    def _screenshot(self) -> dict:
        from PIL import ImageGrab
        folder = self.root / "runtime" / "screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"screenshot-{time.strftime('%Y%m%d-%H%M%S')}-{int(time.time() * 1000) % 1000:03d}.png"
        image = ImageGrab.grab(all_screens=True)
        image.save(path)
        return _ok({"path": str(path), "width": image.width, "height": image.height}, "已保存整屏截图（包含讲解师悬浮层）。")

    # ---- lifecycle / dispatch --------------------------------------------
    def shutdown(self) -> dict:
        try:
            self.qa.cancel("ended")
            self.tts.cleanup()
            self.ui("hide_question")
            self.ui("hide_lyrics")
            self.ui("annotation_set", active=False, target=None, alignment="idle")
            self.ui("shutdown")
        except Exception:
            pass
        return _ok({"shutdown": True})

    def dispatch(self, method: str, params: dict | None = None) -> dict:
        params = params or {}
        try:
            if method == "ping":
                return _ok({"pong": True, "screen": winapi.screen_info(), "lesson": self._lesson_view(), "question": self.qa.status(), "voice": self.tts.status()})
            if method == "lesson.handle":
                return self.handle_lesson(params)
            if method == "teacher.step":
                return self.step(params)
            if method == "question.wait":
                return self.check(params)
            if method == "control.perform":
                return self.control(params)
            if method == "language.set":
                return self.set_language(params)
            if method == "shutdown":
                return self.shutdown()
            return _err("UNKNOWN_METHOD", f"未知 bridge 方法: {method}")
        except targeting.TargetError as exc:
            return _err(exc.code, exc.message, exc.data)
        except QuestionError as exc:
            return _err(exc.code, exc.message, exc.data)
        except Exception as exc:
            return _err("BRIDGE_ERROR", f"{type(exc).__name__}: {exc}")
