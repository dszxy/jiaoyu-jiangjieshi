<p align="center">
  <img src="docs/images/cover.png" width="100%" alt="教育讲解师 · DSH教育插件 · Live instructor — an AI teacher that operates the computer and explains every step">
</p>

<h1 align="center">教育讲解师 · Live instructor</h1>

<p align="center"><b>DSH educational plugin — let AI operate your computer and teach like a real teacher</b></p>

<p align="center">
  <a href="https://github.com/dszxy/jiaoyu-jiangjieshi/releases/latest"><img src="https://img.shields.io/badge/Download-Windows%20x64-39a9a0?style=for-the-badge" height="34" alt="Download for Windows"></a>
  <a href="docs/USAGE.md"><img src="https://img.shields.io/badge/User%20manual-Setup%20%26%20classroom-5b8def?style=for-the-badge" height="34" alt="User manual"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-x64-286b69" alt="Windows x64">
  <img src="https://img.shields.io/badge/DSH-%5E0.3.0--rc.4-4f46e5" alt="DSH version">
  <a href="https://github.com/dszxy/jiaoyu-jiangjieshi/releases/latest"><img src="https://img.shields.io/github/v/release/dszxy/jiaoyu-jiangjieshi?label=release&color=286b69" alt="Latest release"></a>
  <a href="https://github.com/the-shop/mitnc/blob/v1.1/LICENSE"><img src="https://img.shields.io/badge/License-MITNC--1.1-286b69" alt="License MITNC-1.1"></a>
</p>

