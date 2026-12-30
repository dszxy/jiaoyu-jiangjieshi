# DSH教育插件 · 教育讲解师（讲解师 / Live instructor）

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](https://github.com/the-shop/mitnc/blob/v1.1/LICENSE)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D4)
![DSH: ^0.3.0-rc.4](https://img.shields.io/badge/DSH-%5E0.3.0--rc.4-4f46e5)

> 让 DeepSeek Harness 像老师一样：**边讲清楚这一步怎么做，边用真实鼠标指向并操作对应窗口控件，每一步先问“听懂了吗？还有哪里不会？”，得到回答后再继续。**

**中文文档** · [English README](README.en.md) · [English details](docs/DETAIL.en.md) · [更新日志](CHANGELOG.md) · [MITNC 许可证集成说明](docs/MITNC.md) · [发布到 GitHub](docs/PUBLISHING.md)

- 项目名称：**教育讲解师**
- 插件包名：`dsh-jiangjieshi`
- 展示名称：**讲解师**（英文：Live instructor）
- 当前版本：`0.2.7`（**目标框实时跟随目标窗口：窗口被其他窗口遮挡、跑到后面或最小化时隐藏，完整可见时自动恢复；拖动/缩放目标窗口时目标框同步移动；** **课堂结束必须 `action=end` 关闭全部讲解窗口；点击讲解卡 × 会关掉全部悬浮窗并终止后台讲解桥接进程、本轮结束**；多孔碳块透明图标；纯中文/纯英文自由切换；详细讲解卡；自然换问法；填空题本地判题 + **例题与练习题不同校验（不能照抄例题答案）**；选择/填空/结尾弹窗可拖拽；讲解卡 × 结束整堂课；保留/删除笔记 + 结尾提问；技术实操环境门禁 + VS Code/Python 自动探测 + 缺 VS Code 时官网下载安装包/向导安装教学；**VS Code 英文界面缺中文包时弹窗询问是否安装中文语言包，随后按选择直接配置或逐步教学 Python 环境；代码课必须实际运行并教运行快捷键（Shift+Enter / Ctrl+F5 / Ctrl+` / ▷）并与学习者互动**；代码课默认 VS Code，网安抓包/逆向工程/单片机等专用工具链另算且必须实际启动工具、讲方案、例题演示再出新练习，物理化学等非代码课直接用记事本不走环境门禁）
- 目标 DSH：`^0.3.0-rc.4`（本机 0.3.0-rc.4）
- 平台：Windows 10/11（使用真实的 Win32 鼠标/键盘、UI Automation 与 Windows 离线语音）
- 状态：MVP 已真机验收通过（见“验收”）

---

## 1. 它解决什么问题

普通 AI 助手使用电脑时常常是“黑盒”：鼠标突然跳到某处、点了一下，用户不知道它在干什么，也不知道为什么要这样做；点完又直接进入下一步，学习者有没有跟上完全不知道。

**讲解师的交互闭环：**

```
激活插件
  └─ 桌面上自动浮现「步骤讲解卡」（网易云歌词条式的悬浮外观）
        ├─ 核心动作标题（一句话）
        ├─ 详细做法（主体，不是歌词）
        ├─ 预期结果 / 注意点 / 下一步提示
        └─ 离线语音可朗读同一份内容

agent 调用 teacher_step
  ├─ 1. 讲解卡更新为这一步的详细做法
  ├─ 2. 解析真实窗口 / 控件矩形（UIA BoundingRectangle）
  ├─ 3. 窗口置前 → 平滑移动真实鼠标 → 回读 GetCursorPos
  ├─ 4. 校验：指针偏差 ≤2px、在目标矩形内、目标窗口在前台、指针下窗口就是目标
  │      └─ 任一失败：ALIGNMENT_MISMATCH，停下，绝不点击
  ├─ 5. 对齐才允许 click / double_click / right_click / hover
  └─ 6. 弹出「课堂确认」弹窗：问法随步骤自然变化（如“这一步跟上我的节奏了吗？
          哪里还觉得绕，直接点给我看”），按钮也随语境改写（如“跟上了，往下走”
          / “再用个例子说一遍” / “有点卡，想再问一下” / “先停一下，我消化消化”）
            ├─ 选“有点卡，想再问一下” → 二级弹窗换着问卡点：
            │   具体动作没看明白 / 不清楚为什么这样做 / 鼠标指的位置没看清 / 我打字跟你说
            └─ 若本步带 fill 参数 → 弹窗变为「填空」：显示输入框 + 提交答案，
                学习者自己打字；答错保留弹窗显示反馈、可修改重试；答对才返回 understood

agent 调用 teacher_check 等待点击/提交
  ├─ understood      → 可按计划进入下一步（填空题还会返回 correct=true、input、attempts）
  ├─ repeat          → 不要前进，换一种讲法重讲
  ├─ not_understood  → 不要前进，先针对 detail 解释或聊天追问
  ├─ pause           → 暂停
  ├─ 自定义选项      → teacher_lesson action=ask 的选项原样返回（如 keep/delete/later）
  └─ timedOut        → 弹窗关闭，在聊天里自然追问用户，禁止继续下一步

未调用 teacher_check / 用户已答但未读取 → teacher_step、teacher_lesson say/ask 被硬拦截

学习者点击讲解卡右上角 ×
  ├─ 立即隐藏讲解卡 + 确认/填空/提问弹窗 + 鼠标光圈 + 目标框
  ├─ 取消未回答的问题并停止语音；课堂标记 endedByUser=true、active=false
  ├─ 正在等待的 teacher_check 立即返回 ERROR LESSON_ENDED_BY_USER
  └─ 后续 teacher_step / teacher_check / teacher_control / say / ask / ask_env
       一律返回 LESSON_ENDED_BY_USER；Agent 应立刻简短结束本轮，不继续、不重新开窗
     （只有用户明确要求重新开课时，新的 teacher_lesson start 才会解除结束状态）
```

### 现场笔记工作流（数学演算、软件操作课）

1. Agent 先让 Notepad 新建**独立标签**（例如 Ctrl+N；不要动用户原本打开的标签），在空白页现场写板书/例题/步骤。
2. 每个关键步骤用 `teacher_step` 在记事本里指向对应内容并弹窗确认；数学题可加 `fill` 直接让学习者在弹窗里填写答案，按回车提交、答错重试。
3. 课程结束调用 `teacher_lesson action=ask`，选项设为「保留笔记 / 删除笔记 / 先保留，稍后决定」，并传 `reply` 开启“还有哪里不会？”结尾提问框；再 `teacher_check` 读取结果：
   - 只点选项：返回 `id=keep/delete/later`；`delete` 时仅关闭本次新建的记事本标签（用 Ctrl+W，不保存），绝不关闭或覆盖原有文件。
   - 只写问题并点“发送问题”：返回 `id=followup、followupText`；先在聊天里认真回答问题，再重新询问笔记保留/删除。
   - 写了问题又点了选项：同时返回选项 id/label 与 `followupText`；先回答问题，再按选项处理笔记。
4. 如果课程属于**技术实操类**（写代码、配置单片机、软硬件项目、网络安全等）：结尾在笔记/提问处理之后，**先实际检查本机已有环境**，再调用 `teacher_lesson action="ask_env"` 并把检查结果传进 `installed` 与 `missing` 数组；没有传检查结果会被 `ENV_CHECK_REQUIRED` 拦下：
   - 环境已就绪（`missing` 为空）→ 弹窗是「直接开始实操 / 先看检测结果 / 先只讲理论 / 以后再说」，不重复安装已有组件；
   - 缺组件（`missing` 非空）→ 弹窗是「现在搭建并实操 / 教我下载并配置环境 / 先看需要装什么 / 先不搭建，只讲理论 / 以后再说」；`setup_env` 是我直接搭建，`guide_env` 是我一步步教你下载、安装和配置；未得到对应选择前不安装依赖、不改环境。
   - 编程/写代码类默认使用 VS Code 作为编辑器；若检查结果没有提到 VS Code，`ask_env` 会自动把它归入 `missing`，不会假装已经安装。

**硬性约束（已写入代码与单测）：**

1. 讲解卡主体是 `detail`（详细步骤教学），`teacher_step` 缺少 `detail` 直接返回 `DETAIL_REQUIRED`。
2. 鼠标动作成功必须同时满足：实际指针位置与目标点一致、落于 UIA 目标矩形内、目标窗口已在前台、Z 序最上层覆盖该点的窗口就是目标窗口。否则 `ALIGNMENT_MISMATCH` 且不点击。
3. 课堂确认默认开启（`checkpointDefault=true`）。上一问未答、或已答但未通过 `teacher_check` 读取，不允许进入下一步。
4. **提问不僵硬、不复读**：Agent 应结合刚讲的具体动作/位置/结果，用 `question` 写出当步的自然追问；`options` 与 `detailOptions` 可按语境改写按钮措辞（语义 id 不变）。如果 Agent 不写 `question`，插件内置 6 套自然问法 + 二级卡点问法，逐次轮换；语音朗读会把当步讲解和这句追问连在一起说。
5. 绘制层（光标光圈、目标框、讲解卡、确认弹窗）与校验层共用同一物理像素坐标系；不是只画动画假装移动鼠标。落地后若 Windows/外部抖动导致几像素偏差，会闭环重设一次并再次回读，最终校验仍严格按实测坐标判定。
6. 悬浮层使用普通顶层窗（非 Qt.Tool）+ Win32 `WS_EX_TOOLWINDOW`/`HWND_TOPMOST`；切到记事本、DSH 或其他外部窗口时不会被自动隐藏或盖到后面。**不做周期性重申置顶**，这样 Windows 开始菜单、Win+X/快捷键面板和 Alt-Tab 等系统顶层界面能够正常盖在课堂弹窗之上，不被抢回焦点。
7. 填空题：`fill.answers` 至少一个非空标准答案；弹窗内答错不清空、不关闭、不产生可推进的回答，答对或点“再讲一遍/给点提示”才结束等待。
8. 选择弹窗、填空弹窗和结尾提问弹窗共用同一个 `QuestionOverlay`，支持按住顶部“⋮⋮ 可拖动”握把或卡片空白处/文字区域拖动到任意位置；按钮、输入框和发送/提交按钮仍正常工作，拖动结束后保持置顶。
9. 目标框（TargetOverlay）只标注当前完整呈现的目标窗口：窗口被其他窗口遮挡、落到后面、最小化或移出桌面时自动隐藏；重新完整可见时自动恢复；拖动或缩放目标窗口时目标框位置同步更新；主讲人自己的讲解卡/弹窗不会让目标框误隐藏。指针光圈与目标框可见性同步，目标不可见时一并隐藏。

---

## 2. 目录结构

```
dsh-jiangjieshi/
├─ package.json                # DSH bundle / 显示元数据
├─ cordis.patch.yml            # 插件行与默认配置
├─ index.js                    # Host 半：生命周期 + 4 个工具 + Config + JSON-RPC
├─ client.js                   # Client 半：插件详情页的“插件语言”下拉框（自动/中文/English）
├─ README.en.md                # English README
├─ CHANGELOG.md                # 版本与变更记录
├─ LICENSE                     # MIT + No Capture License (MITNC-1.1)，见 docs/MITNC.md
├─ tdmrep.json                 # TDM reservation（TDM-Reservation: 1）
├─ docs/DETAIL.{zh,en}.md      # 中文 / 英文插件详情页文档
├─ docs/MITNC.md               # MITNC-1.1 集成说明（上游 the-shop/mitnc v1.1）
├─ docs/mitnc/                 # 上游 MITNC-1.1 原文与模板（原样保留）
├─ bridge/
│  ├─ jiangjieshi_host.py      # Qt/Qt 主线程 + RPC worker
│  ├─ service.py               # 教学/对齐/确认/控制业务逻辑（Qt-free）
│  ├─ winapi.py                # Win32 光标/键鼠/窗口/DPI/overlay 样式
│  ├─ targeting.py             # UIA 枚举窗口、控件解析、相对坐标
│  ├─ overlays.py              # 悬浮步骤讲解卡 / 课堂确认弹窗 / 光标光圈 / 目标框
│  ├─ qa.py                    # 课堂确认状态机（线程安全，单测覆盖）
│  ├─ tts.py                   # Windows System.Speech 离线朗读（按界面语言选语音）
│  ├─ i18n.py                  # 运行时可切换语言（auto/zh/en）与英文状态/标题映射
│  ├─ envcheck.py              # 只读环境探测：VS Code/Python/注册表已安装工具，不写注册表不安装
│  ├─ requirements.txt
│  └─ tests/
│     ├─ test_qa.py            # 17 个问答状态机测试（含填空判题、重试、通用选择、结尾提问）
│     ├─ test_service_contract.py  # 16 个契约/对齐测试（含环境预检/就绪分支、实操环境确认、VS Code 默认、× 结束整堂课）
│     ├─ test_i18n.py          # 2 个中英文切换测试（英文默认文案/环境弹窗、live language.set）
│     ├─ test_env_policy.py    # 9 个环境/教学策略测试（开始前门禁、自动探测 VS Code/Python、专用工具不强制 VS Code、非代码课直接用记事本、官网下载/安装包教学、VS Code 中文包弹窗与门禁、例题≠练习题校验、抓包/逆向等专用技术上手操作+方案+例题+新练习）
│     ├─ fixture_target.py     # 真机验收靶窗
│     ├─ live_question_drag.py # 真实鼠标拖动选择/填空弹窗回归测试
│     └─ live_windows_smoke.py # 真实鼠标/窗口/弹窗点击验收脚本
├─ locale/{zh,en}.json
├─ icon.png                    # 用户提供的多孔碳块素材（去白底、透明 256×256 PNG）
├─ assets/teacher-icon-source.jpg  # 图标原始素材（构建用，不进发布 files）
├─ tools/make_icon.py          # 从原始素材重建透明图标的脚本
├─ tools/publish_github.py     # 通过 GitHub REST API 一键创建仓库/上传（令牌仅读环境变量）
├─ DESIGN.md                   # 详细设计与路线图
├─ LICENSE                     # MITNC-1.1（上游 the-shop/mitnc v1.1，已替换版权人为本项目）
└─ .venv/                      # 本机开发用（Junction → 已装依赖的 Python 3.12 环境；不纳入仓库）
```

## 3. 安装与本地开发

### 3.1 本机已经完成

本机插件工作区的 `.venv` 是指向 `carbon_wear_analysis/.venv` 的 Junction（Python 3.12.14），其中已安装 `PySide6-Essentials 6.12.1`、`uiautomation 2.0.29`、`Pillow`、`comtypes` 等。直接安装本插件目录即可。

### 3.2 在另一台 Windows 机器上

```powershell
cd dsh-jiangjieshi
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r bridge\requirements.txt
```

需要 Python 3.10+、Windows 10/11、已安装 `Microsoft YaHei UI` 字体（中文 Windows 默认有）。语音功能使用系统 `System.Speech` 里的中文/默认语音，没有语音包时会静默跳过语音，文字讲解照常工作。

### 3.3 在 DSH 中启用

- 通过 DSH Plugin Manager 安装本地目录 `dsh-jiangjieshi`（等价于 `plugin_manager action=install_bundle target=<本目录绝对路径>`）。
- 启用后桌面底部自动出现“讲解师已就位”的悬浮讲解卡；停用插件时进程被清理，悬浮窗关闭。
- 若找不到 Python，可在配置中指定 `python`（绝对路径），或设置环境变量 `JIANGJIESHI_PYTHON`。

### 3.4 配置项（`cordis.patch.yml`）

| 键 | 默认 | 说明 |
|---|---|---|
| `autoStart` | `true` | 插件激活即启动桌面桥接并弹出讲解卡 |
| `python` | `""` | 指定解释器绝对路径；留空依次用 `JIANGJIESHI_PYTHON`、插件 `.venv`、PATH 的 python |
| `voice` | `true` | 是否用 Windows 离线语音朗读同一份讲解内容 |
| `defaultHoldMs` | `4800` | 讲解卡高亮/进度时长（毫秒） |
| `questionTimeoutMs` | `120000` | `teacher_check` 默认等待时长 |
| `checkpointDefault` | `true` | 每步默认弹出课堂确认 |
| `defaultCodeEditor` | `vscode` | 编程/写代码类实操环境默认编辑器。`ask_env` 检测/核验本机是否安装默认编辑器，未安装时放进缺失列表并弹窗；设为 `none` 可关闭编辑器要求，或改用其他编辑器名称 |
| `language` | `auto` | 插件界面语言：`auto`（跟随系统语言）/ `zh` / `en`。可在 DSH 插件详情页的下拉框中自由切换，立即生效并持久化；选中文显示纯中文界面，选 English 显示纯英文界面（不混排） |

修改配置后重新加载插件行（HMR / 重新启用）即可生效。

### 3.5 技术实操课的强制开场流程（v0.2.2）

0. **先判断是不是代码课**：物理、化学、数学等与代码沾不上边的课，直接用 **记事本** 现场板书/推导，不走环境弹窗、不检查也不要求 VS Code（别人电脑可能没装 VS Code）；VS Code 与记事本里的教学方式一致：`teacher_step` 指向窗口内真实位置，`teacher_control` 输入文字/快捷键，每步课堂确认。
1. **判断类型**：写代码（Python 基础、算法、应用开发、脚本等）默认用 **VS Code**；网安抓包（Wireshark/Fiddler/Burp 等）和单片机/嵌入式（Keil C51/STC-ISP/串口工具/对应 IDE 等）属于专用工具链，按各自工具单独处理，不强制 VS Code。
2. **实际检测**：写代码类调用 `teacher_lesson action=ask_env` 时，可省略 `installed/missing`，由插件只读探测本机 VS Code 与 Python（也可以传已核实结果）；专用主题传 `needs` 或真实检测数组。
3. **先弹窗再开始**：必须在 `action=start` 前调用 `ask_env` 并调用 `teacher_check` 等待学习者选择。没有完成这一步，`start` / `say` / `teacher_step` 一律返回 `ENV_CONFIRM_REQUIRED`，不会打开任何编辑器或弹出空白课堂。
4. **缺 VS Code 时的弹窗**：列出缺失的“VS Code（默认编辑器）”，提供“现在搭建并实操”和“教我下载并配置环境”。前者由助手用官方安装包和向导协助安装并逐步讲解；后者按固定顺序当堂教学：打开官网 `https://code.visualstudio.com/Download` → 点 Windows User Installer（x64）下载 → 到“下载”文件夹确认安装包 → 双击/打开安装包启动安装向导 → 接受协议、保持默认位置与组件、勾选 Add to PATH / Open with Code → 安装完成后启动 VS Code 验证。每一步都用 `teacher_step` 指向真实按钮并等待确认。
5. **一次环境确认只开一堂课**：`env_choice` 在 `start` 成功后清零；下一堂写代码/专用实操课需要重新检测和弹窗确认。
6. **VS Code 中文语言包**：检测到 VS Code 已安装且为英文界面/未装中文语言包时，编码课 `start`/`step` 返回 `VSCODE_LANG_CONFIRM_REQUIRED`；调用 `teacher_lesson action=vscode_lang` 会弹出“要不要下载中文语言包”选择框（`install_zh_pack` / `keep_en`），用 `teacher_check` 读取。选安装则指导通过扩展面板或 `code --install-extension MS-CEINTL.vscode-language-pack-zh-hans` 安装官方中文包并重启 VS Code；选不用则保留英文界面。
7. **随后处理 Python 环境**：已有 Python 就检查版本并在 VS Code 选择/配置解释器（必要时装官方 Python 扩展）；缺少 Python 时，`setup_env` 由助手按官方安装包直接安装配置并验证 `python --version`，`guide_env` 则弹窗/一步步教学习者从 python.org 下载、启动安装向导、勾选 Add python.exe to PATH、验证并配置 VS Code。学习者若需在“你帮我配置”和“一步步教我”之间选择，会弹窗询问。
8. **代码要运行、要互动、要教快捷键**：不能只展示不运行的代码；写到可运行小段就实际运行，展示真实输出、一起读报错并修正，再让学习者预测输出/改值/填空/自己运行。必须用 `teacher_step` 指向 VS Code 真实按钮/菜单并说明：`Shift+Enter` 运行当前选中行/选区（Python 交互窗口）、`Ctrl+F5` 运行整个文件、点右上角 ▷ 运行按钮、按 `Ctrl+`` 打开集成终端后输入 `python hello.py` 回车；每步等待课堂确认。
9. **例题与练习必须不同**：因式分解/函数等填空题若卡片上有例题/解题过程，要写入 `fill.example: {prompt, answer}`；练习的 `prompt` 和 `answers` 必须是数字/条件不同的新题、答案不同，不能直接照抄例题。插件会校验，题干或答案与例题相同会返回 `FILL_SAME_AS_EXAMPLE`。
10. **结束必须收窗、× 关闭即彻底结束**：最后一步完成或学习者说不用继续时，必须调用 `teacher_lesson action=end` 关闭讲解卡、确认/填空弹窗、目标框和指针光圈，不能把总结卡留在屏幕上；点击讲解卡右上角 × 会立即隐藏并关闭全部悬浮层、取消待答问题、停止语音，同时退出后台讲解桥接进程（下次明确要求新课时再由 Host 自动重启）；本轮所有后续操作停止，只简短结束对话。
11. **抓包/逆向等专用计算机技术也要上手**：不能只讲概念。环境确认后实际启动并操作对应软件（Wireshark/Fiddler/Burp、Ghidra/x64dbg/IDA/Frida、数据库/虚拟机/Linux、Keil/STC-ISP 等）：先说明方案（目标、工具、阶段、预期现象），用完整例题边操作边展示真实结果，再给条件/样本/数值不同的新练习题或填空让学习者预测、动手/作答并验证纠错；不能把例题本身当练习题。

---

## 4. 四个 Agent 工具

| 工具 | 作用 |
|---|---|
| `teacher_step` | **核心教学原子步骤**：讲解卡显示 `text`（核心动作）+ `detail`（详细做法）；定位/置前目标；真实鼠标移动并核验对齐；对齐才执行动作；默认弹出课堂确认。提供 `fill`（`answers / prompt / placeholder / hint / wrong`）时改为带输入框的填空题，答错可重试。未读取上一回答时拒绝继续。 |
| `teacher_check` | 等待并读取课堂确认弹窗的回答。`understood / repeat / not_understood(detail) / pause / timeout`；填空题答对返回 `correct=true、input、attempts`；`teacher_lesson action=ask` 的自定义选项原样返回（如 `keep / delete / later`）；若开启 `reply` 提问框，单独发送问题返回 `id=followup、followupText`，输入文字并点选项则同时返回选项和 `followupText`；`action=ask_env` 在环境已就绪时返回 `start_practice / review_env / theory_only / later`；缺少组件时返回 `setup_env / guide_env / env_plan / theory_only / later`。 |
| `teacher_lesson` | 课堂/讲解卡控制：`start / say / ask / ask_env / pause / resume / dismiss / end / status`。`say` 只能做纯讲解；`ask` 弹出自定义选择题（如“保留笔记 / 删除笔记 / 稍后决定”），并可用 `reply` 加一个“还有哪里不会？”输入框；`ask_env` 发起“是否搭建实操环境”的选择。均受待回答确认拦截，不能绕过对齐去操作。 |
| `teacher_control` | 底层观察与控制：`list_windows / inspect_window / screen_info / cursor_pos / move / hover / click / double_click / right_click / middle_click / drag / scroll / key / hotkey / type_text / wait / screenshot`。鼠标类动作同样过对齐校验。 |

### `teacher_step` 示例

```json
{
  "title": "在 VS Code 中启动检测系统",
  "index": 1,
  "total": 3,
  "text": "第一步：点击绿色“开始检测”按钮",
  "detail": "先把鼠标移到中间的绿色“开始检测”按钮再单击。点对了，下面会同时出现原图、OpenCV、YOLO 和融合四张预览图，并显示最大下凹 22.0 px。没出现预览就说明没有点到，我会停下，不会继续下一步。",
  "nextText": "看到四视图后，下一步带你打开“算法过程”",
  "target": {
    "window": "弓检  |  受电弓碳滑块智能磨损检测系统",
    "control": "开始检测",
    "role": "button",
    "index": 0
  },
  "action": "click",
  "checkpoint": true
}
```

返回关键字段：

```json
{
  "ok": true,
  "code": "AWAITING_FEEDBACK",
  "data": {
    "seq": 2,
    "alignment": {
      "aligned": true,
      "requested": [795, 846],
      "actual": [795, 846],
      "errorPx": 0,
      "insideTargetRect": true,
      "foregroundMatched": true,
      "pointerWindowMatched": true
    },
    "awaitingFeedback": true,
    "question": { "id": "q1", "phase": "understanding", "options": ["understood", "repeat", "not_understood", "pause"] }
  }
}
```

随后**必须**调用：

```json
// teacher_check
{"questionId": "q1", "timeoutMs": 120000}
```

然后根据 `data.id` 行动：`understood` 才可继续；`repeat` / `not_understood` 要重讲或解释；`pause` 停下；`timeout` 在聊天里自然追问。

### 填空题示例

```json
{
  "text": "填空练习：x²+8x+12=(x+__)(x+__)",
  "detail": "找乘积为12、和为8的两个数，写出完整的因式分解结果。",
  "target": {"window": "无标题 - Notepad", "process": "notepad.exe", "relativeX": 0.5, "relativeY": 0.5},
  "action": "hover",
  "checkpoint": true,
  "fill": {
    "prompt": "填空：x²+8x+12=(x+__)(x+__)，写出完整的因式分解结果。",
    "answers": ["(x+2)(x+6)", "(x+6)(x+2)"],
    "placeholder": "(x+?)(x+?)",
    "hint": "两个数的乘积为12，和为8。",
    "wrong": "还差一点：检查两个数的乘积和一次项系数。"
  }
}
```

答错会留在弹窗中显示反馈并可继续输入；输入 `（x + 6）（x + 2）` 这类带空格/全角括号/因数顺序不同的答案也能通过本地规范化判题。因为只有答对或点击“再讲一遍/给个提示/暂停”才会产生 `teacher_check` 可读的回答，答错不会让 Agent 误以为可以继续。

### 笔记保留 / 删除示例

```json
{
  "action": "ask",
  "question": "今天的现场笔记，你想保留还是删除？",
  "title": "笔记处理",
  "options": [
    {"id": "keep", "label": "保留笔记", "style": "primary"},
    {"id": "delete", "label": "删除笔记"},
    {"id": "later", "label": "先保留，稍后决定"}
  ],
  "reply": {
    "placeholder": "还有哪里不会？可以在这里写一句…",
    "button": "发送问题"
  }
}
```

随后 `teacher_check`：
- 点选项 → 返回 `keep / delete / later`（若输入框里写了文字，会附带 `followupText`）；
- 只发送输入框里的问题 → 返回 `id="followup"、followupText`；Agent 需要先回答，再重新询问笔记保留/删除；
- 删除只关闭本次新建的记事本标签且不保存，保留则留下标签，稍后决定则不动。

### 实操环境确认示例（写代码 / 单片机 / 项目 / 网安）

```json
{
  "action": "ask_env",
  "topic": "51 单片机串口实验",
  "needs": ["Keil C51", "STC-ISP", "USB 转串口驱动"],
  "installed": ["Keil C51 9.60"],
  "missing": ["STC-ISP", "USB 转串口驱动"]
}
```

调用前必须先实际检查本机：把已安装/已就绪的组件与版本放进 `installed`，把缺失项放进 `missing`（两者至少提供一个；全都没有也传 `[]`）。若两者都省略，`ask_env` 直接返回 `ENV_CHECK_REQUIRED`，不会弹出任何选择。

- **条件一：`missing` 非空（缺组件）** → 弹窗标题「实操环境准备」，提示列出“已检测到已安装：…；还需准备：…”，选项：`setup_env / guide_env / env_plan / theory_only / later`。
- **条件二：`missing` 为空（已就绪）** → 弹窗标题「实操环境已就绪」，提示列出“已检测通过：…”，选项：`start_practice / review_env / theory_only / later`，不出现安装/重装选项。

对于 Python / Java / 前端 / 后端 / 脚本 / 开发项目等编程类主题，如果传入的 `installed` / `missing` / `needs` 都没有提到 VS Code，`ask_env` 会把「VS Code（默认编辑器）」自动归入 `missing`（不会假设已安装）；若检查结果已包含 VS Code 则走“环境已就绪”分支。非编程主题（如 51 单片机 + Keil）不会强行塞入 VS Code。默认值可通过 `defaultCodeEditor` 配置修改。

`teacher_check` 返回（缺组件分支）：
- `setup_env` → 直接搭建：先检查已有环境，再安装/改配置，过程用 `teacher_step` 逐步讲解并确认；
- `guide_env` → 教我下载并配置环境：先确认系统与已有软件，给出来源，当堂一步步教学下载、安装和配置，解释每步原因并检查结果；
- `env_plan` → 只列需要安装的软件、版本、占用空间与步骤，不立即安装；
- `theory_only` → 不安装、不卸载、不改配置，只讲理论或模拟演示；
- `later` → 暂缓环境搭建，不修改环境。

`teacher_check` 返回（环境已就绪分支）：
- `start_practice` → 直接开始实操，不要重复安装或重装已有环境；
- `review_env` → 先把已检测到的组件与版本说明给学习者，再询问是否开始实操；
- `theory_only` → 不改环境，只讲理论或模拟演示；
- `later` → 暂缓实操，不修改环境。

### 目标写法

- 原生 Win32 / Qt 控件：`{"window": "窗口标题片段", "control": "按钮文字", "role": "button"}`，可先用 `teacher_control action=inspect_window` 查看可用控件名。
- 仅窗口整体：`{"window": "..."}`，目标为窗口中心。
- 窗口内近似位置（例如 Electron 内部控件未暴露 UIA 时）：`{"window": "...", "relativeX": 0.5, "relativeY": 0.88}`，工具会明确返回 `precision: "window-relative"` 且仍校验指针在窗口内、窗口在前台、指针下窗口一致。
- 直接物理像素：`"x": 795, "y": 846`（与 `target` 二选一）。

## 5. 真机验收

本机实际运行结果：

- **单元测试**：`python -m unittest discover -s bridge/tests -p "test_*.py" -v` → **46/46 通过**（含课堂确认问法轮换、自定义按钮措辞、二级问法、反馈拦截、对齐四条件、填空题正确/答错重试/规范化、通用选择弹窗、笔记保留删除流程、结尾提问与选项同时返回、环境预检必需/就绪与缺失分支、实操环境确认五种分支、编程类默认 VS Code / 可配置编辑器、点击 × 结束整堂课后所有后续动作被拒、英文默认文案与语言热切换、开始前环境门禁 ENV_CONFIRM_REQUIRED、自动探测 VS Code/Python、专用工具链不强制 VS Code、物理化学等非代码课直接用记事本且无环境门禁、官网下载/安装包/向导与运行快捷键教学文案、VS Code 英文缺中文包弹窗及选择/门禁、例题与练习题同题或同答案被 `FILL_SAME_AS_EXAMPLE` 拒绝、抓包/逆向等专用技术课获得上手操作+先讲方案+例题演示+不同新练习的教学要求）。
- **真实桌面验收**：`python -m bridge.tests.live_windows_smoke`
  1. 启动独立 Qt 靶窗（标题「讲解师对齐测试靶窗」，含“开始演示”“确认结果”两个按钮）。
  2. `teacher_step` 自动置前靶窗、解析 UIA 按钮矩形、移动真实鼠标、校验对齐并点击 → 靶窗自身状态文字变为 **状态：已点击“开始演示”**，返回 `aligned: true`。
  3. 未回答确认时再次 `teacher_step` → 返回 `FEEDBACK_PENDING`，被硬拦截。
  4. 通过 UIA Invoke 点击弹窗“听懂了，继续” → `teacher_check` 返回 `understood`。
  5. 第二步点击“确认结果” → 靶窗状态变为 **已点击“确认结果”**；弹出二级“哪里不会？”→ 点击“为什么要这样做”→ `teacher_check` 返回 `not_understood` + `detail.id="why"`。
  6. `teacher_lesson end` 关闭全部悬浮层并退出桥接。
- **界面截图**：`runtime/live-test/live-step1-question.png`、`runtime/live-test/live-step2-detail-question.png`、`runtime/live-test/live-end.png`。

验收日志：`runtime/live-test-output.txt`。

### DSH 内真机补充验收（0.1.2）

- **记事本现场课**：用 `teacher_lesson start` + `teacher_step` + `teacher_check` 在 Notepad 新标签里完成 4 步因式分解课（x²+5x+6、x²+7x+10、x²-5x+6），学习者 4 次点击确认后写入总结；原标签未动。
- **填空题实测**：`fill` 弹窗输入 `(x+1)(x+12)` → 弹窗保留并提示“还差一点…（第 1 次尝试）”；改为 `（x + 6）（x + 2）` → 通过规范化判题关闭，`teacher_check` 返回 `correct=true、attempts=2、input=（x + 6）（x + 2）`。
- **切换外部窗口实测**：填空弹窗打开时把前台切到 DSH 窗口，等待 1.8 秒后截图确认弹窗与讲解卡仍位于最上层（非 Tool 顶层窗 + 一次性置顶，不依赖周期定时器）。
- **Windows 系统界面边界实测**：去掉周期性重申置顶后，在填空弹窗打开时按 Win 打开开始菜单，开始菜单正常盖在弹窗与讲解卡之上，不再被抢回；修复了周期置顶压住开始菜单/Win+X 面板的问题。
- **保留/删除笔记实测**：`teacher_lesson action=ask` 弹出「今天的现场笔记，你想保留还是删除？」三选项，点击「先保留，稍后决定」→ `teacher_check` 返回 `id=later`。
- **结尾提问框实测（v0.1.3）**：`action=ask` 加 `reply` 后，弹窗同时显示笔记三选项与「还有哪里不会？」输入框、发送按钮；输入「值域还是不太懂，怎么办？」点「发送问题」→ `teacher_check` 返回 `id=followup、followupText=值域还是不太懂，怎么办？`，消息要求先在聊天里认真回答问题、再重新询问笔记处理且不要擅自删除。单测覆盖“只发问题”和“写问题同时选选项”两种情况（总计 29/29 通过）。
- **实操环境确认实测（v0.1.5）**：`teacher_lesson action=ask_env` 传入主题「51 单片机串口通信实验」与需求「Keil C51 / STC-ISP / USB 转串口驱动」，弹窗逐项列出环境需求；选择「先不搭建，只讲理论」→ `teacher_check` 返回 `id=theory_only`，消息明确禁止安装、卸载或修改环境。单测覆盖 `setup_env / guide_env / env_plan / theory_only / later` 五个分支及编程类 VS Code 默认编辑器（总计 31/31 通过）。
- **编程默认 VS Code / 教学下载配置实测（v0.1.5）**：`ask_env` 在已传入检查结果后，「Python 写代码入门」缺少 VS Code 时自动补上「VS Code（默认编辑器）」；点击「教我下载并配置环境」→ `teacher_check` 返回 `id=guide_env`，消息要求先确认系统与已有软件，再当堂一步步教学下载、安装与配置并检查每步结果。
- **环境预检实测（v0.1.6）**：
  1. 不传 `installed/missing` 直接调用 `ask_env` → 返回 `ENV_CHECK_REQUIRED`，不弹窗；
  2. 传 `installed=["Python 3.12.14"]、missing=["Node.js 20+"]` → 自动发现 VS Code 未检测到，弹窗提示已安装项与缺失项，并提供“现在搭建并实操 / 教我下载并配置环境 / …”；
  3. 传 `installed=["VS Code 1.105", "Python 3.12.14"]、missing=[]` → 弹窗变为「实操环境已就绪」，只提供“直接开始实操 / 先看检测结果 / 先只讲理论 / 以后再说”，不询问安装。
- **选择/填空弹窗真实拖拽实测（v0.1.7）**：运行 `python -m bridge.tests.live_question_drag`（独立 QuestionOverlay + 真实 Win32 鼠标拖动）→ 选择弹窗从握把拖 `(860,300) → (1090,195)`，再从题干文字区拖 `→ (920,275)`，拖动后用真实点击成功触发“选项 A”；填空弹窗拖动 `(900,320) → (1080,230)`，拖动后点击输入框、键入 `7` 并点“提交答案”成功收到 `7`。退出码 0。
- **讲解卡 × 结束整堂课实测（v0.1.8）**：开始课堂并弹出待回答的选择弹窗后，用真实鼠标点击讲解卡右上角 × → 截图中讲解卡、选择弹窗和所有悬浮层立即消失；`teacher_check` 返回 `ERROR LESSON_ENDED_BY_USER`，状态为 `active=false、endedByUser=true、status=已结束（用户关闭）`；随后调用 `teacher_step` 仍被 `LESSON_ENDED_BY_USER` 拒绝、没有移动鼠标或重开窗口。只有新的 `teacher_lesson action=start` 才会重置该状态。
- **中英文自由切换实测（v0.2.1）**：在 DSH **插件 → 讲解师** 详情页下拉框 `Plugin language / 插件语言` 中先用真实鼠标+键盘选择 `English` → 下拉框、说明文字和“Saved”均为纯英文，底部欢迎讲解卡即时变为纯英文（Live instructor / Standing by），配置写入 profile 的 `cordis.patch.yml`（`language: en`）；再选择 `简体中文` → 整个下拉框区域、保存提示和欢迎卡立即变为纯中文，配置写为 `language: zh`；再切回 `English` → 保存提示显示纯英文 `Saved`，欢迎卡恢复纯英文。`teacher_lesson status` 同步返回 `title=Live instructor class`、`status=Standing by`。`client.js` 语法检查、`index.js` 语法检查、ruff 通过，单元测试 35/35。截图：`runtime/language-pure-zh.png`、`runtime/language-pure-en.png`。
- **技术实操环境门禁 / VS Code 自动检测 / 官网安装包教学实测（v0.2.2）**：单元测试 40/40。新增 `envcheck.py` 只读探测本机 VS Code（PATH、常见安装目录、应用版本）与 Python；`ask_env` 对写代码类在省略 `installed/missing` 时自动探测并弹窗，缺失 VS Code 时列出“VS Code（默认编辑器）”并给出“现在搭建并实操 / 教我下载并配置环境”；`guide_env` 消息固定给出打开官网 `https://code.visualstudio.com/Download` → 点击 Windows User Installer（x64）下载 → 在“下载”文件夹确认并打开安装包 → 启动安装向导 → 接受协议/默认选项/Add to PATH/Open with Code → 安装完成后启动 VS Code 验证的逐步教学顺序，并要求每步用 `teacher_step` 指向真实按钮等待确认。抓包/网安/单片机主题不强制加入 VS Code，显式 `code=true` 才按写代码默认处理。未完成环境确认直接 `start` / `say` / `teacher_step` 返回 `ENV_CONFIRM_REQUIRED`，不会打开编辑器。
- **截图证据**：`runtime/fill-popup.png`、`runtime/fill-popup-after-switch.png`、`runtime/fill-popup-wrong.png`、`runtime/notes-choice-popup.png`、`runtime/closing-reply-popup.png`、`runtime/env-choice-popup.png`、`runtime/env-choice-programming.png`、`runtime/env-missing-prechecked.png`、`runtime/env-ready-popup.png`、`runtime/close-x-before.png`、`runtime/close-x-after.png`、`runtime/language-pure-zh.png`、`runtime/language-pure-en.png`。

## 6. 已知边界与诚实说明

- **平台**：仅 Windows。Win32 `SetCursorPos` / `mouse_event` / `keybd_event` / `SendInput` 与 UIAutomation 是真实系统调用，不是模拟演示。
- **UIA 覆盖范围**：Qt、Win32、WinForms/WPF 等暴露 UIA 树的窗口可精确到控件；部分 Electron/Chromium 窗口默认不暴露内部 Web 控件（本机 DSH Web GUI 只暴露标题栏按钮），这些窗口请用窗口内相对坐标或直接坐标，工具返回 `precision: "window-relative"` / `point`，不会谎称校验了具体控件。若窗口被其他顶层窗口遮挡、未置前或指针被用户移动，校验会失败并拒绝点击。
- **多显示器/缩放**：桥接进程启用 Per-Monitor V2 DPI 感知并固定 Qt 缩放为 1，在本机 2560×1600 / 150% 缩放验证了 Win32、UIA、Qt 光标三者一致。异 DPI 多屏布局尚未在第二块物理屏上实测。
- **权限**：`teacher_step` 会主动把目标窗口置前并移动真实鼠标；课堂确认弹窗会获得焦点。运行期间请不要与自动鼠标争抢；遇到 `ALIGNMENT_MISMATCH` 请重新观察窗口，不要重试盲点。
- **安全**：`teacher_control` 可执行任意键盘/鼠标操作（包括快捷键）；只应在用户明确要求讲解/操作的场景使用。`teacher_step` 的讲解内容与操作目标绑定，但最终教学判断仍由 Agent 负责。`ask` 只负责弹出选择并把学习者选择原样返回；删除/保存笔记等动作由 Agent 在执行前核对本次新建的 Notepad 标签，切勿关闭用户原有文件。
- **笔记删除边界**：Notepad 11 关闭含未保存修改的标签可能触发“保存更改？”提示；若学习者选择删除，Agent 应只对本次新建的标签发送 Ctrl+W 并在出现提示时点“不保存”，后续可接入自动处理，但当前不自动删任何文件。
- **语音**：Windows 离线 SAPI；若无可用语音包会静默（返回 `voice.error`），不影响文字讲解。语音时长不做逐字对齐，讲解卡进度条只是可视节奏。
- **性能**：每次 `teacher_step` 会重新枚举 UIA；目标窗口控件树很大时可能耗时数秒（有 2600 节点/6 秒上限）。默认隐藏/点击穿透的悬浮层不参与指针下窗口判定。
- **版本**：`engines.dsh: ^0.3.0-rc.4`；DSH 升级后请按 `dsh-doc` 重新确认工具/生命周期 API。

## 7. 设计参考（GitHub 类似项目）

本项目为原创实现；以下项目仅作为交互与视觉方向参考：

- [YardonYan/FloatLyric](https://github.com/YardonYan/FloatLyric)：纯 Electron 悬浮歌词，进度跟随、透明区点击穿透、拖动/锁定/多屏；对应本项目的“底部悬浮条 + 进度 + 可拖动/点击穿透”。
- [d-alonso10/LyricSync](https://github.com/d-alonso10/LyricSync)：Electron/React 悬浮歌词组件；对应“圆角半透明卡片”的视觉语言。
- [Jinkra/XJ-DesktopLyrics](https://github.com/Jinkra/XJ-DesktopLyrics)：逐字/逐行歌词填色、仅歌词文字接收鼠标；对应本项目的卡拉 OK 式头部高亮与“仅交互区接收鼠标”的取舍。
- [farzaa/clicky](https://github.com/farzaa/clicky)：住在光标旁的 AI 老师，能看屏幕、讲解并指向内容；对应“讲解师”角色定位。
- [Critical-Reynolds/show-me-how](https://github.com/Critical-Reynolds/show-me-how)：虚拟光标滑到控件、圈出高亮并等待用户完成；对应“目标框 + 真实指针 + 等待课堂确认”的节奏。

---

更详细的状态机、坐标契约、失败语义与后续路线见 [DESIGN.md](DESIGN.md)。

---

## 8. 许可证（MITNC-1.1）

本项目采用 **MIT + No Capture License（MITNC-1.1）**，而不是不带附加条件的普通 MIT：

- 许可证原文与说明来自 [the-shop/mitnc](https://github.com/the-shop/mitnc)（`v1.1`）；根目录 [LICENSE](LICENSE) 已按上游方式替换版权人行为 `Copyright (c) 2026 教育讲解师 contributors`。
- 上游原文与模板保留在 [docs/mitnc](docs/mitnc/)，集成记录见 [docs/MITNC.md](docs/MITNC.md)；根目录 [tdmrep.json](tdmrep.json) 声明 `TDM-Reservation: 1`。
- 简而言之：除许可证定义的 **Excluded Party** 外，使用、复制、修改、合并、发布、分发、再许可和出售均被允许；商业使用、fork 与转售对未触发排除条款的任何人免费。它 **不是 OSI 开源许可证**，请以完整 [LICENSE](LICENSE) 文本为准。
- `package.json` 的 `license` 字段使用 npm 自定义许可证写法 `"SEE LICENSE IN LICENSE"`。

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](https://github.com/the-shop/mitnc/blob/v1.1/LICENSE)
