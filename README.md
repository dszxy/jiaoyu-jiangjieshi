<p align="center">
  <img src="docs/images/cover.png" width="100%" alt="教育讲解师 · DSH教育插件 · 让 AI 像老师一样边操作电脑边讲解">
</p>

<h1 align="center">教育讲解师</h1>

<p align="center"><b>DSH教育插件 · 让 AI 像老师一样边操作电脑边讲解</b></p>

<p align="center">
  <a href="https://github.com/dszxy/jiaoyu-jiangjieshi/releases/latest"><img src="https://img.shields.io/badge/下载-Windows%20版-39a9a0?style=for-the-badge" height="34" alt="下载 Windows 版"></a>
  <a href="docs/USAGE.md"><img src="https://img.shields.io/badge/使用手册-配置与课堂-5b8def?style=for-the-badge" height="34" alt="打开使用手册"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-x64-286b69" alt="支持 Windows x64">
  <img src="https://img.shields.io/badge/DSH-%5E0.3.0--rc.4-4f46e5" alt="支持 DeepSeek Harness 0.3.0-rc.4 及以上">
  <a href="https://github.com/dszxy/jiaoyu-jiangjieshi/releases/latest"><img src="https://img.shields.io/github/v/release/dszxy/jiaoyu-jiangjieshi?label=release&color=286b69" alt="最新版本"></a>
  <a href="https://github.com/the-shop/mitnc/blob/v1.1/LICENSE"><img src="https://img.shields.io/badge/License-MITNC--1.1-286b69" alt="许可证 MITNC-1.1"></a>
</p>

<p align="center">
  <a href="#它是谁">它是谁</a>　·　<a href="#它能做什么">它能做什么</a>　·　<a href="#课堂是怎么上的">课堂是怎么上的</a>　·　<a href="#快速开始">快速开始</a>　·　<a href="#配置模型">配置模型</a>　·　<a href="#插件配置">插件配置</a>　·　<a href="docs/USAGE.md">使用手册</a>
</p>

