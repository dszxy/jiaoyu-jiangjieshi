# 讲解师 · 设计说明

## 1. 产品目标与黄金原则

**目标**：把“AI 控制电脑”从黑盒动作变成可理解、可跟随、可打断的真人教师式讲解。

**黄金原则（按优先级）：**

1. **讲解与操作同源**：同一个 `teacher_step` 调用同时产生讲解卡内容 `text/detail`、目标矩形、鼠标路径、语音朗读和课堂确认；不存在“讲 A、指 B”。
2. **指针-窗口-讲解完美吻合**：鼠标移动后必须从系统回读实际位置，并在点击前验证：
   - `GetCursorPos` 实测位置与目标中心偏差 ≤ 2px；
   - 实测算术坐标位于 UIA 控件的 `BoundingRectangle` 内；
   - `GetForegroundWindow()` 是目标顶层窗口；
   - Z 序最上层、覆盖该点且非透明/非自身的窗口句柄 = 目标顶层窗口。
   任一失败立即 `ALIGNMENT_MISMATCH`，**不点击**。
3. **主体是详细教学，不是歌词**：悬浮卡片外观借鉴网易云歌词条（圆角深色玻璃、悬浮置顶、进度条、头部卡拉 OK 高亮），但主体内容是 `detail`：这一步**具体怎么做、看哪里、做完后的预期结果、注意事项**。`detail` 必填。
4. **先确认再继续，不盲目下一步**：每个 `teacher_step` 默认弹出课堂确认；学习者必须点击选项。模型调用 `teacher_check` 读取答案：听懂→继续；再讲→重讲；还有哪里不会→二级追问；暂停→停；超时→聊天里问。未读取确认前再次 `teacher_step` / `teacher_lesson say` 被代码拒绝。
5. **诚实失败**：无法定位目标、窗口不在前台、指针下窗口不对、控制器截断搜索等，都返回明确错误码与原因，不把“讲了”伪装成“做了”。

## 2. 进程与线程模型

```
DSH Desktop Host (Electron main / Node)
 │  index.js
 │  ├─ ctx.effect: 激活时 spawn Python bridge；卸载时发送 shutdown 并回收
 │  ├─ teacher_lesson / teacher_step / teacher_check / teacher_control
 │  └─ newline JSON-RPC over stdin/stdout (id, method, params)
 ▼
Python bridge (`.venv` Python 3.12, -u -m bridge.jiangjieshi_host)
 │
 │  RPC worker thread (bridge.jiangjieshi_host.RpcWorker)
 │  ├─ 逐行读 stdin，串行 dispatch
 │  ├─ UIAutomation 初始化在该线程（COM STA 独立）
 │  ├─ targeting：窗口/控件解析
 │  └─ winapi：光标、鼠标、键盘、窗口、前台校验
 │        ▲ 同步 UI 请求（UiBridge.request 信号 → Qt 主线程 → done Event）
 │        ▼
 │  Qt 主线程 (QApplication)
 │  ├─ LyricsOverlay   悬浮步骤讲解卡（1240×292；标题/高亮/详细讲解/进度）
 │  ├─ QuestionOverlay 课堂确认弹窗（问题 + 4 按钮；二级“哪里不会？”）
 │  ├─ CursorHalo      96×96 真实光标光圈（16ms 跟随 GetCursorPos）
 │  └─ TargetOverlay   全虚拟桌面点击穿透目标框 + 标签
 │
 └─ SpeechEngine：Windows PowerShell + System.Speech（离线 SAPI，可禁）
```

**为什么 UI 操作要同步？** `teacher_step` 在 worker 线程中移动到目标前，要先确认讲解卡/目标框已显示且歌词窗已切换为点击穿透；否则悬浮层可能挡住真实点击。`UiBridge.request` 发到主线程执行，主线程设置完控件状态后 `done.set()`，worker 才继续。

## 3. 坐标契约（对齐的地基）

