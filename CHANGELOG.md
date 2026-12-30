# Changelog

## [0.2.10] — 2026-12-31

### Fixed
- **Generalized example-based teaching across every subject.** The always-on prompt and `teacher_step` description now require a subject-appropriate, complete example before formulas/definitions/rules — not a projectile-only script. Added explicit guidance and mini-examples for math, physics, chemistry, biology, Chinese, English, history, geography and programming/software: full start→process→observation→conclusion examples, intuition/judgment first, plain-language formulas after; no formula dumps, jargon lists, dangling fragments or “hardcoded one subject” behavior. Re-explain requests must switch to a new, more intuitive example.
- Updated README/docs to v0.2.10 and rebuilt Windows installer.

## [0.2.9] — 2026-12-31

### Fixed
- **Teaching quality: explain for humans, not for AI.** The always-on prompt and `teacher_step` tool description now require a concrete human picture first, then an intuitive judgment, then formulas with plain-language meaning — no formula dumps, jargon lists, dangling fragments (e.g. ending on “小球”), or vague half-sentences.
- Added a worked projectile-motion standard in the prompt: describe the ball leaving horizontally and tracing a downward arc (parabola, not dropping then turning), use per-second snapshots/“equal height balls land together” for intuition, then give `vx=v0`, `x=v0t`, `vy=gt`, `y=½gt²` and explain each formula in words.
- Re-explain requests should switch to a more intuitive analogy and smaller steps instead of repeating the same formulas.

## [0.2.8] — 2026-12-31

### Fixed
- **New chats now always trigger the instructor while the plugin is enabled.** The Host plugin registers a persistent `systemPrompt` section (`jiangjieshi-always-on-teaching`, via `ctx.systemPrompt.section`) and adds a top-priority rule to `teacher_lesson`'s tool description: every question in every new or existing session must start a classroom first — non-code knowledge lessons call `teacher_lesson action=start` then `teacher_step` + `teacher_check`; coding/hands-on lessons call `ask_env` → `teacher_check` → `start`. Plain text-only answers are explicitly forbidden.
- **Windows installer now bundles the minimal Node runtime dependencies** (`@deepseek-ai/schemastery`, `@deepseek-ai/cosmokit`, `@standard-schema/spec` under `node_modules/`) so an installed plugin copy can be imported by DSH without a separate `pnpm install`. Prevents `ERR_MODULE_NOT_FOUND: Cannot find package '@deepseek-ai/schemastery'` after installing to the default installer directory.
- Installer payload now excludes `vendor/` and maps `vendor/deps/*` to `node_modules/*`; source docs updated.

### Documentation
- Documents updated to v0.2.8 and describe the always-on trigger rule and download asset `Jiaoyu-Jiangjieshi-Setup-0.2.8-x64.exe`.

All notable changes to **DSH教育插件 · 教育讲解师（讲解师 / Live instructor）** are documented here.
The plugin package name remains `dsh-jiangjieshi`; the displayed project name is 教育讲解师.

## [0.2.7] — 2026-12-31

### Fixed
- **Target outline no longer lingers over hidden/occluded targets.** `TargetOverlay` now tracks its target window every 45 ms: it hides while the window is minimized, off-screen, partially covered by another application window, or behind a window; it automatically reappears once the target is fully visible again.
- **Target outline follows window movement and resizing.** Whole-window outlines track the live window rectangle exactly; control targets move by the same window delta. The cursor halo is tied to target presentation, so both overlays hide and return together.
- Own instructor card/popup windows are ignored by the occlusion test, so the floating explanation card never causes the target outline to falsely hide.

### Tests
- Added `bridge/tests/test_overlay_tracking.py` (drag/resize-follow geometry and invalid/off-window guard). Unit suite is now **46/46 passing**.

### Documentation & distribution
- Reworked README into a Days-with-Miku-style landing page: hero cover, download badges, Quick Start, model configuration, plugin configuration, FAQ and license, with a detailed user manual in `docs/USAGE.md`.
- Added a Windows x64 one-file installer (`installer/Installer.cs`, built by `tools/build_installer.py`), published as GitHub Release asset `Jiaoyu-Jiangjieshi-Setup-0.2.7-x64.exe`. It extracts the plugin, optionally registers it in the DSH Desktop profile with config backups, and optionally creates `.venv` + installs Python dependencies.
- Preserved the previous full technical reference as `docs/REFERENCE.md` (and `docs/REFERENCE.en.md`); added `docs/DEVELOPMENT.md`.

## [0.2.6] — 2026-12-30