**教育讲解师 (Live instructor)** is a teaching plugin for [DeepSeek Harness (DSH)](https://github.com/deepseek-ai) on Windows. It turns DSH into a patient, hands-on teacher: the real cursor moves to the resolved control, a floating step card explains what to do and where to look, and the lesson waits for you to answer before moving on.

## Quick start

1. Open the [latest release](https://github.com/dszxy/jiaoyu-jiangjieshi/releases/latest) and download the installer whose name ends with **`-x64.exe`** from **Assets**: `Jiaoyu-Jiangjieshi-Setup-0.2.10-x64.exe`.
2. Double-click the installer and click **Install**. It extracts the plugin to `%LOCALAPPDATA%\Programs\Jiaoyu-Jiangjieshi\dsh-jiangjieshi`, optionally registers it in your DSH Desktop profile (backing up `package.json` and `cordis.patch.yml` first), and optionally creates a `.venv` plus installs the Python dependencies (Python 3.10+ and network required).
3. Start or restart **DeepSeek Harness Desktop**, open **Plugins**, and confirm **教育讲解师 / 讲解师 (Live instructor)** is enabled. The floating welcome card should appear at the bottom of the desktop.
4. **Connect a model**: open DSH **Settings → Models / Account**, sign in with your DeepSeek Harness account or add a provider, then choose the default model. See [Configure a model](#configure-a-model).
5. Open **Plugins → 教育讲解师** and pick the plugin language (Auto / 简体中文 / English), or edit the plugin config block described below.
6. Ask in chat: “Teach me Python basics, starting with the environment check.”

> The installer is Windows x64 only and installs a DSH plugin — not a standalone desktop app. DSH Desktop `^0.3.0-rc.4` is required. Full installation, upgrade, uninstall and troubleshooting instructions: [docs/USAGE.md](docs/USAGE.md).

### Build from source

<details>
<summary><b>Developer setup</b></summary>

<br>

Install DeepSeek Harness Desktop, [Node.js 24+](https://nodejs.org/) and [Python 3.10+](https://www.python.org/downloads/), then in PowerShell:

```powershell
git clone https://github.com/dszxy/jiaoyu-jiangjieshi.git
cd jiaoyu-jiangjieshi
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
```

Install the folder through DSH Plugin Manager (`plugin_manager action=install_bundle target=<absolute path>`). Build the Windows installer with:

```powershell
.\.venv\Scripts\python.exe -X utf8 tools\build_installer.py
```

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) and [docs/REFERENCE.md](docs/REFERENCE.md).

</details>

## Configure a model

The plugin uses the model service already configured in DeepSeek Harness; it does not store model keys itself.

### Option A — DeepSeek Harness account (recommended)

1. Open DSH **Settings → Account / Models** and sign in.
2. Select a default/agent model, for example `deepseek-flash`.
3. Send a short test message and confirm the model replies.

Profile example (`%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml`):

```yaml
- id: agent-default-model
  name: "@deepseek-ai/dsh-agent-default-model"
  config:
    provider: deepseek-account
    model: deepseek-flash
```

### Option B — API provider / compatible gateway

Open DSH **Settings → Models / Providers → Add provider** and fill in the provider type and fields:

- **DeepSeek API**: API key + model name from the DeepSeek platform.
- **OpenAI-compatible**: base URL (usually up to `/v1`), API key if required, model name — works with relays, self-hosted gateways, vLLM, Ollama.
- **Anthropic-compatible**: base URL, API key, model name.

Then select that provider/model as the default model and send a test message. Keep API keys inside DSH credentials/profile only — never commit them. Detailed steps, parameters and troubleshooting: [docs/USAGE.md#配置模型](docs/USAGE.md#配置模型) (Chinese).

## Plugin configuration

Either use the **Plugin language** dropdown on the plugin detail page (Auto / 简体中文 / English — applies and saves immediately), or edit the `dsh-jiangjieshi` block in `%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml`:

```yaml
- id: jiangjieshi
  name: dsh-jiangjieshi
  config:
    autoStart: true          # start the desktop bridge and show the welcome card on activation
    python: ""               # empty: JIANGJIESHI_PYTHON → plugin .venv → python on PATH
    voice: true              # Windows offline speech; silently skipped if no voice is available
    defaultHoldMs: 4800      # default highlight/progress duration in ms
    questionTimeoutMs: 120000 # default wait for teacher_check in ms
    checkpointDefault: true  # ask for confirmation after every step by default
    defaultCodeEditor: vscode # default editor gate for coding lessons; "none" disables it
    language: auto           # auto / zh / en
  disabled: false
```

If automatic dependency setup failed, run:

```powershell
cd "$env:LOCALAPPDATA\Programs\Jiaoyu-Jiangjieshi\dsh-jiangjieshi"
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
```

## Features

- **Always-on classroom when the plugin is enabled**: a persistent teaching rule is injected into every session, including brand-new chats — the first question/request must trigger the instructor tools instead of a plain text-only answer. Knowledge lessons start with `teacher_lesson action=start` + `teacher_step`; hands-on/coding lessons start with `teacher_lesson action=ask_env` + `teacher_check`.
- **Real mouse and keyboard control** with four-way alignment checks (cursor position, UIA target rect, foreground window, Z-order window under pointer).
- **Detailed step card** with Windows offline speech.
- **Classroom check-ins**, six rotating prompts, custom option labels, second-level “what exactly is unclear?” choices.
- **Fill-in-the-blank** and choice popups with retry and tolerant normalization; example and exercise must differ (`FILL_SAME_AS_EXAMPLE`).
- **Target outline follows the real window**: hides while the target is occluded, behind another window, minimized, or off-screen; returns when fully visible; follows dragging/resizing and keeps the cursor halo in sync.
- **Environment gate for hands-on lessons**: coding defaults to VS Code; missing VS Code/Python gets real download-and-install guidance; specialized tools (Wireshark, Ghidra, Keil, etc.) are demonstrated with real software and a worked example followed by a different exercise.
- **Close × ends the whole lesson** and stops the background bridge; `teacher_lesson action=end` closes all overlays.

## Data and permissions

- The plugin runs the Python bridge and real mouse/keyboard actions with your local account permissions and acts directly on the current desktop; use it in trusted environments.
- Window rects and UIA controls are read locally for targeting; chat, lesson content and exercises are processed by the model service you configure.
- Model API keys are managed by DSH credentials/provider configuration; never put them in this repository or public screenshots.
- Release payloads exclude `.venv`, `node_modules`, `runtime/` screenshots and personal config. License: [MIT + No Capture License 1.1](LICENSE), upstream note in [docs/MITNC.md](docs/MITNC.md).

## FAQ

**Can I use it without a model?** No — DSH needs a configured model for chat and tool calls.

**Mac or Linux?** Windows x64 only (Win32 pointer, UIA and Windows offline speech).

**No plugin page or no welcome card after install?** Restart DSH, check the plugin is enabled, verify the profile block and Python dependencies; see [docs/USAGE.md](docs/USAGE.md) troubleshooting and `%LOCALAPPDATA%\Programs\Jiaoyu-Jiangjieshi\install.log`.

**Why does the target outline sometimes disappear?** Expected: it hides when the target window is partially covered, behind another window, minimized or off-screen; it returns when fully visible again and follows drag/resize.

## Development

Host plugin (`index.js`, `client.js`), Python/Qt desktop bridge (`bridge/`) and C# Windows installer (`installer/Installer.cs`). Tests:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s bridge/tests -p "test_*.py"
.\.venv\Scripts\python.exe -X utf8 -m ruff check --select F,E9 bridge tools
```

See [docs/REFERENCE.md](docs/REFERENCE.md) (Chinese full reference and acceptance history), [docs/USAGE.md](docs/USAGE.md) and [docs/PUBLISHING.md](docs/PUBLISHING.md).

## License

**教育讲解师** uses [MIT + No Capture License 1.1 (MITNC-1.1)](LICENSE), based on [the-shop/mitnc](https://github.com/the-shop/mitnc) v1.1; details in [docs/MITNC.md](docs/MITNC.md). `tdmrep.json` reserves TDM rights as required by upstream.