- 进程启动最早阶段调用 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`。
- 在导入 PySide6 前设置：
  - `QT_ENABLE_HIGHDPI_SCALING=0`
  - `QT_SCALE_FACTOR=1`
  - `QT_SCREEN_SCALE_FACTORS=1`
- 实测本机（2560×1600，系统缩放 150%）：
  - `win_get_cursor = (1336, 491)` 与 `QCursor.pos = (1336, 491)` 一致；
  - `QScreen.geometry = (0,0,2560,1600)`，DPR=1；
  - UIA `BoundingRectangle`、Win32 `GetWindowRect`、`GetCursorPos`、Qt 全局坐标全部是物理屏幕像素。
- 所有对外返回的坐标都注明 `coordinateSpace: "physical-screen-pixels"`。移动鼠标用 `SetCursorPos`；点击/滚轮用 `mouse_event`；组合键 `keybd_event`；Unicode 文本用 `SendInput(KEYEVENTF_UNICODE)`（不污染剪贴板）。
- 活动目标框/光标光圈：
  - `CursorHalo` 每 16ms 读实际 `GetCursorPos()`，把 96×96 点击穿透顶层窗口移动到 `cursor - 48`；绘制中心光环 = 真实指针位置。不是独立动画。
  - `TargetOverlay` 使用 UIA 解析出的物理矩形，画出 5px 外扩的圆角框 + 目标中心十字 + 顶部标签“目标 · 控件名 · 已对齐/引导中/未对齐”。
  - 两者都设置 `WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`，不抢焦点、不在任务栏出现、不参与 `top_window_at` 判定。
- 悬浮讲解卡在移动鼠标/点击期间通过 `WS_EX_TRANSPARENT` 临时点击穿透，避免气泡盖住目标时误拦截点击；动作完成后恢复可拖动/可关闭。课堂确认弹窗可获焦点（用户点按钮）。

## 4. 目标解析与对齐校验

### 4.1 `target` 解析（targeting.py）

1. 遍历 UIA 根节点顶层窗口（可见、非最小化、有标题、面积>80×50、非 Progman/任务栏），按 `window` 标题（精确>包含）、`process` 进程名过滤。
2. 取最高 Z 序匹配；若指定 `control`，在窗口内 BFS 查找控件（角色过滤；Name 精确优先，其次包含；`index` 选择；最多 2600 节点/6 秒，超时截断会标记 `truncated`）。
3. 返回 `kind=control|window|window-relative`、`rect`、`point`、`label`、`precision`、原始 `spec`。
4. 有 `relativeX/relativeY` 时，目标点 = 窗口矩形内按比例换算；仍带窗口矩形用于校验。

### 4.2 置前与重新解析

若 `focus=true` 且动作不是 `none`：
- 若目标最小化则 `ShowWindow(SW_RESTORE)`；
- `AttachThreadInput + BringWindowToTop + SetForegroundWindow`，必要时 `SwitchToThisWindow`；
- 校验 `GetForegroundWindow()==目标顶层窗口`，最多等 0.6s；失败返回 `FOCUS_FAILED`，不移动鼠标。
- 置前后重新解析控件矩形（窗口最大化/恢复/滚动都可能改变矩形）；失败返回 `TARGET_LOST_AFTER_FOCUS`。

### 4.3 移动与校验

```
before = GetCursorPos()
actual = move_cursor_smooth(tx, ty)   # easeOutCubic，默认 520ms，每帧 SetCursorPos
# 闭环落地：若外部抖动/系统舍入导致偏差 >1px，最多重设两次并重新 GetCursorPos；
# 不修改返回的 actual，最终校验完全按实测值判定。
error  = max(|actual.x - tx|, |actual.y - ty|)
```

| 检查 | 控件/窗口目标 | 点目标 |
|---|---|---|
| 指针偏差 | ≤2px | ≤3px |
| 在目标矩形内 | 必须 | — |
| 目标窗口为前台 | `GetForegroundWindow` 相等 | — |
| 指针下顶层窗口 | `top_window_at(actual)` 相等（跳过自身透明层） | 记录但不作硬条件 |
| 在虚拟桌面内 | 必须 | 必须 |

`alignment` 结果包含 `requested/actual/errorPx/targetRect/insideTargetRect/foregroundMatched/pointerWindowMatched/pointerWindow/targetWindow/verificationMethod/checkedAt`，并从工具结果返回。UI 同步更新：移动中=琥珀，已对齐=青绿，不对齐=红。

### 4.4 动作顺序

```
hide_question (无)
→ 显示新讲解 + 开始语音
→ 解析目标；必要时置前；重新解析
→ 更新目标框（引导中） + 讲解卡点击穿透
→ 平滑移动真实鼠标 → 校验
   ├─ 失败：目标框变红，讲解卡状态“对齐失败 · 未执行点击”，返回 ALIGNMENT_MISMATCH
   └─ 成功：目标框变青绿，执行 click/hover/move