**教育讲解师** 是运行在 Windows 版 [DeepSeek Harness (DSH)](https://github.com/deepseek-ai) 里的教学插件，展示名是 **讲解师（Live instructor）**。它把 DSH 变成一位耐心的实操老师：鼠标真的移动到目标控件上，底部悬浮讲解卡说明这一步做什么、看哪里、完成后会怎样，每一步都等你回答后再继续。

你可以让它带着你学 Python、Excel、Windows 操作，也可以学抓包、逆向、单片机等专业工具；它会先确认环境，边操作边讲，确认你跟上了再进入下一步。

## 它是谁

![讲解师在每一步都给出详细步骤、真实鼠标指引和课堂确认。](docs/images/cover.png)

讲解师不是只会输出一大段文字，也不是“假装移动鼠标”的动画。它把**真实桌面操作**和**课堂节奏**绑在一起：

- **真实鼠标与键盘**：通过 Win32 移动真实指针、点击、输入文字，不是只画一个虚拟光标。
- **严格对齐校验**：实际指针位置、目标控件矩形、前台窗口、指针下最上层窗口四项都一致，才会执行点击；否则返回对齐失败，不盲点。
- **详细步骤讲解卡**：屏幕底部悬浮卡片显示当前步骤标题、详细做法、下一步提示，支持 Windows 离线语音朗读。
- **课堂确认弹窗**：默认每一步结束都弹出确认窗，只有你回答“会了，继续”/“再讲一遍”/“还有疑问”等之后才继续。
- **练习题与填空题**：可以弹出选择题、输入框填空题；答错保留重试，例题和练习题相同会被拦截，避免照抄答案。
- **实操环境门禁**：写代码、网安、单片机等课程必须先检查并确认环境，不会不问一声就安装软件或打开编辑器。
- **纯中文 / English**：插件详情页可选 Auto / 简体中文 / English，界面、弹窗、语音提示按单语显示，不混排。
- **打开插件即自动触发课堂**：插件启用期间会向每个会话（包括新建会话的第一条消息）注入常驻教学规则；无论你问知识点、作业题、概念还是操作问题，都必须先触发讲解师课堂，不能退回普通纯文字聊天。非代码知识课直接 `teacher_lesson action=start` + `teacher_step` 展开；写代码/实操课先 `ask_env` 环境确认。

## 它能做什么

### 一步一步教电脑操作

普通 AI 助手使用电脑时常常是“黑盒”：鼠标突然跳到某处、点了一下，你不知道它在干什么，也不知道为什么这样做。讲解师把每一步变成一次小型课堂：先讲方案，再指给你看，再做操作，最后确认你学会了没有。

- **真实窗口/控件定位**：解析目标窗口和 UI Automation 控件，精确指出输入框、按钮、菜单项。
- **整窗与窗口内相对位置**：可以指向整个窗口，也可以指向窗口内 0–1 比例的任意位置。
- **目标框跟随窗口**：目标窗口被其他窗口遮挡、落到后面、最小化或移出桌面时，目标框自动隐藏；重新完整可见时自动恢复；拖动或缩放目标窗口时目标框同步跟随。
- **指针光圈**：在真实指针周围显示提示光圈；目标不可见时与目标框一起隐藏。

### 像老师一样提问和确认

- **6 套自然换问法**：不机械复读“听懂了吗”；模型也可以结合当前步骤写出自然的问题和按钮文案。
- **自定义按钮**：支持“会了，继续 / 再听一遍 / 还有疑问 / 暂停”等默认之外的自定义选项。
- **二级卡点问法**：选择“还有疑问”后可以继续细分“哪里不会”。
- **填空题本地判题**：支持空格、全角括号、因数顺序容错；答错不清空输入、不关闭弹窗、不推进流程。
- **笔记与结尾提问**：课程结束可选择保留/删除笔记，也可在“还有哪里不会”输入框留下问题；选择弹窗、填空弹窗和结尾提问弹窗都支持拖动。

### 真实实操课：先检查环境，再动手

- **写代码默认 VS Code**：Python、算法、应用开发等纯写代码课程默认在 VS Code 中演示和操作；缺 VS Code 时提供“现在搭建并实操 / 教我下载并配置环境”，按官方安装包与向导逐步教学。
- **VS Code 中文语言包**：检测到英文界面且未装中文语言包时弹窗询问是否安装官方中文包。
- **Python 环境**：检测已安装 Python，缺失时按官方安装包引导安装、勾选 Add python.exe to PATH、验证并配置 VS Code 解释器。
- **真实运行与互动**：代码不能只写不跑；会展示真实输出、一起读报错并修正，再给不同的新题让你预测、改值或填空。
- **专用工具链**：抓包（Wireshark/Fiddler/Burp）、逆向（Ghidra/x64dbg/IDA/Frida）、数据库/虚拟机/Linux、单片机（Keil C51/STC-ISP/串口）等必须实际启动对应软件，先讲方案，完整例题演示真实结果，再出新练习验证。
- **非代码课**：物理、化学、数学等直接用记事本现场板书/推导，不走环境门禁、不强行要求 VS Code。

## 课堂是怎么上的

```text
你提出学习目标
  ↓
teacher_lesson → ask_env 环境确认（实操课必须完成）
  ↓
teacher_step：讲解卡 + 真实鼠标定位 + 对齐校验 + 操作 + 课堂确认
  ↓
teacher_check：读取学习者回答（会了 / 再讲一遍 / 哪里不会 / 暂停）
  ↓
teacher_lesson → ask：笔记保留/删除 + 结尾提问
  ↓
teacher_lesson → end：关闭讲解卡、目标框、指针光圈并收尾
```

> 点击讲解卡右上角 **×** 会立即关闭全部悬浮层、取消待答问题、停止语音并结束后台桥接进程；之后本轮不再继续，只有你明确要求重新开课时才会重新启动。

## 快速开始

1. 打开[最新发行页](https://github.com/dszxy/jiaoyu-jiangjieshi/releases/latest)，在 **Assets** 里下载以 **`-x64.exe`** 结尾的安装包：`Jiaoyu-Jiangjieshi-Setup-0.2.10-x64.exe`。
2. 双击安装包，按安装向导点击 **“安装”**。安装程序会：
   - 把插件解压到 `%LOCALAPPDATA%\Programs\Jiaoyu-Jiangjieshi\dsh-jiangjieshi`；
   - 如果检测到当前用户的 DSH Desktop 配置（`%USERPROFILE%\.dsh\profiles\desktop`），可选择自动注册插件行并写入默认配置（会先备份配置文件）；
   - 如果本机已安装 Python 3.10+ 且联网，可在安装时创建插件 `.venv` 并安装 `PySide6-Essentials`、`uiautomation`、`Pillow`、`comtypes` 等依赖。
3. 启动或重启 **DeepSeek Harness**。打开 **插件** 页面，确认 **教育讲解师（讲解师 / Live instructor）** 已启用；桌面底部会出现“讲解师已就位”的悬浮讲解卡。
4. **接入模型**：打开 DSH **设置 → 模型 / 账户**，登录 DeepSeek Harness 账号或添加模型服务商。详细步骤、API Key、兼容接口和手动配置见下方[配置模型](#配置模型)。
5. 在 **插件 → 教育讲解师** 详情页按需调整 **插件语言**、语音、默认编辑器等（也可直接编辑 profile 的 `cordis.patch.yml`，见[插件配置](#插件配置)）。
6. 在 DSH 对话里直接说：“教我 Python 入门，从环境检查开始”或“教我用 Excel 做一张成绩表”，讲解师就会开始上课。

> 安装包目前只提供 Windows x64 版本。它安装的是 DSH 插件，不是独立桌面应用，所以需要本机已有 DeepSeek Harness Desktop（`^0.3.0-rc.4`）。详细安装、升级、卸载与手动配置见[使用手册 · 安装与升级](docs/USAGE.md#安装与升级)。

<details>
<summary><b>从源码启动 / 手动安装（开发者）</b></summary>

<br>

在 Windows 上装好 [DeepSeek Harness Desktop](https://github.com/deepseek-ai)（`^0.3.0-rc.4`）、[Node.js 24 或更高版本](https://nodejs.org/)和 [Python 3.10+](https://www.python.org/downloads/)，然后在 PowerShell 里运行：

```powershell
git clone https://github.com/dszxy/jiaoyu-jiangjieshi.git
cd jiaoyu-jiangjieshi
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
```

然后在 DSH 中通过 Plugin Manager 安装本目录（等价于 `plugin_manager action=install_bundle target=<本目录绝对路径>`）。如果没有安装 Git，也可以直接从 GitHub 下载源码 ZIP 解压后把目录交给 DSH Plugin Manager。

也可以直接运行发布页里的安装包；安装包只包含插件源码和安装器，不包含 Python 解释器本身。完整开发者说明与历史验收记录保存在 [REFERENCE.md](docs/REFERENCE.md)。

</details>

## 配置模型

讲解师本身不保存聊天模型密钥，它使用 **DeepSeek Harness 已配置的模型服务**。第一次使用必须让 DSH 接入一个模型，才能开始对话和调用讲解工具。

### 方式 A：使用 DeepSeek Harness 账号（推荐）

1. 启动 DeepSeek Harness，打开 **设置 → 账户 / 模型**。
2. 登录你的 DeepSeek Harness 账号，或确认右上角账号已登录。
3. 在 **默认模型 / Agent 模型** 里选择模型（例如 `deepseek-flash`；也可按需要选择其他可用模型）。
4. 在对话里发送一条短消息（例如“你好”），确认模型能正常回复；能回复即表示模型接入成功，接着就可以让讲解师开课。

本机 profile 中对应的默认模型配置示例（`%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml`）：

```yaml
- id: agent-default-model
  name: "@deepseek-ai/dsh-agent-default-model"
  config:
    provider: deepseek-account
    model: deepseek-flash
```

> `provider` / `model` 的可用值取决于你安装的 DSH 版本与已接入的服务商，请以上层配置和 DSH 设置页实际显示为准；不确定时优先用界面选择。

### 方式 B：使用 API 服务商（DeepSeek、OpenAI 兼容、Anthropic 兼容）

1. 打开 DSH **设置 → 模型 / 服务商 → 添加服务商**。
2. 选择服务商类型：
   - **DeepSeek 官方 / API**：填入平台申请的 API Key，选择模型名称（例如 `deepseek-chat` / `deepseek-reasoner`，以官方当前模型列表为准）；
   - **OpenAI 兼容接口**：适用于中转站、自建网关、vLLM、Ollama 等兼容 `/v1/chat/completions` 的服务，填 Base URL、API Key、模型名；
   - **Anthropic 兼容接口**：填兼容网关的 Base URL、API Key、模型名。
3. 保存后，在 **默认模型 / Agent 模型** 中选择刚添加的服务商和模型。
4. 发一条测试消息确认能收到回复。API Key 只保存在 DSH 凭据存储或你本机 profile 配置中，**不要写进这个仓库、README 或公开截图**。

> 不同 DSH 版本的设置页名称可能略有差异；只要在设置里找到“模型 / 服务商 / 账户”入口即可。想从配置文件手动接入，请参考你的 DSH 版本文档或原有服务商配置，不要覆盖其他插件的行。

### 配置完成后如何验证

- DSH 能正常回复你的消息；
- 在对话里能看到 **教育讲解师** 的工具（`teacher_lesson`、`teacher_step`、`teacher_check`、`teacher_control`）；
- 在 DSH **插件** 页能看到“讲解师（Live instructor）”的欢迎讲解卡或已启用状态。

更详细的模型配置、服务商参数、手动 YAML 示例和排错步骤见 [使用手册 · 配置模型](docs/USAGE.md#配置模型)。

## 插件配置

有两种配置方式，任选其一即可：

### 方式一：在 DSH 插件详情页直接修改（推荐）

打开 **DSH → 插件 → 教育讲解师 / 讲解师**。详情页里有 **插件语言（Plugin language）** 下拉框：

- `自动`：跟随 Windows 系统语言；
- `简体中文`：悬浮讲解卡、确认/填空弹窗、按钮和提示全部中文；
- `English`：全部英文，不混排。

切换立即生效并保存到当前 profile 的 `cordis.patch.yml`。

### 方式二：编辑 profile 的 `cordis.patch.yml`

文件位置：`C:\Users\<你的用户名>\.dsh\profiles\desktop\cordis.patch.yml`。找到 `name: dsh-jiangjieshi` 的配置块（安装器会自动创建；如果手工安装且没有，请追加到文件末尾）：

```yaml
- id: jiangjieshi
  name: dsh-jiangjieshi
  config:
    autoStart: true          # 插件加载后自动启动桌面桥接并弹出欢迎讲解卡
    python: ""               # 留空自动寻找：JIANGJIESHI_PYTHON → 插件 .venv → PATH 的 python
    voice: true              # 是否使用 Windows 离线语音朗读
    defaultHoldMs: 4800      # 讲解卡高亮/进度默认时长（毫秒）
    questionTimeoutMs: 120000 # 课堂等待默认超时（毫秒）
    checkpointDefault: true  # 默认每一步都弹出课堂确认
    defaultCodeEditor: vscode # 编程课默认编辑器；设为 none 可关闭编辑器要求
    language: auto           # auto / zh / en；详情页下拉框会同步修改这里
  disabled: false
```

| 配置项 | 默认值 | 详细说明 |
|---|---|---|
| `autoStart` | `true` | 插件激活后是否自动启动后台桌面桥接并显示欢迎卡；关闭后不会主动弹卡 |
| `python` | `""` | Python 解释器绝对路径（例如 `C:\Python312\python.exe`）；留空按 `JIANGJIESHI_PYTHON` → `<插件目录>\.venv` → `PATH` 的 `python` 顺序查找 |
| `voice` | `true` | 使用 Windows 离线语音朗读当前步骤标题与详细做法；系统没有可用语音包时自动静默跳过，文字讲解仍正常 |
| `defaultHoldMs` | `4800` | 讲解卡进度/语音高亮默认时长；单次工具调用可用 `holdMs` 覆盖 |
| `questionTimeoutMs` | `120000` | `teacher_check` 默认等待学习者的最长时间（毫秒）；超时返回 `timedOut=true` |
| `checkpointDefault` | `true` | 每步默认弹出课堂确认（`understood / repeat / not_understood / pause`）；工具调用可单独设置 `checkpoint` |
| `defaultCodeEditor` | `vscode` | 写代码等实操课默认检查并要求的编辑器；`none` 关闭编辑器门禁，也可改成其他编辑器名 |
| `language` | `auto` | 插件界面语言：`auto` 跟随系统、`zh` 简体中文、`en` English |

修改后保存并重新加载/重新启用插件（或重启 DSH）即可生效；语言下拉框改动会自动热生效。

Python 依赖安装（当安装器没有自动安装成功时）：

```powershell
cd "$env:LOCALAPPDATA\Programs\Jiaoyu-Jiangjieshi\dsh-jiangjieshi"
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
```

> 如果系统有多个 Python，把 `python` 配置为上面的 `.venv\Scripts\python.exe` 绝对路径最稳妥；也可临时设置环境变量 `JIANGJIESHI_PYTHON`。

更详细的配置说明、验证方法与常见问题见 [使用手册 · 插件配置](docs/USAGE.md#插件配置)。

## 环境要求

- **系统**：Windows 10 / 11 x64（目标框、真实鼠标键盘控制、UI Automation 只支持 Windows）；
- **宿主**：DeepSeek Harness Desktop `^0.3.0-rc.4`；
- **Python**：3.10+（安装器可自动创建 `.venv` 并装依赖，或按上方源码步骤手动安装）；
- **字体**：中文 Windows 默认的 `Microsoft YaHei UI`（缺字体时界面可回退但不保证中文排版）；
- **语音**：Windows 离线 `System.Speech`；没有语音包时静默跳过，不影响文字课堂。

## 数据和权限

- 讲解师用你的本机账户权限运行 Python 桥接和真实鼠标/键盘操作；点击和输入都会直接作用于当前桌面，请只在可信环境使用。
- 目标窗口、UI Automation 控件、屏幕内容只在本机读取，用来定位与对齐校验；聊天内容、步骤讲解与题目由你配置的模型服务处理。
- 模型 API Key 由 DSH 的凭据/服务商配置管理；不要把它写进 `README`、`docs` 或公开配置示例。
- 发布包不包含 `.venv`、`node_modules`、`runtime/` 截图或个人配置；插件源码和文档采用 [MIT + No Capture License 1.1](LICENSE)，来源说明见 [docs/MITNC.md](docs/MITNC.md)。

## 常见问题

**不接模型能用吗？**<br>
不能。讲解师需要 DSH 对话模型来理解你的目标、生成步骤并调用工具；请先完成[配置模型](#配置模型)。

**支持 Mac 或 Linux 吗？**<br>
目前只支持 Windows x64。目标框、真实指针、UIA 控件定位和离线语音都依赖 Windows API。

**安装包下载很慢 / 打不开怎么办？**<br>
安装包在 GitHub Releases，国内网络可能较慢；可以重试或使用你稳定的网络环境。也可以在源码目录手动运行 `pip install -r bridge\requirements.txt` 后通过 DSH Plugin Manager 安装本地目录。

**安装后插件页面没有出现 / 没有讲解卡？**<br>
1) 确认已启动/重启 DeepSeek Harness Desktop；2) 打开 **插件** 页确认“教育讲解师”已启用；3) 检查 `%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml` 是否有 `name: dsh-jiangjieshi` 且 `disabled: false`；4) 确认 Python 依赖已安装（`python` 配置或 `.venv`）；5) 查看 `%LOCALAPPDATA%\Programs\Jiaoyu-Jiangjieshi\install.log`（安装器日志）。

**为什么目标框有时消失？**<br>
这是预期行为：目标窗口被其他窗口遮挡、在后台、最小化或移出桌面时目标框和指针光圈自动隐藏；窗口重新完整可见后自动恢复，拖动/缩放时同步跟随。详细的窗口跟随说明见[使用手册](docs/USAGE.md#目标框与窗口跟随)。

**没有语音 / 不想听语音？**<br>
把配置里 `voice` 改成 `false`，或在单次 `teacher_step` 上传 `speak: false`。系统没有中文语音包时插件会自动静默跳过。

**忘记关闭讲解窗口？**<br>
课程结束必须调用 `teacher_lesson action=end` 收窗；点击讲解卡右上角 × 也会结束整堂课并停止后台桥接，之后本轮不再继续。

## 参与开发

项目由 DSH Host 插件（`index.js` / `client.js`）、Python 桌面桥接（`bridge/`）和 Qt 悬浮窗组成。开发、测试与历史验收记录见 [docs/REFERENCE.md](docs/REFERENCE.md)；目录结构、单测命令、安装器构建和发布流程见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。测试命令：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s bridge/tests -p "test_*.py"
.\.venv\Scripts\python.exe -X utf8 -m ruff check --select F,E9 bridge
```

遇到问题或有想法，欢迎在 [Issues](https://github.com/dszxy/jiaoyu-jiangjieshi/issues) 提出。

## 许可证

**教育讲解师** 文档与代码采用 [MIT + No Capture License 1.1（MITNC-1.1）](LICENSE)，上游来自 [the-shop/mitnc](https://github.com/the-shop/mitnc)（v1.1），说明与来源见 [docs/MITNC.md](docs/MITNC.md)。`tdmrep.json` 按上游要求声明 TDM Reservation。分享时请保留版权与许可声明，完整条款以 [LICENSE](LICENSE) 为准。

- 中文详细文档：[docs/USAGE.md](docs/USAGE.md) · [docs/DETAIL.zh.md](docs/DETAIL.zh.md)
- English README: [README.en.md](README.en.md) · [docs/DETAIL.en.md](docs/DETAIL.en.md)
- 更新日志：[CHANGELOG.md](CHANGELOG.md)
- 发布说明：[docs/PUBLISHING.md](docs/PUBLISHING.md)

<p align="center">
  <img src="docs/images/cover.png" width="100%" alt="教育讲解师 · 每一步都确认，每个答案都认真回应">
</p>