### Changed
- Lesson completion must close all explanation UI: the assistant calls `teacher_lesson action=end`, closing the step card, popups, target highlight and cursor halo. Do not leave a summary card on screen.
- Clicking **×** on the floating explanation card now ends the whole lesson, cancels pending questions, stops speech, closes every overlay **and terminates the background Qt bridge process**. Further lesson calls return `LESSON_ENDED_BY_USER`; the bridge restarts lazily only when a new lesson is explicitly requested.

### Documentation
- Project documentation named **教育讲解师（讲解师 / Live instructor）**; added English README, changelog, MITNC integration note and GitHub publishing helper.
- Adopted **MITNC-1.1** license from <https://github.com/the-shop/mitnc> in place of plain MIT; added root `LICENSE`, `tdmrep.json` and upstream copies under `docs/mitnc/`.

## [0.2.5] — 2026-12-30

- Specialized computer-technology lessons (packet capture, reverse engineering, security tools, database/VM/Linux, MCU) must actually launch and operate the real tools; explain the plan first, demonstrate a full worked example with real results, then give a different new exercise/fill-in and verify together.
- Expanded specialized-topic classification and added dedicated post-environment teaching instructions for these lessons.

## [0.2.4] — 2026-12-30

- Fill-in questions: added `fill.example: {prompt, answer}` validation. A practice question with the same prompt or same normalized answer as the worked example is rejected with `FILL_SAME_AS_EXAMPLE`; learners must apply the example’s method to a new problem.
- VS Code Chinese language pack: when VS Code is installed in English without the Chinese pack, `teacher_lesson action=vscode_lang` opens a popup with `install_zh_pack` / `keep_en`; coding lessons gate on `VSCODE_LANG_CONFIRM_REQUIRED` until the learner answers. Installing guides the user through `MS-CEINTL.vscode-language-pack-zh-hans` and restarting VS Code.
- Python environment follow-up: after VS Code, verify/configure Python and interpreter, or guide the learner step by step / configure it for them; install official Python extension/interpreter as needed.
- Code teaching must actually run code and interact with the learner, and teach VS Code run methods/shortcuts: `Shift+Enter` (selected line/selection), `Ctrl+F5` / ▷ Run button (whole file), `Ctrl+\`` terminal + `python filename.py`.

## [0.2.3] — 2026-12-30

- Non-code lessons (physics, chemistry, maths) use Notepad directly as a live whiteboard: no environment popup, no VS Code requirement or check.
- VS Code and Notepad use the same teaching flow; added `recommendedSurface` classification (`vscode` / `specialized` / `notepad`).

## [0.2.2] — 2026-12-30

- Hard environment gate before coding/specialized hands-on lessons: `start` / `say` / `teacher_step` return `ENV_CONFIRM_REQUIRED` until the learner answers `ask_env`.
- Plugin-side read-only environment probing (`bridge/envcheck.py`) for VS Code, Python and listed tools.
- Missing VS Code prompt offers “Set it up and demonstrate” or “Teach me to download & configure”; the guide walks through the official site, Windows User Installer download, installer launch and wizard steps (`Add to PATH`, `Open with Code`).
- Specialized security/MCU toolchains keep their own toolchain and do not force VS Code.

## [0.2.1] — 2026-12-30

- Free language switch in DSH plugin details: **Auto / 简体中文 / English**; each mode renders a single pure language (no mixed bilingual labels). Saved in profile patch and applied live.
- Default/idle titles and status labels localized; `language.set` RPC; client module for DSH plugin details.

## [0.2.0] — 2026-12-30

- Added Host `Config` schema, live language config polling, client entry and `client.js`; added `@deepseek-ai/schemastery` dependency.
- Bilingual docs/metadata (`docs/DETAIL.zh.md`, `docs/DETAIL.en.md`), language pack status tests.

## [0.1.8] — 2026-12-30

- Clicking × on the explanation card ends the lesson and blocks subsequent lesson/control calls with `LESSON_ENDED_BY_USER`.
- Draggable choice/fill popups; environment pre-check branches; fill-in local grading and retries; notes keep/delete plus closing question box.

## Earlier 0.1.x

- 0.1.7 draggable popups regression coverage; 0.1.6 real environment precheck; 0.1.5 environment choice branches and VS Code default for coding topics; 0.1.3 closing reply box; 0.1.2 Notepad live lesson acceptance; 0.1.0–0.1.1 initial floating explanation card, aligned real mouse control, classroom confirmation, cursor halo and target overlay.