→ 恢复讲解卡交互、记录点击后的前台窗口/目标是否存在
→ 打开课堂确认（默认）→ 返回 awaitingFeedback=true
```

## 5. 课堂确认状态机（qa.py）

```
                 open(question)
        ┌──────────────────────────┐
        │  phase=understanding     │
        │  (questionId=qN)         │
        └────┬───────┬───────┬─────┘
  understood │ repeat │ pause │ not_understood
             ▼        ▼       ▼        │
          resolved(qN)             phase=detail
                                       │ how/why/where/chat
                                       ▼
                                  resolved(qN) [id=not_understood, detail={id,label}]

wait(qid, timeout):
  - 已有答案（含 wait 之前已点击）→ 立即返回；清除 active
  - 超时 → 清除 active，UI 隐藏弹窗，返回 timedOut=true
  - dismiss/cancel → 返回 dismissed/ended 并释放等待线程
```

- `open()` 时若已有未回答问题，会抛 `PendingQuestionError`；`teacher_step`/`say` 还会检查 `status.pendingId` 非空（说明用户已点击但模型还没用 `teacher_check` 收走），返回 `FEEDBACK_READY`，防止“点了再讲一遍却被忽略”。
- 问题 UI 是**独立顶层窗口** `jiangjieshiQuestionWindow`，比讲解卡更靠上，含课堂确认标题、主问题、说明、四个按钮、底部提示；选择“还有疑问/卡点”语义（id=`not_understood`）后同一窗口切换为二级卡点提问和四个按钮。
- **自然提问与抗僵化**：`CHECKPOINT_VARIANTS` 内置 6 套「一级追问 + 二级卡点问法 + 按钮措辞」，每次 `teacher_step` 按 `checkpoint_style_index` 轮换；同时 Agent 可用 `question/hint/footer/options/detailOptions` 按当步内容定制（例如问“刚才绿色按钮和蓝色光圈对齐那一刻，为什么需要多这一步？”），语义 id 仍为 `understood/repeat/not_understood/pause` 与 `how/why/where/chat`，`teacher_check` 路由不受文案影响。若 Agent 不写 `question` 也不会重复固定句。
- 语音同步：当步有课堂确认时，离线朗读文本为 `text。detail。question`，一次合成，确保读到的问题与弹出的问题一致，不会出现“耳朵听到一句、屏幕问另一句”。
- 纯逻辑与 UI 解耦：`QuestionController` 无线程依附 Qt，11 个单测覆盖点击/等待/超时/取消/并发、自定义按钮与二级文案；`test_service_contract.py` 8 个测试覆盖问法轮换、自定义覆盖、detail 必填、反馈拦截与对齐判定。

## 6. 讲解卡视觉与内容层次

- 顶部：`讲解师` 胶囊（带呼吸点） + 课堂标题 + 右侧状态 + 步骤编号 `01/03` + 可拖动区域/关闭。
- 第一层：核心动作标题 `text`（32→22px 自适应），左到右进度高亮（卡拉 OK 风格，仅作节奏提示）。
- **主体层**：`detail` 详细做法（22→18px 自动缩小，最多约 4 行；超长省略号）；左侧 accent 竖条标识“讲解区”。
- 底部：下一步提示/“完成后先确认：这一步听懂了吗？” + 细进度条。
- 动画：首次显示淡入（windowOpacity 0.35→1，180ms）；进度按 `holdMs` 推进；暂停冻结；变色由 `tone` 控制（normal/asking/success/warning/error）。
- 语音：`SpeechEngine.speak(f"{text}。{detail}")`，新一句自动停止上一句；SAPI PID 不阻塞 UI；如果不可用只是没有声音，不阻断流程。
- 关闭按钮只隐藏讲解卡（hover/拖动可用）；停用插件或 `teacher_lesson end` 自动清理全部悬浮层。

## 7. DSH 集成

- `package.json`：`dsh.bundle.patch=./cordis.patch.yml`，`engines.dsh=^0.3.0-rc.4`，导出 `./locale/*.json` 与 `./icon`，`files` 包含全部运行文件与 README；本地目录链接安装，`.venv` 不进发布包。
- `cordis.patch.yml` 插入一行 `id: jiangjieshi, name: dsh-jiangjieshi` 配置默认值。
- `index.js`：
  - `inject=['tools']`；注册 4 个工具，定义输入 JSON Schema、输出 schema 和紧凑 render。
  - `ctx.effect` 负责 autoStart 与清理：`bridge.stop()` 写 `shutdown` RPC 并 `.stdin.end()`，900ms 未退出则 kill。
  - Python 解释器顺序：`config.python` → `JIANGJIESHI_PYTHON` → 插件 `.venv` → PATH `python`。
  - 状态：JSON-RPC id 匹配、启动超时 30s、请求超时（`teacher_check` 为等待+15s，其余 25–80s）；stderr 只保留尾部用于错误说明；stdout 非协议内容仅记录不执行。
- 本地化：`locale/zh.json`、`locale/en.json` 的 `meta.title` / `meta.description` 说明能力、用法与限制。
- 图标：使用用户提供的多孔碳块素材 `assets/teacher-icon-source.jpg`，由 `tools/make_icon.py` 裁去顶部水印条、去除白底与左下角绿色水印，生成 256×256 透明 PNG `icon.png`（111,622 字节 < 256 KiB）。原始图保存于 `assets/` 供追溯；发布 `files` 仅带透明成品。参考项目仅作交互研究，未复用其代码或素材。

## 8. 失败码与处理建议

| 错误码 | 含义 | 下一步建议 |
|---|---|---|
| `TEXT_REQUIRED` / `DETAIL_REQUIRED` / `DETAIL_TOO_LONG` | 讲解内容不合格 | 补全 `text`（标题）和 `detail`（详细做法） |
| `FEEDBACK_PENDING` | 上一课堂确认未回答 | 先 `teacher_check` 或 `teacher_lesson dismiss`；不要继续讲 |
| `FEEDBACK_READY` | 用户已点击但还没读取 | 先 `teacher_check` 读取回答，再决定继续/重讲 |
| `TARGET_WINDOW_NOT_FOUND` | 无匹配可见窗口 | `teacher_control list_windows` 重新看标题 |
| `TARGET_CONTROL_NOT_FOUND` / `INDEX_OUT_OF_RANGE` | 控件未暴露或同名索引越界 | `inspect_window` 看控件；Electron 用 `window+relativeX/Y` 或 x/y |
| `FOCUS_FAILED` | 窗口无法置前 | 不要移动/点击；让用户切到目标窗口或先处理遮挡/弹窗 |
| `TARGET_LOST_AFTER_FOCUS` | 置前后控件消失 | 重新观察窗口 |
| `ALIGNMENT_MISMATCH` | 实测指针/窗口不匹配 | 讲解卡标红并停止点击；先检查遮挡/窗口移动，再决定重试或人工接管 |
| `NO_PENDING_QUESTION` | 没有待回答问题 | 无需等待；若刚已回答，`status.lastAnswer` 可查 |
| `TIMEOUT`（code，ok=true） | 等点击超时 | 弹窗已关；在聊天中直接问用户并等待输入 |
| `BRIDGE_START_FAILED` / `BRIDGE_TIMEOUT` / `BRIDGE_EXITED` | Python 桥接异常 | 检查插件 `.venv` 依赖、日志 stderr；重新启用插件 |

## 9. 验证矩阵

| 层级 | 验证 | 结果 |
|---|---|---|
| 纯状态机 | `test_qa.py`（11）：轮换问法、自定义按钮/二级文案、超时、并发、取消 | 通过 |
| 服务契约 | `test_service_contract.py`（8）：问法轮换与自定义覆盖、detail 必填、反馈拦截、READY 拦截、超时、点/窗口对齐四条件 | 通过 |
| 真机动作 | `live_windows_smoke.py`：真实置前 + UIA 控件 + 移动真实指针 + 两次实际点击 + 靶窗状态变化 + 弹窗按钮点击（含二级）+ 硬拦截 | 通过 |
| 进程生命周期 | `bridge/jiangjieshi_host.py`：ready → RPC → shutdown，exit=0，无残留悬浮窗 | 通过 |
| 视觉 | 实机截图：欢迎卡、详细讲解卡、目标框+指针光圈、课堂确认一级/二级弹窗 | 已人工检查 |
| DSH 安装与真实工具 | 待安装后执行（见后续更新） | 见最终交付说明 |

> 说明：UI/UX 自评——欢迎 → 详细讲解 → 目标高亮 → 课堂确认的层次清晰；讲解卡在 2560×1600 下可读性好，字号随文本自适应；目标标签在窄控件上可能略覆盖上方相邻按钮（如二级截图），后续可把标签优先放控件下方/外侧避让；课堂弹窗当前居中偏下，可能与目标重叠，但这是有意让学习者先回答问题、再继续操作。

## 10. 路线图

- **v0.1（当前）**：Windows Qt 悬浮讲解卡 + 详细 `detail` + 离线语音 + 真实鼠标对齐 + 一级/二级课堂确认 + 4 个 DSH 工具 + 单测/真机验收。
- **v0.2**：多步“课程脚本”文件/技能（teacher skill）与恢复现场；讲解卡多行滚动/字号主题；弹窗键盘快捷键（1–4）与“返回上一步”；目标标签智能避让；多屏不同 DPI 实测；自定义声音/语速；点击后状态截图证据回传。
- **v0.3**：在 DSH Web 内增加课堂状态面板/会话投影；教师预设（agent preset）；录屏回放/字幕导出；可选 UIA 不可达 Electron 区域的 OCR/截图坐标辅助（需人工确认）。
- **非目标**：不用假光标动画代替真实输入；不在无目标校验时盲点；不把模型置信度当操作成功证据。

## 11. 参考资料与复用说明

设计参考 GitHub 项目（未复制其代码/素材）：

- FloatLyric — 桌面悬浮歌词、跟随进度、透明穿透、拖动锁定：<https://github.com/YardonYan/FloatLyric>
- LyricSync — Electron/React 悬浮歌词组件：<https://github.com/d-alonso10/LyricSync>
- XJ-DesktopLyrics — 逐字歌词填色与局部鼠标命中：<https://github.com/Jinkra/XJ-DesktopLyrics>
- Clicky — AI 老师光标旁伴学、看屏幕并指路：<https://github.com/farzaa/clicky>
- Show Me How — 虚拟光标滑向控件、高亮并等待用户操作：<https://github.com/Critical-Reynolds/show-me-how>

DSH 插件规范来源：本机 `dsh-doc`（plugin-development / host-plugin / ui-plugin / practices / user-actions / tool-design / artwork / plugin-details / verification），运行时版本 0.3.0-rc.4。
