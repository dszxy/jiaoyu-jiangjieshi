# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Thread-safe classroom question state machine.

The teacher may not advance blindly: opening a question blocks a second
`teacher.step` until the learner has answered it (or the question is dismissed
or times out). This module is Qt-free so it can be unit-tested in isolation.
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata
from copy import deepcopy

from . import i18n


DEFAULT_QUESTION = "这一步听懂了吗？还有哪里不会？"


def normalize_answer(text: str) -> str:
    """Normalize a short fill-in answer for forgiving local grading."""
    s = unicodedata.normalize("NFKC", str(text or "")).strip().lower()
    # Allow learners to type "x²+8x+12 = (x+2)(x+6)" or just the right side.
    if "=" in s:
        s = s.rsplit("=", 1)[-1]
    s = s.strip().strip("`$")
    s = s.replace("×", "").replace("·", "").replace("*", "").replace("−", "-").replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", "", s)
    s = s.rstrip("。.,，;；")
    return s
PHASE1_OPTIONS = [
    {"id": "understood", "label": "听懂了，继续", "style": "primary"},
    {"id": "repeat", "label": "再讲一遍", "style": ""},
    {"id": "not_understood", "label": "还有哪里不会", "style": "warm"},
    {"id": "pause", "label": "先暂停一下", "style": ""},
]
PHASE2_OPTIONS = [
    {"id": "how", "label": "这步具体怎么做", "style": "warm"},
    {"id": "why", "label": "为什么要这样做", "style": ""},
    {"id": "where", "label": "没看清鼠标/位置", "style": ""},
    {"id": "chat", "label": "我在聊天框里说", "style": "primary"},
]
LABELS = {}
LABELS.update({o["id"]: o["label"] for o in PHASE1_OPTIONS})
LABELS.update({o["id"]: o["label"] for o in PHASE2_OPTIONS})

_EN_PHASE1 = [
    {"id": "understood", "label": "Got it, continue", "style": "primary"},
    {"id": "repeat", "label": "Explain it again", "style": ""},
    {"id": "not_understood", "label": "I still have a question", "style": "warm"},
    {"id": "pause", "label": "Pause for now", "style": ""},
]
_EN_PHASE2 = [
    {"id": "how", "label": "How exactly to do it", "style": "warm"},
    {"id": "why", "label": "Why do it this way", "style": ""},
    {"id": "where", "label": "I missed where the cursor was", "style": ""},
    {"id": "chat", "label": "I'll type in chat", "style": "primary"},
]


def _phase1_options() -> list[dict]:
    return deepcopy(_EN_PHASE1 if i18n.is_english() else PHASE1_OPTIONS)


def _phase2_options() -> list[dict]:
    return deepcopy(_EN_PHASE2 if i18n.is_english() else PHASE2_OPTIONS)


def _default_question() -> str:
    return i18n.tr(DEFAULT_QUESTION, "Did that make sense? What still feels unclear?")


