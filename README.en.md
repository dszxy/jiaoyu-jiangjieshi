# DSH Educational Plugin (DSH教育插件) · 教育讲解师 — Live instructor for DSH

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](https://github.com/the-shop/mitnc/blob/v1.1/LICENSE)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D4)
![DSH: ^0.3.0-rc.4](https://img.shields.io/badge/DSH-%5E0.3.0--rc.4-4f46e5)

**English** · [中文 README](README.md) · [English plugin details](docs/DETAIL.en.md) · [Changelog](CHANGELOG.md) · [MITNC license integration](docs/MITNC.md)

Live instructor turns DeepSeek Harness (DSH) into a patient, hands-on teacher. A lyric-player-style floating card explains exactly how to perform the current step, the real Windows cursor points at and operates the resolved window control with alignment checks, and a check-in popup asks how it went before moving on.

## Highlights

- **Pure Chinese or pure English interface** — switch in **DSH → Plugins → Live instructor** using the **Plugin language** dropdown: Auto (follows Windows UI language), 简体中文 or English. The card, popups, default prompts, status titles and controls use one language only; changes apply live and persist.
- **Real mouse and keyboard, verified** — target window/control resolution, four-way alignment checks (`GetCursorPos` + control rect + foreground window + Z-order window under pointer); mismatches return `ALIGNMENT_MISMATCH` and never click.
- **Target outline follows the real window**: hides while the target window is occluded, behind another window, minimized, or off-screen; reappears when fully visible; follows dragging and resizing. The cursor halo is tied to the same visibility.
- **Detailed step card** — every step requires a concise action headline and detailed `detail` explaining exactly how, where to look, expected result and next hint.
- **Natural check-ins** — rotating question wording; the model can tailor questions/options to the concrete step. Feedback is mandatory before advancing.
- **Fill-in-the-blank questions with retries** — `fill.answers`; forgiving normalization; `fill.example: {prompt, answer}` validation rejects copying the worked example (**`FILL_SAME_AS_EXAMPLE`**). Worked examples and practice must be different problems.
- **Draggable popups** — choice, fill, environment and closing-question popups can be dragged by the `⋮⋮ Drag` grip or blank card area.
- **Lesson wrap-up** — keep/delete/later notes choice plus an optional free-text “What's still unclear?” box; assistant must call `teacher_lesson action=end` to close every explanation window when done.
- **Close × ends everything** — clicking × on the explanation card cancels pending questions, stops speech, closes every overlay **and shuts down the background bridge process**; the turn stops immediately (`LESSON_ENDED_BY_USER`). A fresh bridge starts only when a new lesson is explicitly requested.

## Environment & teaching policy

- **Coding lessons default to VS Code** (not IDLE, terminal REPL or Notepad). The plugin probes the machine for VS Code and Python and opens an environment popup before any lesson starts; `start`/`say`/`teacher_step` return `ENV_CONFIRM_REQUIRED` until the learner answers `ask_env`.
- **Missing VS Code** triggers a setup prompt with **Set it up and demonstrate** / **Teach me to download & configure**. The guided flow walks through `https://code.visualstudio.com/Download` → Windows User Installer (x64) → Downloads folder → launch `.exe` installer → wizard (accept agreement, defaults, Add to PATH / Open with Code) → launch VS Code and verify. Each step uses `teacher_step` with confirmation.
- **VS Code English UI check** — if VS Code is installed without the official Chinese language pack, `teacher_lesson action=vscode_lang` opens a popup asking whether to install `MS-CEINTL.vscode-language-pack-zh-hans`; `install_zh_pack` installs and restarts VS Code, `keep_en` keeps the English UI. Coding starts gate on `VSCODE_LANG_CONFIRM_REQUIRED` until answered.
- **Python environment follow-up** — existing Python: verify version, select interpreter and install the official Python extension if needed. Missing Python: setup mode installs/ configures it directly; guide mode teaches from `python.org` download → installer → Add python.exe to PATH → `python --version` → select interpreter. The learner can choose which mode via popup when needed.
- **Actually run code and interact** — show real output, read/fix errors together, ask the learner to predict/change values/answer fills/run it. Teach VS Code shortcuts: `Shift+Enter` runs the selected line/selection in the Python interactive window; `Ctrl+F5` runs the whole file (or click ▷); `Ctrl+\`` opens the integrated terminal for `python filename.py`.
- **Non-code lessons (physics, chemistry, maths) use Notepad directly** — no environment popup, no VS Code requirement. VS Code and Notepad follow the same teaching pattern: point at real positions, type via `teacher_control`, confirm each step.
- **Specialized computer technology (packet capture, reverse engineering, security, databases, VMs, Linux, MCU) is hands-on** — actually launch and operate the real tools (Wireshark/Fiddler/Burp, Ghidra/x64dbg/IDA/Frida, Keil/STC-ISP, etc.), explain the plan first, demonstrate a complete worked example with real results, then set a different new exercise/fill-in; never copy the example answer. These toolchains do not force VS Code; pass `code: true` only for real coding work.
- **Notes/end-of-lesson choices** — keep/delete notes and optional follow-up questions; environment prompt is checked before hands-on lessons.

## Requirements

- Windows 10/11 (Win32 mouse/keyboard, UI Automation, SAPI speech).
- DSH `^0.3.0-rc.4` (tested on 0.3.0-rc.4).
- Python 3.10+ for the local bridge. Python dependencies: `bridge/requirements.txt` (PySide6-Essentials, uiautomation, Pillow, comtypes).
- Optional: VS Code + official Python extension (for coding lessons), and language tools for specialized lessons.

## Installation

### From this repository

```powershell
cd dsh-jiangjieshi
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
```

Install the local directory as a DSH bundle via Plugin Manager (`plugin_manager action=install_bundle` with the absolute plugin directory), then enable **讲解师 / Live instructor** in DSH. On activation the floating welcome card appears; disabling the plugin closes the desktop bridge.

Requirements when running from a linked local folder: Node resolves `@deepseek-ai/schemastery` and its dependencies (`@deepseek-ai/cosmokit`, `@standard-schema/spec`). A published/tarball install resolves `dependencies` from `package.json`; for local linked development ensure those packages are resolvable.

## Configuration (`cordis.patch.yml`)

| Key | Default | Description |
|---|---|---|
| `autoStart` | `true` | Start the desktop bridge and show the welcome card when the plugin activates |
| `python` | `""` | Absolute Python interpreter path for the bridge; empty uses `JIANGJIESHI_PYTHON`, plugin `.venv`, then PATH |
| `voice` | `true` | Narrate the same explanation with Windows offline SAPI |
| `defaultHoldMs` | `4800` | Card highlight/progress duration (ms) |
| `questionTimeoutMs` | `120000` | Default `teacher_check` wait time (ms) |
| `checkpointDefault` | `true` | Open classroom confirmation after each step by default |
| `defaultCodeEditor` | `vscode` | Default code editor for coding topics; probed/verified in `ask_env`; `none` disables the editor requirement |
| `language` | `auto` | Interface language: `auto` (system) / `zh` / `en`; live-editable in plugin details |

## Agent tools

- `teacher_lesson` — `start`, `say`, `ask`, `ask_env`, `vscode_lang`, `pause`, `resume`, `dismiss`, `end`, `status`.
- `teacher_step` — show step card, move/align real cursor, click/hover/type-less pointer action, optional `fill` question and classroom confirmation.
- `teacher_check` — wait for and read the learner's answer (`understood`, `repeat`, `not_understood`, `pause`, fill correct/incorrect, custom choices, `install_zh_pack`/`keep_en`, environment choices, timeouts).
- `teacher_control` — list/inspect windows, screen/cursor info, aligned mouse actions, keys, hotkeys, typing, wait, screenshot.

See [docs/DETAIL.en.md](docs/DETAIL.en.md) for the feature-level guide and the Chinese README for full acceptance records and limitations.

## Tests

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s bridge/tests -p "test_*.py"
.\.venv\Scripts\python.exe -X utf8 -m ruff check --select F,E9 bridge
$env:ELECTRON_RUN_AS_NODE='1'; & $env:DSH_NODE_EXECUTABLE --check index.js
```

The current suite has **44 tests** covering QA state machine, service contract/alignment, i18n switching, environment gate/probing, VS Code language pack popup, fill example/practice validation, non-code Notepad policy, and specialized hands-on teaching contract.

## Known limitations

- Windows only; multi-monitor mixed-DPI layouts have not been physically verified.
- Some Electron/Chromium windows do not expose inner Web controls via UI Automation; those use window-relative coordinates and report precision honestly (surface-level checks only).
- SAPI voice depends on installed Windows voices; if unavailable, text still works.
- `teacher_control` can send arbitrary keyboard/mouse input; the human operator is responsible for the teaching session and target actions. For notes, close only the tab created for the lesson, never pre-existing user files.

## License

**MIT + No Capture License (MITNC-1.1)** — a source-available (not OSI open source) license from [the-shop/mitnc](https://github.com/the-shop/mitnc) `v1.1`. The root [LICENSE](LICENSE) is the upstream text with only the copyright holder line replaced; upstream copies and integration notes are in [docs/MITNC.md](docs/MITNC.md) and [docs/mitnc/](docs/mitnc/). `tdmrep.json` at the repository root reserves TDM rights. `package.json` uses `"license": "SEE LICENSE IN LICENSE"`. See the full [LICENSE](LICENSE) for binding terms; this README is not legal advice.
