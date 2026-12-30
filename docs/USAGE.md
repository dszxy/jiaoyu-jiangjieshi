# 教育讲解师 使用手册

本手册面向使用者：从头安装、接入模型、配置插件、开始第一堂课，以及排查常见问题。开发者与历史验收记录见 [REFERENCE.md](REFERENCE.md)。

## 安装与升级

### Windows 安装版

1. 打开[最新发行页](https://github.com/dszxy/jiaoyu-jiangjieshi/releases/latest)，在 **Assets** 中下载 `Jiaoyu-Jiangjieshi-Setup-0.2.10-x64.exe`。文件名以 **`-x64.exe`** 结尾，适用于 Windows x64。
2. 双击安装包。如果 Windows SmartScreen 提示未知发布者，确认文件来自本仓库 Releases 后选择“更多信息 → 仍要运行”。
3. 在安装向导里确认安装目录，默认是：
   `%LOCALAPPDATA%\Programs\Jiaoyu-Jiangjieshi\dsh-jiangjieshi`
4. 按需勾选安装选项，然后点击 **安装**：
   - **注册到当前用户的 DSH Desktop 配置**（默认勾选）：若检测到 `%USERPROFILE%\.dsh\profiles\desktop`，安装器会把插件解压目录写入该 profile 的 `package.json`（`dependencies` 与 `dsh.profile.bundles`），并在 `cordis.patch.yml` 中追加 `jiangjieshi` 配置块（已有配置则保留不动）。修改前会自动备份为 `package.json.bak-时间戳` / `cordis.patch.yml.bak-时间戳`。
   - **创建 Python 虚拟环境并安装依赖**（需要本机已有 Python 3.10+，并且能访问 PyPI）：在安装目录创建 `.venv`，安装 `bridge/requirements.txt` 里的 `PySide6-Essentials`、`uiautomation`、`Pillow`、`comtypes` 等。首次安装需要几分钟，日志写入安装目录下的 `install.log`。
5. 点击完成后，启动或重启 **DeepSeek Harness Desktop**。
6. 打开 DSH 的 **插件** 页，确认出现并启用了 **教育讲解师（讲解师 / Live instructor）**。启用后桌面底部会出现“讲解师已就位”的欢迎讲解卡。

> 安装包只提供 Windows x64 版本；本插件必须依附 DeepSeek Harness Desktop，不是独立桌面应用。若本机没有安装 Python 或自动安装依赖失败，插件文件仍会安装，按下方“手动准备 Python 依赖”补齐即可。

### 手动准备 Python 依赖

安装器没有成功创建 `.venv`，或者你想使用已有 Python 环境时，在该插件安装目录运行：

```powershell
cd "$env:LOCALAPPDATA\Programs\Jiaoyu-Jiangjieshi\dsh-jiangjieshi"
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
.\.venv\Scripts\python.exe -c "import PySide6, uiautomation, PIL, comtypes; print('deps ok')"
```

如果系统没有 `py` 启动器，把 `py -3.12` 换成 `python` 或你的 Python 3.10+ 绝对路径。也可以在 DSH 配置里用 `python` 指定解释器（见下方“插件配置”）。

### 手动安装（不使用安装包）

适用于开发者或无法运行安装器的情况：

1. 从仓库克隆或下载源码：

   ```powershell
   git clone https://github.com/dszxy/jiaoyu-jiangjieshi.git
   cd jiaoyu-jiangjieshi
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
   ```

2. 在 DSH 中打开 **插件 → 安装本地插件 / Plugin Manager**，选择源码目录；等价于调用 `plugin_manager action=install_bundle target=<源码目录绝对路径>`。
3. 启用“教育讲解师”插件。没有 `.git` 或 Git 时，从 GitHub 下载源码 ZIP 解压后把目录交给 DSH Plugin Manager 也可以。

### 升级

- 再次下载最新发行页的 `Jiaoyu-Jiangjieshi-Setup-<版本>-x64.exe` 覆盖安装即可；安装器会覆盖插件文件，保留你的 `cordis.patch.yml` 已有配置（已有的 `jiangjieshi` 配置块不会重复追加）。
- 也可以手动用新版源码目录重新安装/替换，然后重启 DSH。

### 卸载

1. 关闭 DeepSeek Harness。
2. 在 `%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml` 中把 `name: dsh-jiangjieshi` 的块设为 `disabled: true`，或删除该块；在 `package.json` 的 `dsh.profile.bundles` 与 `dependencies` 中移除 `dsh-jiangjieshi`。
3. 删除安装目录 `%LOCALAPPDATA%\Programs\Jiaoyu-Jiangjieshi`（如有 `.venv` 也会一起删除）。
4. 重新启动 DSH。卸载前请先备份自己的 `cordis.patch.yml`。

## 配置模型

讲解师不内置聊天模型；它使用 DeepSeek Harness 已接入的模型来思考和调用工具。没有配置模型时 DSH 无法回复，也就不能开课。

### 方式一：DeepSeek Harness 账号登录（推荐）

1. 启动 DeepSeek Harness Desktop。
2. 打开 **设置 → 账户 / 模型**（英文界面通常是 Settings → Account / Models）。
3. 登录你的 DeepSeek Harness 账号；若已登录，确认账号状态正常、额度可用。
4. 在 **默认模型 / Agent 模型** 中选择一个可用模型，例如 `deepseek-flash`。
5. 在任意会话里发一句“你好”，确认模型正常回复。

默认模型在 profile 配置文件里对应 `agent-default-model`，示例：

```yaml
- id: agent-default-model
  name: "@deepseek-ai/dsh-agent-default-model"
  config:
    provider: deepseek-account
    model: deepseek-flash
```

> 可用模型列表与 provider 名称随 DSH 版本和服务商变化；**优先使用界面选择**，不要照抄示例覆盖你已有的模型配置。

### 方式二：添加 API 服务商

适合使用 DeepSeek API Key、其他中转站、自建 OpenAI 兼容 / Anthropic 兼容网关的用户：

1. 打开 DSH **设置 → 模型 / 服务商 → 添加服务商**（Settings → Models → Add provider）。
2. 选择接口类型并填写参数：

   | 服务类型 | 必填参数 | 说明 |
   |---|---|---|
   | DeepSeek 官方 / API | API Key、模型名（如 `deepseek-chat`、`deepseek-reasoner`，以官方当前列表为准） | Key 从 DeepSeek 开放平台申请 |
   | OpenAI 兼容接口 | Base URL、API Key（如服务端需要）、模型名 | 适用于中转站、自建网关、vLLM、Ollama 等兼容 `/v1/chat/completions` 的服务；Base URL 一般填到 `/v1` |
   | Anthropic 兼容接口 | Base URL、API Key、模型名 | 适用于提供 Anthropic 兼容接口的中转/自建服务 |

3. 保存服务商后，在 **默认模型 / Agent 模型** 里选择刚添加的服务商和模型。
4. 发消息验证能收到回复；如果报 401/403，检查 API Key；报 404，检查 Base URL 是否多了或少了 `/v1`；报超时，检查网络或代理。

**安全提醒**：API Key 只保存在 DSH 自己的凭据存储/profile 中，请不要写进仓库文件、README、公开截图或 Issue。若怀疑泄露，立即去服务商后台作废并重新生成。

### 方式三：手动检查配置文件

当前用户 profile 目录：`%USERPROFILE%\.dsh\profiles\desktop`。

- `cordis.patch.yml` 保存你的模型与插件配置；不要用本仓库的模板整体覆盖它，只修改自己的条目或使用 DSH 界面保存。
- `package.json` 的 `dsh.profile.bundles` 应包含 `dsh-jiangjieshi`，`dependencies` 应指向实际安装目录。
- 修改后需要重启 DSH 或重新加载插件。

### 验证模型与插件是否都就绪

1. 发一条普通消息 → 有回复说明模型正常；
2. 问“现在有哪些 teacher 工具”或在对话里发起“教我 Python 入门”→ 能看到讲解师开始环境确认，说明插件工具已挂载；
3. 底部出现悬浮讲解卡、指针移动时出现目标框/光圈 → 桌面桥接和 Python 依赖正常。

## 插件配置

### 界面里修改（推荐）

进入 **DSH → 插件 → 教育讲解师 / 讲解师**。详情页提供 **插件语言 / Plugin language** 下拉框：

- `自动 / Auto`：跟随 Windows 系统语言；
- `简体中文 / zh`：界面上所有文案为简体中文；
- `English / en`：所有文案为英文，不混排。

选择后立即生效并保存到当前 profile 的 `cordis.patch.yml`。

### 配置文件完整说明

编辑 `%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml` 里 `name: dsh-jiangjieshi` 的配置块；如果不存在，追加：

```yaml
- id: jiangjieshi
  name: dsh-jiangjieshi
  config:
    autoStart: true
    python: ""
    voice: true
    defaultHoldMs: 4800
    questionTimeoutMs: 120000
    checkpointDefault: true
    defaultCodeEditor: vscode
    language: auto
  disabled: false
```

| 键 | 默认值 | 说明与建议 |
|---|---|---|
| `autoStart` | `true` | 插件激活即启动桌面桥接并显示欢迎讲解卡；设为 `false` 后需要显式调用工具才弹出课堂 |
| `python` | `""` | 指定 Python 解释器绝对路径，例如 `C:\Users\me\AppData\Local\Programs\Jiaoyu-Jiangjieshi\dsh-jiangjieshi\.venv\Scripts\python.exe`。留空时按 `JIANGJIESHI_PYTHON` 环境变量 → 插件目录 `.venv` → PATH 的 `python` 顺序查找 |
| `voice` | `true` | 是否用 Windows 离线 `System.Speech` 朗读讲解卡。没有可用语音包或合成失败时静默降级，只显示文字 |
| `defaultHoldMs` | `4800` | 讲解卡高亮/进度默认时长（毫秒）；单次调用可通过 `holdMs` 覆盖 |
| `questionTimeoutMs` | `120000` | `teacher_check` 默认等待时长（毫秒）；超时返回 `timedOut=true` 并关闭弹窗 |
| `checkpointDefault` | `true` | 每一步默认弹出课堂确认，回答后才能继续下一步 |
| `defaultCodeEditor` | `vscode` | 编程/写代码类实操课默认检测并使用的编辑器；设为 `none` 关闭编辑器要求，或改成你现有的编辑器名称 |
| `language` | `auto` | 插件界面语言：`auto` 跟随系统、`zh` 简体中文、`en` English |

修改后保存并重新加载插件或重启 DSH。若语言是在插件详情页修改的，会自动热生效。

### Python 路径与环境变量

优先级从高到低：

1. 配置里的 `python`（非空）；
2. 环境变量 `JIANGJIESHI_PYTHON`；
3. 插件目录里的 `.venv\Scripts\python.exe`；
4. `PATH` 里的 `python`。

配置示例（使用安装器创建的虚拟环境）：

```yaml
- id: jiangjieshi
  name: dsh-jiangjieshi
  config:
    python: "C:/Users/你的用户名/AppData/Local/Programs/Jiaoyu-Jiangjieshi/dsh-jiangjieshi/.venv/Scripts/python.exe"
```

注意在 YAML 字符串里使用正斜杠或双反斜杠转义；路径含空格时整体加引号。修改后保存并重启 DSH。

## 第一次上课

> **自动触发新规矩（v0.2.10）**：只要插件处于启用/打开状态，所有新会话和新问题都会自动带上常驻教学规则；你不需要说“教我”或手动打开插件。提问知识点、作业题、概念或操作问题时，讲解师会直接弹出讲解卡/课堂确认（非代码知识课）或先弹出环境确认（写代码/实操课），不能只回复一大段纯文字。插件停用后该规则自动移除。

1. 在 DSH 新建或打开一个对话，先确认模型可以回复。
2. 直接告诉讲解师你想学什么，例如：
   - “教我 Python 入门，从环境检查开始，我电脑之前没装过 VS Code。”
   - “教我用 Wireshark 抓一次本机 HTTP 请求，先讲方案再演示。”
   - “教我解这道一元二次方程，用记事本板演。”
3. 实操课会先弹出 **实操环境确认**：按你的选择点“现在搭建并实操 / 教我下载并配置环境 / 只列计划 / 先讲理论 / 以后再说”；写代码课默认编辑器是 VS Code。
4. 进入讲解后，每一步会显示悬浮讲解卡、真实鼠标定位和目标框，并弹出课堂确认。点击“会了，继续”进入下一步；点“再讲一遍”会换个说法；点“还有哪里不会”可以追问。
5. 课堂最后会询问笔记保留/删除，并允许在“还有哪里不会”输入框留下问题。课堂结束后应关闭所有悬浮窗；点击讲解卡右上角 × 也会立即结束整堂课并关闭后台桥接。

### 四个工具（供模型调用，用户不必手动输入）

| 工具 | 作用 |
|---|---|
| `teacher_lesson` | 开课、询问环境（`ask_env`）、讲解（`say`）、提问（`ask`）、结束（`end`）、查看状态（`status`）、处理 VS Code 中文包选择（`vscode_lang`） |
| `teacher_step` | 显示步骤讲解卡，移动并对齐真实鼠标，指向/点击/悬停/拖动目标，弹出确认或填空题 |
| `teacher_check` | 等待并读取学习者在弹窗中的回答或填空提交；课堂结束会返回 `LESSON_ENDED_BY_USER` |
| `teacher_control` | 对已定位目标/物理坐标执行真实鼠标键盘动作（move / hover / click / double_click / right_click / middle_click / drag / scroll / key / hotkey / type_text / wait / screenshot / list_windows / inspect_window / cursor_pos） |

## 目标框与窗口跟随

- 目标框（TargetOverlay）只围绕当前目标窗口/控件；它每 45ms 检查目标窗口状态。
- 目标窗口被其他应用窗口**部分遮挡**、落到后面、最小化、移出桌面或 DWM 隐藏时，目标框与指针光圈自动隐藏。
- 目标窗口重新完整可见后，目标框与光圈自动恢复。
- 拖动或缩放目标窗口时，整个窗口目标框精确跟随；控件目标框按窗口移动量同步平移。
- 讲解师自己的讲解卡、确认/填空弹窗不会让目标框误判为“被遮挡”。

课堂结束或点击讲解卡 × 后，目标框和光圈关闭；如果窗口仍完整可见，下一次讲解步骤会重新显示。

## 常见问题与排错

### 安装后插件页没有“教育讲解师”

检查以下位置：

1. `%USERPROFILE%\.dsh\profiles\desktop\package.json` 的 `dsh.profile.bundles` 是否包含 `dsh-jiangjieshi`，`dependencies` 是否有 `"dsh-jiangjieshi": "link:..."`（路径指向安装目录）。
2. `%USERPROFILE%\.dsh\profiles\desktop\cordis.patch.yml` 是否有 `id: jiangjieshi`、`name: dsh-jiangjieshi`、`disabled: false`。
3. 安装目录下是否有 `package.json`、`index.js`、`client.js`、`bridge\`、`icon.png`、`LICENSE`。
4. 重启 DSH Desktop；若仍不显示，把安装目录通过 DSH Plugin Manager 手动安装一次。

### 插件启用了但没有悬浮讲解卡

- 确认配置 `autoStart: true`；
- 确认 Python 依赖齐全：在插件目录运行 `.\.venv\Scripts\python.exe -c "import PySide6, uiautomation, PIL, comtypes; print('ok')"`；
- 查看 `%LOCALAPPDATA%\Programs\Jiaoyu-Jiangjieshi\install.log` 或 DSH 插件日志；
- 在配置里显式指定 `python` 路径，或设置环境变量 `JIANGJIESHI_PYTHON` 后重启 DSH。

### 模型回复失败 / 无法调用讲解工具

- 先用普通消息确认模型可用；检查 DSH 账号登录状态、额度、API Key、Base URL、代理。
- 确认 DSH 对话中已挂载“教育讲解师”的工具（插件启用后通常自动提供 `teacher_lesson` / `teacher_step` / `teacher_check` / `teacher_control`）。
- 如果只是普通聊天正常但工具不出现，重新启用插件或重启 DSH。

### 目标框不显示 / 瞬间消失

这是新版本的正常保护逻辑：只要目标窗口被其他窗口挡住一部分、在后台、最小化或超出屏幕，目标框就会隐藏。把目标窗口切到前台并让完整窗口可见，目标框会自动恢复；拖动/缩放窗口时它会跟随。

### 语音没有声音

- 把 `voice` 设为 `false` 可关闭语音；
- Windows 10/11 离线语音依赖系统语音包，没有合适语音包时会静默跳过；
- 单次讲解可传 `speak: false`。

### 安装器 / 依赖安装失败

- 本机未装 Python：先安装 [Python 3.10+](https://www.python.org/downloads/)，安装时勾选 **Add python.exe to PATH**；或在安装向导取消自动依赖，安装后按“手动准备 Python 依赖”处理。
- PyPI 网络慢：配置 pip 镜像后重试，或直接使用已有的 Python 环境并在 `python` 配置里指向它。
- 重复安装不影响已有笔记/文档；卸载前请保留自己的 `cordis.patch.yml`。

## 发布与校验（供维护者）

- 发布页：<https://github.com/dszxy/jiaoyu-jiangjieshi/releases/latest>
- 安装包命名：`Jiaoyu-Jiangjieshi-Setup-<版本>-x64.exe`
- 校验：下载后可用 PowerShell 计算 SHA256 并与发行说明中的 `SHA256SUMS.txt` 比对：

```powershell
Get-FileHash .\Jiaoyu-Jiangjieshi-Setup-0.2.10-x64.exe -Algorithm SHA256
```

- 构建安装器和发布新版本的命令见 [DEVELOPMENT.md](DEVELOPMENT.md) 与 [PUBLISHING.md](PUBLISHING.md)。
- 许可证：MITNC-1.1（见 [LICENSE](../LICENSE) 与 [MITNC.md](MITNC.md)）。