class QuestionError(Exception):
    def __init__(self, code: str, message: str, data: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data or {}


class PendingQuestionError(QuestionError):
    def __init__(self, view: dict):
        super().__init__(
            "FEEDBACK_PENDING",
            "上一步的课堂确认还没有回答。先调用 teacher_check 等待用户点击，或用 teacher_lesson action=dismiss 结束该确认后再继续。",
            {"pendingQuestion": view},
        )
        self.view = view


def merge_options(defaults: list[dict], overrides: dict | None) -> list[dict]:
    """Keep semantic ids fixed while allowing friendlier button wording."""
    out = []
    custom = overrides if isinstance(overrides, dict) else {}
    for base in defaults:
        item = deepcopy(base)
        label = custom.get(base["id"])
        if isinstance(label, str) and label.strip():
            item["label"] = label.strip()[:32]
        out.append(item)
    return out


class QuestionController:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._seq = 0
        self._active: dict | None = None
        self._last_answer: dict | None = None

    # ---- creation ---------------------------------------------------------
    def _build_understanding_view(self, pending: dict) -> dict:
        q = pending["question"]
        options = deepcopy(pending.get("phase1_options") or _phase1_options())
        view = {
            "id": pending["id"],
            "phase": "understanding",
            "mode": "fill" if pending.get("fill_answers") else "choice",
            "title": pending.get("title") or i18n.tr("课堂确认", "Check-in"),
            "question": q,
            "hint": pending.get("hint") or i18n.tr("在弹窗里点选，或在 DSH 聊天框里直接回答。", "Pick an option here, or answer in the DSH chat."),
            "footer": pending.get("footer") or i18n.tr("也可以直接在 DSH 聊天框里告诉我你的问题。", "You can also type your question in the DSH chat."),
            "options": options,
            "index": pending.get("index"),
            "total": pending.get("total"),
        }
        if pending.get("fill_answers"):
            # Typing the answer resolves the question; keep only help buttons.
            view["options"] = [o for o in options if o["id"] in ("repeat", "not_understood", "pause")]
            view["input"] = {
                "placeholder": pending.get("fill_placeholder") or i18n.tr("把你的答案写在这里…", "Type your answer here…"),
                "attempts": int(pending.get("fill_attempts") or 0),
                "feedback": pending.get("fill_feedback") or "",
                "hint": pending.get("fill_hint") or "",
            }
            if pending.get("fill_hint"):
                view["hint"] = pending["fill_hint"]
        return view

    def _build_choice_view(self, pending: dict) -> dict:
        view = {
            "id": pending["id"],
            "phase": "choice",
            "mode": "choice",
            "title": pending.get("title") or i18n.tr("请选择", "Choose one"),
            "tag": pending.get("tag") or "",
            "question": pending["question"],
            "hint": pending.get("hint") or "",
            "footer": pending.get("footer") or i18n.tr("也可以直接在 DSH 聊天框里告诉我你的选择。", "You can also tell me your choice in the DSH chat."),
            "options": deepcopy(pending.get("choice_options") or []),
            "index": None,
            "total": None,
        }
        if pending.get("reply"):
            view["reply"] = deepcopy(pending["reply"])
        return view

    def _build_detail_view(self, pending: dict) -> dict:
        return {
            "id": pending["id"],
            "phase": "detail",
            "title": pending.get("detail_title") or i18n.tr("哪里不会？", "Where are you stuck?"),
            "question": pending.get("detail_question") or i18n.tr(
                "哪里不会？可以点选最接近的情况，也可以直接在聊天框里说。",
                "What feels unclear? Pick the closest option, or tell me in the chat.",
            ),
            "hint": pending.get("detail_hint") or i18n.tr(
                "告诉我卡在哪里，我会换一种讲法，或者重新把鼠标指到那个位置。",
                "Tell me where it got confusing and I'll explain it another way or point to that spot again.",
            ),
            "footer": pending.get("detail_footer") or i18n.tr(
                "选“我在聊天框里说”后，直接在 DSH 输入框里打出来就好。",
                "Pick “I'll type in chat” and type your question in the DSH input box.",
            ),
            "options": deepcopy(pending.get("phase2_options") or _phase2_options()),
            "index": pending.get("index"),
            "total": pending.get("total"),
        }

    def open(
        self,
        question: str | None = None,
        *,
        hint: str | None = None,
        footer: str | None = None,
        index: int | None = None,
        total: int | None = None,
        title: str | None = None,
        options: dict | None = None,
        detail_options: dict | None = None,
        detail_question: str | None = None,
        detail_hint: str | None = None,
        detail_title: str | None = None,
        detail_footer: str | None = None,
        fill: dict | None = None,
    ) -> dict:
        fill_answers: list[str] = []
        fill_placeholder = i18n.tr("把你的答案写在这里…", "Type your answer here…")
        fill_wrong = i18n.tr("还差一点，再检查一下（比如乘积、符号或括号）。", "Not quite yet — check again (product, signs, brackets).")
        fill_hint = ""
        if isinstance(fill, dict):
            fill_answers = [str(a).strip() for a in (fill.get("answers") or []) if str(a).strip()]
            if not fill_answers:
                raise QuestionError("FILL_ANSWERS_REQUIRED", i18n.tr("填空题 fill.answers 至少需要一个可接受答案。", "fill.answers needs at least one accepted answer."))
            fill_placeholder = str(fill.get("placeholder") or fill_placeholder)
            fill_wrong = str(fill.get("wrong") or fill_wrong)
            fill_hint = str(fill.get("hint") or "")
        with self._lock:
            if self._active is not None and not self._active["resolved"]:
                raise PendingQuestionError(deepcopy(self._active["view"]))
            self._seq += 1
            qid = f"q{self._seq}"
            default_question = _default_question()
            pending = {
                "id": qid,
                "question": (question or default_question).strip() or default_question,
                "hint": hint,
                "footer": footer,
                "index": index,
                "total": total,
                "title": title,
                "phase1_options": merge_options(_phase1_options(), options),
                "phase2_options": merge_options(_phase2_options(), detail_options),
                "detail_question": (detail_question or "").strip() or None,
                "detail_hint": (detail_hint or "").strip() or None,
                "detail_title": (detail_title or "").strip() or None,
                "detail_footer": (detail_footer or "").strip() or None,
                "fill_answers": fill_answers,
                "fill_placeholder": fill_placeholder,
                "fill_wrong": fill_wrong,
                "fill_hint": fill_hint,
                "fill_attempts": 0,
                "fill_feedback": "",
                "fill_last_input": "",
                "phase": "understanding",
                "resolved": False,
                "cancelled": False,
                "answer": None,
                "event": threading.Event(),
                "createdAt": time.time(),
            }
            pending["view"] = self._build_understanding_view(pending)
            self._active = pending
            return deepcopy(pending["view"])

    def open_choice(
        self,
        question: str,
        options: list,
        *,
        title: str | None = None,
        hint: str | None = None,
        footer: str | None = None,
        tag: str | None = None,
        reply: dict | bool | None = None,
    ) -> dict:
        """Open a generic decision popup (e.g. keep/delete the lesson notes).

        Option ids are arbitrary strings chosen by the caller; teacher_check
        returns the selected id and label unchanged. When `reply` is enabled,
        the popup also offers a free-text "还有哪里不会" input: sending it
        resolves with id=followup, while choosing an option while text is
        present returns both the option and `followupText`.
        """
        reply_spec = None
        if reply:
            raw_reply = reply if isinstance(reply, dict) else {}
            reply_spec = {
                "placeholder": str(raw_reply.get("placeholder") or i18n.tr("还有哪里不会？可以在这里写一句…", "What's still unclear? Ask here…")),
                "button": str(raw_reply.get("button") or i18n.tr("发送问题", "Send question")),
            }
        normalized = []
        for i, raw in enumerate(list(options or [])):
            if isinstance(raw, dict):
                oid = str(raw.get("id") or f"option_{i + 1}").strip()
                label = str(raw.get("label") or oid).strip()
                style = str(raw.get("style") or "")
            else:
                label = str(raw).strip()
                oid = f"option_{i + 1}"
                style = ""
            if not label:
                continue
            normalized.append({"id": oid, "label": label[:40], "style": style})
        if not 1 <= len(normalized) <= 6:
            raise QuestionError("CHOICE_OPTIONS_REQUIRED", i18n.tr("选择弹窗需要 1–6 个非空 options。", "A choice popup needs 1–6 non-empty options."))
        if len({o["id"] for o in normalized}) != len(normalized):
            raise QuestionError("DUPLICATE_CHOICE_ID", i18n.tr("options 的 id 不能重复。", "Option ids must be unique."))
        with self._lock:
            if self._active is not None and not self._active["resolved"]:
                raise PendingQuestionError(deepcopy(self._active["view"]))
            self._seq += 1
            qid = f"q{self._seq}"
            pending = {
                "id": qid,
                "question": str(question or "").strip() or i18n.tr("请选择：", "Choose one:"),
                "title": title,
                "hint": hint,
                "footer": footer,
                "tag": tag,
                "choice_options": normalized,
                "reply": reply_spec,
                "phase": "choice",
                "resolved": False,
                "cancelled": False,
                "answer": None,
                "event": threading.Event(),
                "createdAt": time.time(),
            }
            pending["view"] = self._build_choice_view(pending)
            self._active = pending
            return deepcopy(pending["view"])

    # ---- answering --------------------------------------------------------
    def _resolve_locked(self, pending: dict, answer: dict) -> None:
        answer = dict(answer)
        answer.setdefault("questionId", pending["id"])
        answer.setdefault("question", pending["question"])
        answer.setdefault("answeredAt", time.time())
        if pending["resolved"]:
            return
        pending["resolved"] = True
        pending["answer"] = answer
        self._last_answer = answer
        pending["event"].set()

    @staticmethod
    def _fill_extra(pending: dict) -> dict:
        if not pending.get("fill_answers"):
            return {}
        return {
            "mode": "fill",
            "input": pending.get("fill_last_input") or "",
            "attempts": int(pending.get("fill_attempts") or 0),
        }

    def choose(self, option_id: str, text: str | None = None) -> dict | None:
        """Apply a clicked option. Returns the next view, or None when resolved."""
        with self._lock:
            p = self._active
            if p is None or p["resolved"]:
                return None
            oid = str(option_id)
            if p["phase"] == "choice":
                known = {o["id"]: o["label"] for o in (p.get("choice_options") or [])}
                if oid not in known:
                    return deepcopy(p["view"])
                answer = {
                    "id": oid,
                    "label": known[oid],
                    "detail": None,
                    "phase": "choice",
                    "mode": "choice",
                }
                if p.get("reply") and isinstance(text, str) and text.strip():
                    followup = text.strip()
                    answer["followupText"] = followup
                    answer["message"] = followup
                self._resolve_locked(p, answer)
                return None
            if p["phase"] == "understanding":
                known = {o["id"]: o["label"] for o in (p.get("phase1_options") or _phase1_options())}
                if oid not in known:
                    return deepcopy(p["view"])
                if oid == "not_understood":
                    p["phase"] = "detail"
                    p["view"] = self._build_detail_view(p)
                    return deepcopy(p["view"])
                answer = {
                    "id": oid,
                    "label": known[oid],
                    "detail": None,
                    "phase": "understanding",
                }
                answer.update(self._fill_extra(p))
                self._resolve_locked(p, answer)
                return None
            # detail phase
            known = {o["id"]: o["label"] for o in (p.get("phase2_options") or _phase2_options())}
            if oid not in known:
                return deepcopy(p["view"])
            parent_labels = {o["id"]: o["label"] for o in (p.get("phase1_options") or _phase1_options())}
            answer = {
                "id": "not_understood",
                "label": parent_labels.get("not_understood", i18n.tr("还有哪里不会", "I still have a question")),
                "phase": "detail",
                "detail": {"id": oid, "label": known[oid]},
            }
            answer.update(self._fill_extra(p))
            self._resolve_locked(p, answer)
            return None

    def submit_reply(self, text: str) -> dict:
        """Submit a free-text closing question from an ask popup."""
        with self._lock:
            p = self._active
            if p is None or p["resolved"] or p["phase"] != "choice" or not p.get("reply"):
                return {"resolved": False, "feedback": i18n.tr("当前没有等待发送的结尾提问。", "There is no open question box to send to.")}
            raw = str(text or "").strip()
            if not raw:
                return {"resolved": False, "feedback": i18n.tr("先写下你想问的内容，再点“发送问题”。", "Write your question first, then press Send.")}
            answer = {
                "id": "followup",
                "label": i18n.tr("还有哪里不会", "I still have a question"),
                "message": raw,
                "followupText": raw,
                "detail": None,
                "phase": "choice",
                "mode": "reply",
            }
            self._resolve_locked(p, answer)
            return {"resolved": True, "feedback": i18n.tr("问题已收到", "Question received"), "answer": dict(answer)}

    def submit_fill(self, text: str) -> dict:
        """Grade a typed fill answer locally; wrong answers keep the popup open."""
        with self._lock:
            p = self._active
            if p is None or p["resolved"] or not p.get("fill_answers"):
                return {"resolved": False, "correct": False, "feedback": i18n.tr("当前没有等待提交的填空题。", "There is no open fill-in question to submit."), "attempts": 0}
            raw = str(text or "").strip()
            if not raw:
                p["fill_feedback"] = i18n.tr("先写出你的答案，再点“提交答案”或按回车。", "Write your answer first, then press Enter or Submit.")
                p["view"] = self._build_understanding_view(p)
                return {"resolved": False, "correct": False, "feedback": p["fill_feedback"], "attempts": int(p.get("fill_attempts") or 0)}
            p["fill_last_input"] = raw
            p["fill_attempts"] = int(p.get("fill_attempts") or 0) + 1
            attempts = p["fill_attempts"]
            normalized = normalize_answer(raw)
            accepted = {normalize_answer(a) for a in p["fill_answers"]}
            if normalized in accepted:
                p["fill_feedback"] = i18n.tr("答对了！", "Correct!")
                answer = {
                    "id": "understood",
                    "label": raw,
                    "detail": None,
                    "phase": "understanding",
                    "correct": True,
                    "input": raw,
                    "attempts": attempts,
                    "mode": "fill",
                }
                self._resolve_locked(p, answer)
                return {"resolved": True, "correct": True, "feedback": i18n.tr("答对了！", "Correct!"), "attempts": attempts, "answer": dict(answer)}
            p["fill_feedback"] = i18n.tr(
                f"{p.get('fill_wrong') or '还差一点。'}（第 {attempts} 次尝试）",
                f"{p.get('fill_wrong') or 'Not quite yet.'} (attempt {attempts})",
            )
            p["view"] = self._build_understanding_view(p)
            return {"resolved": False, "correct": False, "feedback": p["fill_feedback"], "attempts": attempts}

    def wait(self, question_id: str | None = None, timeout_ms: int = 120_000) -> dict:
        """Block until the current question is answered or the timeout expires."""
        timeout = max(0.05, min(float(timeout_ms) / 1000.0, 600.0))
        with self._lock:
            p = self._active
            if p is None or (question_id and p["id"] != str(question_id)):
                if self._last_answer is not None and (not question_id or self._last_answer.get("questionId") == str(question_id)):
                    return dict(self._last_answer, timedOut=False)
                raise QuestionError(
                    "NO_PENDING_QUESTION",
                    i18n.tr("当前没有等待回答的课堂确认。", "There is no pending classroom check to answer."),
                    {"questionId": question_id},
                )
            p_id = p["id"]
        p["event"].wait(timeout)
        with self._lock:
            if p.get("resolved"):
                if self._active is p:
                    self._active = None
                answer = dict(p["answer"])
                answer["timedOut"] = False
                return answer
            if self._active is p:
                self._active = None
            # Timeout: card is closed by the UI layer; the next step is allowed
            # only after the agent has heard from the learner in chat.
            return {
                "id": "timeout",
                "label": i18n.tr("未在限定时间内回答", "No answer before the time limit"),
                "questionId": p_id,
                "timedOut": True,
                "phase": p.get("phase"),
                "answeredAt": time.time(),
            }

    def dismiss(self) -> bool:
        """Dismiss an unanswered question (explicit teacher_lesson dismiss)."""
        with self._lock:
            p = self._active
            if p is None:
                return False
            if not p["resolved"]:
                self._resolve_locked(p, {
                    "id": "dismissed",
                    "label": i18n.tr("提问已关闭", "Question closed"),
                    "phase": p["phase"],
                    "detail": None,
                    "dismissed": True,
                })
            self._active = None
            return True

    def cancel(self, reason: str = "cancelled") -> bool:
        """Cancel pending question when a lesson ends."""
        with self._lock:
            p = self._active
            if p is None:
                return False
            if not p["resolved"]:
                self._resolve_locked(p, {
                    "id": reason,
                    "label": (
                        i18n.tr("讲解已结束", "Lesson ended") if reason == "ended"
                        else i18n.tr("用户已结束讲解", "Ended by learner") if reason == "ended_by_user"
                        else i18n.tr("已取消", "Cancelled")
                    ),
                    "phase": p["phase"],
                    "detail": None,
                    "cancelled": True,
                })
            self._active = None
            return True

    # ---- queries ----------------------------------------------------------
    def has_unanswered(self) -> bool:
        with self._lock:
            return self._active is not None and not self._active["resolved"]

    def active_view(self) -> dict | None:
        with self._lock:
            p = self._active
            if p is None or p["resolved"]:
                return None
            return deepcopy(p["view"])

    def drop_resolved(self) -> dict | None:
        with self._lock:
            p = self._active
            if p is not None and p["resolved"]:
                self._active = None
                return dict(p["answer"]) if p.get("answer") else None
            if p is not None:
                raise PendingQuestionError(deepcopy(p["view"]))
            return None

    def status(self) -> dict:
        with self._lock:
            p = self._active
            return {
                "pending": deepcopy(p["view"]) if p and not p["resolved"] else None,
                "pendingId": p["id"] if p else None,
                "lastAnswer": dict(self._last_answer) if self._last_answer else None,
            }
