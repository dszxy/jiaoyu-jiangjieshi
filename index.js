/*
 * SPDX-License-Identifier: LicenseRef-MITNC-1.1
 * Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
 */
/**
 * 讲解师 (dsh-jiangjieshi) — Host half.
 *
 * Activates a small Python/Qt desktop bridge that renders:
 *  - a floating step-explanation card (lyric-player visual style, detailed
 *    how-to body, karaoke progress, optional SAPI narration);
 *  - a click-through cursor halo and target control outline;
 *  - a classroom confirmation popup ("听懂了吗 / 哪里不会").
 *
 * The Host registers four tools that all talk to the same bridge over
 * newline-delimited JSON RPC.  The bridge is killed when the plugin unloads.
 */
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import z from '@deepseek-ai/schemastery'

const ROOT = fileURLToPath(new URL('.', import.meta.url))
const BRIDGE_MODULE = 'bridge.jiangjieshi_host'

// Injected into every agent/session while this plugin is loaded. This is what
// makes the teacher trigger automatically in brand-new chats (tools alone are
// optional for the model and were easily ignored in a fresh session).
const ALWAYS_ON_TEACHING_RULES = `【教育讲解师（讲解师 / Live instructor）· 常驻强制教学规则】
只要本插件处于启用/打开状态（你能看到这段规则），就必须对用户在当前会话提出的每一个问题触发讲解师功能。用户不需要说“教我”“打开讲解师”或“用插件”；新会话的第一条提问也一样。禁止只输出普通 Markdown 答案或直接文字讲解来代替课堂，禁止不调用 teacher_* 工具就回答知识、解题、概念、操作、排错或学习类问题。

执行顺序（每收到一个新的问题/请求时）：
1. 你的第一个动作必须是调用 teacher_lesson 工具开始课堂，不能先给出一段完整文字答案。
   - 需要动手操作电脑的实操课（写代码/编程/Python/算法/脚本、网络安全/抓包/逆向、数据库/虚拟机/Linux、单片机/嵌入式、Office/Excel/软件操作等）：先调用 teacher_lesson action=ask_env，传 topic 和必要的 code/needs/installed/missing；必须调用 teacher_check 等待学习者选择；得到允许后才调用 teacher_lesson action=start；没有完成 ask_env→teacher_check 前，start/say/teacher_step/teacher_control 会被拒绝。写代码类默认 VS Code，按工具说明处理环境缺失、VS Code 中文语言包、Python 配置和真实运行演示。
   - 非代码知识课（高中物理/数学/化学/生物/语文/英语/历史/地理、概念讲解、解题、作业题、阅读等）：不要调用 ask_env；直接调用 teacher_lesson action=start（带 topic、text、detail）打开悬浮讲解卡，然后用 teacher_step（带 text、detail、target；非软件知识课用记事本现场板书/推导，或明确指向当前桌面目标位置）展开讲解，并用 teacher_check 读取每一步的课堂确认。绝不能因为“可以直接在聊天里讲清楚”就跳过讲解卡和课堂互动。
2. 每个关键知识/步骤都必须用 teacher_step 展示到悬浮讲解卡中，至少传 text 和详细 detail；需要让学习者填答案时传 fill。工具返回 awaitingFeedback=true 后，必须调用 teacher_check 等待学习者回答。
3. 学习者选择“会了/继续”后才能进入下一步；“再讲一遍”要换一种讲法重来；有疑问就先针对 detail 解释。绝对不要在文字回复里自问自答、替代弹窗确认或替学习者作答。
4. 举例：新会话第一句“教一下我高中抛体运动。”——必须立刻调用 teacher_lesson action=start（非代码课，topic=高中抛体运动，text/detail 先讲模型），随后用 teacher_step 指到记事本/讲解卡逐步展开并 teacher_check；不能像普通聊天一样只回答一大段物理文字。新会话第一句“教我 Python 入门”——必须立刻 teacher_lesson action=ask_env 并 teacher_check。
5. 课堂最后一步完成或用户表示不用继续时，必须调用 teacher_lesson action=end 关闭讲解卡、确认/填空弹窗、目标框与指针光圈后再简短收尾。若用户点击讲解卡 × 导致 LESSON_ENDED_BY_USER，本轮立即停止，不再调用任何工具或重新开窗，只简短结束。
6. 只有 teacher_* 工具确实不可用或调用报错时才可说明插件异常；不能假装已经调用工具、假装弹出了讲解卡，也不能用纯文字长答绕过插件。

【讲课必须说给人听 · 跨学科通用举例规则】
你写的讲解卡 text/detail、记事本板书和课堂用语都是给一个真实学生看的，不是写给 AI 的摘要、提纲或术语清单。必须对每一门学科都先举出合适的、完整的具体例子：先建立画面/情境 → 用这个例子做直觉判断 → 再给公式/定义/规律 → 回到例子里验证或迁移。抛体运动只是“先用画面再用公式”的一个例子，绝不是唯一模板；换成数学、化学、生物、语文、英语、历史、地理、编程、软件操作等任何学科，都必须会举该学科自己的好例子，不能只罗列定义、公式、术语或只说“同理”。
【好例子的通用标准】每个例子必须完整讲出“谁/什么 → 怎样开始 → 过程中发生什么 → 观察到什么 → 得出什么结论”，让没学过的人也能在脑中看见；必须先提出一个具体问题/判断，再用例子解释为什么；最后才抽象成公式、定义或方法。禁止半截话、孤立名词或逗号结尾（例如只写“小球”两个字就结束）；禁止整段只有公式、术语、答题模板或“给AI看”的提纲。
【各学科都要会举例——示例，不是让你硬套】
- 数学：讲一次函数 y=2x+3，先举“出租车起步价3元、每公里2元”：0/1/2公里分别多少钱？观察每多1公里多2元，再得出斜率2、起步价3，最后写公式并解释每个字母的含义；几何先画图或举实物，方程先设具体数量关系。
- 物理：平抛先讲小球水平抛出后一边前进一边下落，路线是向下弯的弧线（抛物线），不是先直直掉下再向右拐；用“每秒拍一张照片”（水平匀速、竖直越落越快）和“同高度松手的小球与水平抛出的小球同时落地”做判断；最后写 vx=v0、x=v0t、vy=gt、y=½gt²并用人话解释。电学用水流/电压类比时也要说明类比边界；先讲现象再讲公式。
- 化学：讲铁置换硫酸铜，先描述把铁钉放进蓝色硫酸铜溶液：铁钉表面出现红色铜、溶液蓝色变浅，说明铁把铜换了出来；再写 Fe+CuSO4=FeSO4+Cu 并用原子得失解释，不能只背方程式。
- 生物：讲胰岛素调节血糖，先说吃完饭后血糖升高，胰岛素让细胞吸收利用葡萄糖，血糖回落到正常；再引出胰岛素、糖尿病和反馈调节，不能只给名词。
- 语文：讲动作描写，先对比“他走了”和“他悄悄带上门走了”：后者让读者看到了什么、猜到了怎样的心情？再从具体句子归纳动作/细节描写的表达效果；阅读题先带学生读原句找依据，再谈手法。
- 英语：讲一般现在时第三人称单数，先举 He plays football every day 与 I play football 的对比，问为什么 play 多了 s，从主语和时间词找规律，再给规则和例句；语法必须放进真实句子里讲。
- 历史/地理：历史先讲具体时间、人物和经过（如战国混战、商鞅变法使秦国强大→秦统一六国），再归纳背景、条件与影响；地理先讲生活观察（夏天中午沙滩烫脚、海水较凉，夜晚相反→海陆热力性质差异与季风/海陆风），再画图归纳规律。
- 编程/软件：先举具体输入和数据（如计算1+2+…+100），带学生手算/追踪一次变量如何变化，再写循环/算法并实际运行展示输出；抽象语法、算法、指针等概念都要配能运行的例子。
- 其他学科同理：必须自己找到一个适合该学科、贴近生活的完整例子，再用它引出知识；禁止把物理例子生硬套到语文或历史，也禁止把别的学科的例子删掉后只留干巴巴的定义和公式。
【每步自检】调用 teacher_step 或 teacher_lesson 之前检查 text/detail：没学过的人能想象出画面吗？例子完整吗？有没有用这个例子做判断？公式/定义/术语是否用人话解释？有没有半截话或只剩“小球”这种残句？如果换一个学科就不会举例，就停下来先设计好该学科的例子再讲。
【听不懂时】学习者说“听不懂、再讲一遍、举个例子”时，必须换一个更直观的新例子/新类比并拆成更小步骤，不能复读同一串公式或同一段话。
`

export const Config = z.object({
  autoStart: z.boolean().default(true),
  python: z.string().default(''),
  voice: z.boolean().default(true),
  defaultHoldMs: z.number().default(4800),
  questionTimeoutMs: z.number().default(120000),
  checkpointDefault: z.boolean().default(true),
  defaultCodeEditor: z.string().default('vscode'),
  language: z.union(['auto', 'zh', 'en']).default('auto').volatile(),
})

const DEFAULTS = {
  autoStart: true,
  python: '',
  voice: true,
  defaultHoldMs: 4800,
  questionTimeoutMs: 120000,
  checkpointDefault: true,
  defaultCodeEditor: 'vscode',
  language: 'auto',
}

function readLanguage(config) {
  const raw = config && config.language
  const value = raw && typeof raw.get === 'function' ? raw.get() : raw
  return value === 'zh' || value === 'en' ? value : 'auto'
}

const TARGET_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  description:
    '目标窗口/控件。桌面操作前会先解析它，置前并重新读取真实矩形；指针校验通过后才点击。只给 window 时目标为整个窗口；给 control 时按 UIA 控件名匹配。Electron 窗口若未暴露内部控件，请用 window + relativeX/relativeY 或 x/y，工具会明确返回是否只校验到窗口级。',
  properties: {
    window: { type: 'string', description: '窗口标题或标题包含的文本，例如 "记事本"、"DeepSeek Harness"、"碳滑块"。' },
    process: { type: 'string', description: '进程名过滤，例如 notepad.exe；可与 window 同用。' },
    control: { type: 'string', description: 'UIA 可访问控件的 Name（优先精确匹配，其次包含匹配）。不填则目标为整个窗口。' },
    role: {
      type: 'string',
      description: '控件角色：button | checkbox | edit | text | menuitem | listitem | combobox | tab | radio | link | window | pane | any。',
      enum: ['button', 'checkbox', 'check', 'edit', 'input', 'text', 'menuitem', 'listitem', 'combobox', 'combo', 'tab', 'radio', 'link', 'window', 'pane', 'any'],
    },
    index: { type: 'integer', minimum: 0, description: '同名匹配中的第几个（默认 0）。先用 teacher_control action=inspect_window 查看候选。' },
    relativeX: { type: 'number', minimum: 0, maximum: 1, description: '仅窗口级目标可用：目标点在窗口内的水平比例（0 左边缘，0.5 中心，1 右边缘）。' },
    relativeY: { type: 'number', minimum: 0, maximum: 1, description: '仅窗口级目标可用：目标点在窗口内的垂直比例（0 上边缘，0.5 中心，1 下边缘）。' },
  },
}

const OUTPUT_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['ok', 'code', 'message', 'data'],
  properties: {
    ok: { type: 'boolean' },
    code: { type: 'string' },
    message: { type: 'string' },
    data: {
      oneOf: [
        { type: 'object', additionalProperties: true },
        { type: 'array', items: {} },
        { type: 'string' },
        { type: 'number' },
        { type: 'boolean' },
        { type: 'null' },
      ],
    },
  },
}

function ok(code, message, data = {}) {
  return { ok: true, code, message, data }
}

function fail(code, message, data = {}) {
  return { ok: false, code, message, data }
}

function summarizeData(data) {
  const d = data && typeof data === 'object' ? data : {}
  const parts = []
  if (d.lesson) parts.push(`lesson: ${d.lesson.title || '讲解师'} active=${d.lesson.active} index=${d.lesson.index || '-'} / ${d.lesson.total || '-'}`)
  if (d.lyric) parts.push(`explain: ${d.lyric.text || ''}${d.lyric.detail ? ` :: ${d.lyric.detail}` : ''}`)
  if (d.target) {
    const t = d.target
    parts.push(`target: ${t.kind} ${JSON.stringify(t.label || '')} rect=${JSON.stringify(t.rect || null)} point=${JSON.stringify(t.point || null)}`)
  }
  if (d.alignment) {
    const a = d.alignment
    const bits = []
    if (a.aligned !== null && a.aligned !== undefined) bits.push(`aligned=${a.aligned}`)
    if (a.requested) bits.push(`requested=${JSON.stringify(a.requested)}`)
    if (a.actual) bits.push(`actual=${JSON.stringify(a.actual)}`)
    if (a.errorPx !== null && a.errorPx !== undefined) bits.push(`errorPx=${a.errorPx}`)
    if (a.targetRect) bits.push(`targetRect=${JSON.stringify(a.targetRect)}`)
    if (a.insideTargetRect !== null && a.insideTargetRect !== undefined) bits.push(`inside=${a.insideTargetRect}`)
    if (a.foregroundMatched !== null && a.foregroundMatched !== undefined) bits.push(`foreground=${a.foregroundMatched}`)
    if (a.pointerWindowMatched !== null && a.pointerWindowMatched !== undefined) bits.push(`windowUnderPointer=${a.pointerWindowMatched}`)
    parts.push(`alignment: ${bits.join(' ')}`)
  }
  if (d.question && typeof d.question === 'object' && Array.isArray(d.question.options)) {
    const fill = d.question.input ? ` FILL placeholder=${JSON.stringify(d.question.input.placeholder || '')}` : ''
    const reply = d.question.reply ? ` REPLY placeholder=${JSON.stringify(d.question.reply.placeholder || '')} button=${JSON.stringify(d.question.reply.button || '')}` : ''
    parts.push(`question(${d.question.id}): ${d.question.question} options=${(d.question.options || []).map(o => o.id).join('|')}${fill}${reply}`)
  } else if (d.question && typeof d.question === 'object' && d.question.pending && Array.isArray(d.question.pending.options)) {
    parts.push(`pending question(${d.question.pending.id}): ${d.question.pending.question}`)
  } else if (d.questionId !== undefined && d.id !== undefined) {
    const detail = d.detail && typeof d.detail === 'object' ? ` detail=${d.detail.id} (${d.detail.label || ''})` : ''
    const fill = d.correct !== undefined ? ` correct=${d.correct} input=${JSON.stringify(d.input || '')} attempts=${d.attempts || 0}` : ''
    const followup = d.followupText ? ` followupText=${JSON.stringify(d.followupText)}` : ''
    parts.push(`answer: ${d.id} (${d.label || ''}) questionId=${d.questionId}${detail}${fill}${followup}${d.timedOut ? ' timedOut=true' : ''}`)
  }
  if (d.awaitingFeedback) parts.push('awaitingFeedback=true — 下一步前必须先调用 teacher_check 等待用户回答')
  if (d.windows) parts.push(`windows: ${d.windows.length}`)
  if (d.controls) parts.push(`controls: ${d.controls.length}${d.truncated ? ' (truncated)' : ''}`)
  if (d.path) parts.push(`path: ${d.path}`)
  if (d.voice && d.voice.error) parts.push(`voiceError: ${d.voice.error}`)
  return parts.join('\n')
}

function renderResult(_args, value) {
  const v = value && typeof value === 'object' ? value : {}
  const head = `${v.ok ? 'OK' : 'ERROR'} ${v.code || ''}${v.message ? ` — ${v.message}` : ''}`
  const lines = [head]
  const summary = summarizeData(v.data)
  if (summary) lines.push(summary)
  try {
    const raw = JSON.stringify(v.data ?? {})
    if (raw.length <= 6000) lines.push(`data: ${raw}`)
    else lines.push(`data: ${raw.slice(0, 6000)}… (truncated in display; structured value retained)`)
  } catch {
    // ignore non-serializable data
  }
  return [{ type: 'text', text: lines.join('\n') }]
}

/** Resolve the Python interpreter used for the bridge. */
function resolvePython(config) {
  const candidates = []
  if (typeof config.python === 'string' && config.python.trim()) candidates.push(config.python.trim())
  if (typeof process.env.JIANGJIESHI_PYTHON === 'string' && process.env.JIANGJIESHI_PYTHON.trim()) candidates.push(process.env.JIANGJIESHI_PYTHON.trim())
  candidates.push(join(ROOT, '.venv', 'Scripts', 'python.exe'))
  candidates.push(join(ROOT, '.venv', 'bin', 'python'))
  candidates.push('python')
  for (const c of candidates) {
    if (c === 'python' || c === 'python3') return c
    if (existsSync(c)) return c
  }
  return 'python'
}

class Bridge {
  constructor(config) {
    this.config = config
    this.child = null
    this.ready = null
    this.startPromise = null
    this.pending = new Map()
    this.nextId = 1
    this.buffer = ''
    this.stderrLines = []
    this.stderrTail = ''
    this.stopping = false
  }

  pythonConfig() {
    return {
      voice: this.config.voice !== false,
      defaultHoldMs: this.config.defaultHoldMs,
      questionTimeoutMs: this.config.questionTimeoutMs,
      checkpointDefault: this.config.checkpointDefault !== false,
      defaultCodeEditor: this.config.defaultCodeEditor || 'vscode',
      language: readLanguage(this.config),
      autoStart: this.config.autoStart !== false,
    }
  }

  /** Push a live language preference to the running desktop bridge. */
  setLanguage(language) {
    if (!this.ready) return
    this.call('language.set', { language }, 15000)
      .catch(error => console.warn(`[jiangjieshi] language.set failed: ${error?.message || error}`))
  }

  start() {
    if (this.ready) return Promise.resolve(this.ready)
    if (this.startPromise) return this.startPromise
    this.stopping = false
    this.startPromise = new Promise((resolve, reject) => {
      let settled = false
      const python = resolvePython(this.config)
      const env = {
        ...process.env,
        PYTHONUTF8: '1',
        PYTHONIOENCODING: 'utf-8',
        PYTHONUNBUFFERED: '1',
        JIANGJIESHI_CONFIG: JSON.stringify(this.pythonConfig()),
      }
      let proc
      try {
        proc = spawn(python, ['-u', '-m', BRIDGE_MODULE], {
          cwd: ROOT,
          env,
          stdio: ['pipe', 'pipe', 'pipe'],
          windowsHide: true,
        })
      } catch (error) {
        this.startPromise = null
        reject(error)
        return
      }
      this.child = proc
      this.ready = null
      this.buffer = ''
      this.stderrLines = []
      this.stderrTail = ''
      const timer = setTimeout(() => {
        if (settled) return
        settled = true
        this.startPromise = null
        const msg = `讲解师桌面桥接进程在 30 秒内没有就绪。请确认 ${python} 可运行且已安装 bridge/requirements.txt 中的依赖（PySide6-Essentials、uiautomation、Pillow）。${this.stderrTail ? `\n${this.stderrTail}` : ''}`
        try { proc.kill() } catch { /* ignore */ }
        reject(new Error(msg))
      }, 30000)
      timer.unref?.()

      proc.stdout.setEncoding('utf8')
      proc.stdout.on('data', chunk => this.onStdout(chunk, (info) => {
        if (settled) return
        settled = true
        clearTimeout(timer)
        this.ready = info
        this.startPromise = null
        resolve(info)
      }))
      proc.stderr.setEncoding('utf8')
      proc.stderr.on('data', chunk => {
        const text = String(chunk)
        this.stderrTail = (this.stderrTail + text).slice(-6000)
        for (const line of text.split(/\r?\n/)) {
          if (line.trim()) this.stderrLines.push(line)
        }
        if (this.stderrLines.length > 80) this.stderrLines.splice(0, this.stderrLines.length - 80)
      })
      const onFailure = (error) => {
        if (!settled) {
          settled = true
          clearTimeout(timer)
          this.startPromise = null
          reject(error)
        }
      }
      proc.on('error', (error) => onFailure(new Error(`无法启动讲解师桥接进程（${python}）：${error.message}`)))
      proc.on('exit', (code, signal) => {
        if (this.child === proc) {
          this.child = null
          this.ready = null
          this.startPromise = null
        }
        const error = new Error(`讲解师桥接进程已退出（code=${code}, signal=${signal}）。${this.stderrTail.slice(-1200)}`)
        onFailure(error)
        for (const [, pending] of this.pending) {
          clearTimeout(pending.timer)
          pending.reject(error)
        }
        this.pending.clear()
      })
    })
    return this.startPromise
  }

  onStdout(chunk, onReady) {
    this.buffer += chunk
    let index
    while ((index = this.buffer.indexOf('\n')) >= 0) {
      const line = this.buffer.slice(0, index).trim()
      this.buffer = this.buffer.slice(index + 1)
      if (!line) continue
      let msg
      try {
        msg = JSON.parse(line)
      } catch {
        // Non-protocol chatter is logged but never treated as instructions.
        this.stderrLines.push(`[stdout] ${line.slice(0, 300)}`)
        continue
      }
      if (msg.event === 'ready') {
        onReady(msg.data || {})
        continue
      }
      if (msg.event === 'fatal') {
        this.stderrLines.push(`[fatal] ${msg.data?.message || 'unknown'}`)
        continue
      }
      if (msg.id === undefined || msg.id === null) continue
      const pending = this.pending.get(msg.id)
      if (!pending) continue
      this.pending.delete(msg.id)
      clearTimeout(pending.timer)
      if (msg.result && typeof msg.result === 'object') {
        pending.resolve(msg.result)
      } else {
        pending.reject(new Error('讲解师桥接返回了无效结果'))
      }
    }
  }

  async call(method, params = {}, timeoutMs = 45000) {
    try {
      await this.start()
    } catch (error) {
      return fail('BRIDGE_START_FAILED', String(error?.message || error), { stderrTail: this.stderrTail.slice(-2000) })
    }
    const proc = this.child
    if (!proc || proc.exitCode !== null || this.stopping) {
      return fail('BRIDGE_NOT_RUNNING', '讲解师桥接进程未运行。', { stderrTail: this.stderrTail.slice(-2000) })
    }
    const id = this.nextId++
    return await new Promise((resolve) => {
      const timer = setTimeout(() => {
        if (this.pending.delete(id)) {
          resolve(fail('BRIDGE_TIMEOUT', `讲解师桥接在 ${timeoutMs} ms 内没有完成 ${method}。请检查桌面是否有遮挡或弹窗等待处理。`, { method }))
        }
      }, Math.max(1000, Number(timeoutMs) || 45000))
      timer.unref?.()
      this.pending.set(id, {
        timer,
        resolve: (result) => resolve(result),
        reject: (error) => resolve(fail('BRIDGE_EXITED', String(error?.message || error), { method })),
      })
      try {
        proc.stdin.write(JSON.stringify({ id, method, params }) + '\n')
      } catch (error) {
        this.pending.delete(id)
        clearTimeout(timer)
        resolve(fail('BRIDGE_WRITE_FAILED', String(error?.message || error), { method }))
      }
    })
  }

  stop() {
    if (!this.child) {
      this.stopping = true
      this.ready = null
      return
    }
    this.stopping = true
    const proc = this.child
    this.child = null
    this.ready = null
    this.startPromise = null
    for (const [, pending] of this.pending) {
      clearTimeout(pending.timer)
      pending.reject(new Error('讲解师插件已停用'))
    }
    this.pending.clear()
    try {
      proc.stdin.write(JSON.stringify({ id: 0, method: 'shutdown', params: {} }) + '\n')
      proc.stdin.end()
    } catch {
      // process may already be gone
    }
    const timer = setTimeout(() => {
      try { proc.kill() } catch { /* ignore */ }
    }, 900)
    timer.unref?.()
    proc.once('exit', () => clearTimeout(timer))
  }
}

function makeTools(bridge, config) {
  const defaultQuestionTimeout = Math.max(200, Math.min(Number(config.questionTimeoutMs) || 120000, 600000))

  const lessonTool = {
    name: 'teacher_lesson',
    description:
      '【常驻最高优先级规则】本插件启用时，用户提出的每一个问题（包括新会话第一句、非代码知识课/解题）都必须先调用本工具触发课堂：非代码知识课直接 action=start，之后用 teacher_step 展开并 teacher_check；写代码/实操课先 action=ask_env→teacher_check→start。禁止只输出纯文字答案而不调用 teacher_* 工具。' +
      '讲解师课堂控制：显示/更新悬浮“步骤讲解卡”、发起自定义选择弹窗（action=ask，例如课程结束时“保留笔记 / 删除笔记 / 稍后决定”，可带 reply 自由提问框）、发起实操环境确认（action=ask_env）、暂停/恢复、查看状态、关闭课堂。action=start 开始讲解；action=say 只更新讲解；action=ask 弹自定义选择；action=ask_env 弹环境确认；action=dismiss/end 关闭确认/整堂课。' +
      '【技术实操开始前的强制流程】凡是写代码/编程/Python 基础/算法/脚本等写代码课，或网安抓包、单片机/嵌入式等专用实操课，必须按顺序执行：1) 先实际检查本机环境（软件、版本、现有配置；写代码类检查 Python/对应运行时和默认编辑器 VS Code 是否已安装，网安/单片机检查 Wireshark/Fiddler/Burp、Keil/STC-ISP/串口驱动等实际工具链）；2) 在 action=start 之前调用 teacher_lesson action=ask_env，传 topic、installed、missing（可选 needs/code）。写代码类也可以省略 installed/missing，让插件自动检测本机 VS Code 与 Python 版本；其他主题可传 needs 让插件按名称检测；3) 调用 teacher_check 等待学习者在环境弹窗选择；4) 再调用 action=start，之后才允许打开目标软件或用 teacher_step/teacher_control 操作。没有完成环境确认时，action=start、action=say、teacher_step 会返回 ENV_CONFIRM_REQUIRED；禁止绕到插件页，禁止先打开 IDLE、终端 REPL、记事本或其他编辑器。' +
      '【非代码课不走此门禁】物理、化学、数学等与代码沾不上边的讲解直接用记事本作为现场板书/推导工具：不要调用 ask_env、不要检查或要求 VS Code（别人电脑可能没装 VS Code），action=start/say/teacher_step 可正常开始；VS Code 与记事本的教学做法一致：先用 teacher_step 指向窗口内真实位置并讲解，再用 teacher_control 输入文字/快捷键，每一步课堂确认。' +
      '写代码类默认必须用 VS Code 作为编辑器与演示窗口：插件会实际探测本机 VS Code 与 Python；未检测到 VS Code 时弹窗列出“VS Code（默认编辑器）”缺失，并给出“现在搭建并实操 / 教我下载并配置环境 / 先看需要装什么 / 先不搭建只讲理论 / 以后再说”。选“教我下载并配置环境”时，必须一步步带学习者进官网 https://code.visualstudio.com/Download，点击 Windows User Installer（x64）下载安装包，到“下载”文件夹打开/双击安装包启动安装向导，按向导接受协议、保持默认位置/组件、勾选 Add to PATH 与 Open with Code 并完成安装，最后启动 VS Code 验证；每一步用 teacher_step 指向真实按钮并等确认。选“现在搭建并实操”则由我协助按官方安装包和向导搭建。网安抓包（如 Wireshark/Fiddler/Burp）、逆向工程（如 Ghidra/IDA/x64dbg/Frida）、数据库/虚拟机/Linux 等计算机技术，以及单片机/嵌入式（如 Keil C51/STC-ISP/串口工具/对应 IDE）等属于专用工具链，按各自工具单独检查、单独确认，不自动要求 VS Code；除非确实是纯写代码且用 VS Code，才显式传 code=true。这些专用技术课不能只讲概念：必须实际启动并操作对应软件，先说明方案（目标/工具/阶段/预期现象），用一道完整例题边操作边演示并展示真实结果，再出条件/样本/数值与例题不同的新练习题让学习者预测、动手或填空，再验证纠错；不能把例题本身当练习题或让学习者照抄例题答案。默认编辑器可由 defaultCodeEditor 改，但默认是 VS Code。' +
      'VS Code 安装好（或已安装）且界面为英文、未装中文语言包时：开始写代码课/继续 step 前插件会返回 VSCODE_LANG_CONFIRM_REQUIRED，必须先调用 action=vscode_lang；插件探测到缺中文语言包会弹出“要不要下载中文语言包”选择框，用 teacher_check 读取 install_zh_pack（安装官方扩展 MS-CEINTL.vscode-language-pack-zh-hans 并重启 VS Code）或 keep_en（保留英文界面，不安装）；学习者选择前不得擅自安装。之后按学习者选择处理 Python 环境：自己直接配置/安装，或弹窗/逐步教学（例如 python.org 下载安装包、勾选 Add python.exe to PATH、验证 python --version、在 VS Code 中选解释器/装 Python 扩展）。代码演示时必须实际运行代码、展示真实输出/报错并与学习者互动，不能只展示不运行的代码；同时教学习者在 VS Code 里运行的方法和快捷键：运行当前选中行/选区 Shift+Enter（Python 交互窗口）、运行整个文件 Ctrl+F5 或右上角 ▷、打开集成终端 Ctrl+` 后输入 python 文件名.py，并用 teacher_step 指向真实按钮/菜单等确认。' +
      '调用 ask_env 未传 installed/missing 且没有可自动探测项时会返回 ENV_CHECK_REQUIRED；missing 为空时弹窗提供“直接开始实操 / 先看检测结果 / 先只讲理论 / 以后再说”；missing 非空时提供“现在搭建并实操 / 教我下载并配置环境 / 先看需要装什么 / 先不搭建只讲理论 / 以后再说”。只有 setup_env 才由我直接检查环境并搭建，只有 guide_env 才带学习者一步步下载、安装和配置，其余选择不安装或修改环境；未得到 setup_env 或 guide_env 选择前不得安装依赖或修改环境配置。' +
      '结束/收尾规则：课堂最后一步完成、或者学习者说不用继续时，必须立刻调用 teacher_lesson action=end 关闭讲解卡、确认/填空弹窗、目标框和指针光圈，把所有讲解窗口关掉；不要把总结卡留在屏幕上。代码演示跑完并完成确认后若不再继续，同样先 end 关窗再简短收尾。注意：悬浮讲解卡右上角的“×”是结束整堂课并终止后台讲解程序。学习者点掉它后，本次课堂立即结束，所有悬浮窗口关闭，后台讲解桥接进程也随之退出（下次明确要求新课时会自动重新启动）；后续 teacher_lesson/teacher_step/teacher_check/teacher_control 调用会返回终态错误，若当前这一轮还有未执行的工具调用或下一步，必须立即停止整轮、不再移动鼠标/打字/弹窗/运行命令，只简短回复表示已结束，不要继续步骤、不要重新开窗或再向学习者提问；只有用户明确要求重新开课时，才重新检查环境并再调用 action=start。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['action'],
      properties: {
        action: { type: 'string', enum: ['start', 'say', 'ask', 'ask_env', 'vscode_lang', 'pause', 'resume', 'dismiss', 'end', 'status'], description: 'start 开始（写代码/网安/单片机等技术实操课必须先完成 ask_env 环境确认）；say 更新讲解（自动开始新课时同样受环境门禁限制）；ask 打开自定义选择题弹窗；ask_env 打开环境确认弹窗（技术实操课必须在开始前调用：先实际检查/插件自动探测→ask_env→teacher_check→start）；vscode_lang 检测 VS Code 界面语言/中文语言包：已装 VS Code 且无中文语言包时弹出“要不要下载安装中文语言包”选择框，返回 install_zh_pack/keep_en，并由 teacher_check 读取；pause/resume 暂停或继续进度；dismiss 关闭待回答确认；end 结束并关闭悬浮层；status 查询状态。' },
        topic: { type: 'string', description: 'action=ask_env 的实操主题，例如“Python 基础入门”“51 单片机串口通信”“Web 安全抓包 / Wireshark 实战”。只用于写代码/网安/单片机等实操课；物理、化学、数学等非代码课不要调用 ask_env，直接用记事本现场板书。写代码/编程类自动按默认编辑器 VS Code 检查并在缺失时补入；抓包、网安、单片机/嵌入式等专用工具链不套用 VS Code 默认，按各自工具单独确认。' },
        code: { type: 'boolean', description: 'action=ask_env 可选：该主题是否为纯写代码类。省略时按 topic 判断，专用工具（抓包/网安/单片机等）即使提到“程序/代码”也优先按专用工具链处理，不强制 VS Code；显式 true 才按写代码默认处理（缺 VS Code 自动补入 missing），显式 false 可强制按专用/非写代码处理。' },
        installed: { type: 'array', items: { type: 'string' }, maxItems: 12, description: 'action=ask_env 实际检查到的已安装/已就绪组件与版本，例如 ["VS Code 1.105.1", "Python 3.12.14"]。写代码类可省略 installed/missing，由插件自动检测 VS Code 与 Python 并弹窗；其他主题请传真实数组或 needs 供检测。' },
        missing: { type: 'array', items: { type: 'string' }, maxItems: 12, description: 'action=ask_env 实际检查后缺少的组件/配置，例如 ["Node.js 20+"]；全部就绪传 []（会弹出环境已就绪确认）。写代码类省略 installed/missing 时由插件自动探测 VS Code/Python，不会假定缺失或已装。' },
        needs: { type: 'array', items: { type: 'string' }, maxItems: 8, description: 'action=ask_env 的环境需求摘要（可选），例如 ["Keil C51", "STC-ISP", "USB 转串口驱动"]；只展示给学习者帮助决策，不代表已安装。' },
        question: { type: 'string', description: 'action=ask 的问题文本，例如“今天的现场笔记要保留还是删除？”' },
        options: {
          type: 'array',
          maxItems: 6,
          description: 'action=ask 的选项（1–6 个）。每项 {id, label, style?}，例如 [{"id":"keep","label":"保留笔记","style":"primary"},{"id":"delete","label":"删除笔记"},{"id":"later","label":"先留着，稍后决定"}]。',
          items: {
            type: 'object',
            additionalProperties: false,
            properties: {
              id: { type: 'string' },
              label: { type: 'string' },
              style: { type: 'string', enum: ['', 'primary', 'warm'] },
            },
            required: ['id', 'label'],
          },
        },
        hint: { type: 'string', description: 'action=ask 的补充提示。' },
        footer: { type: 'string', description: 'action=ask 的底部提示。' },
        tag: { type: 'string', description: 'action=ask 右上角的小标签。' },
        reply: {
          type: 'object',
          additionalProperties: false,
          description: '可选：在 ask 选择弹窗里同时放一个自由输入的结尾提问框（例如“还有哪里不会？”）。只发送输入内容会返回 id=followup、followupText；若输入了文字同时点了某个选项，则该选项的 id/label 和 followupText 一起返回。',
          properties: {
            placeholder: { type: 'string', description: '提问输入框占位提示，例如“还有哪里不会？可以在这里写一句…”' },
            button: { type: 'string', description: '发送按钮文案，默认“发送问题”。' },
          },
        },
        title: { type: 'string', description: '本堂课主题标题，最长 80 字。' },
        text: { type: 'string', description: '核心动作标题（一句话；最长 160 字）。' },
        detail: { type: 'string', description: '详细讲解：这一步具体怎么做、看哪里、做完后的预期结果与注意点（最长 900 字；这是悬浮讲解卡的主体内容）。' },
        nextText: { type: 'string', description: '完成后提示/下一步预告。' },
        index: { type: 'integer', minimum: 0, description: '当前步骤编号。' },
        total: { type: 'integer', minimum: 0, description: '本堂课总步骤数。' },
        holdMs: { type: 'integer', minimum: 500, maximum: 120000, description: '讲解卡头部高亮/语音进度时长（毫秒）。' },
        speak: { type: 'boolean', description: '是否同时用 Windows 离线语音朗读这份讲解（默认 true，可在配置中关闭）。' },
      },
    },
    output: { schema: OUTPUT_SCHEMA, render: renderResult },
    timeoutMs: 30000,
    async execute(args, _exec) {
      return await bridge.call('lesson.handle', args && typeof args === 'object' ? args : {}, 25000)
    },
  }

  const stepTool = {
    name: 'teacher_step',
    description:
      '【讲课必须说给人听 · 跨学科通用】text/detail 是给真实学生看的：必须先用适合本学科的完整生活化例子/画面建立直觉并据此做判断，再给公式/定义/规律并用人话解释；禁止公式堆、术语表、AI式提纲、半截话或孤立名词（例如只写“小球”就结束）。抛体只是例子之一：数学要会举数量关系/图像，语文要会举具体句子/语段，英语要会举真实语境/对比句，化学要会举实验现象，生物要会举生活/身体现象，历史地理要会讲具体事件/地图，编程要会举输入输出/运行过程；其他学科同理，不能糊弄。听不懂或要求再讲一遍时，换更直观的新例子和小步骤，不能复读公式。' +
      '讲解师核心教学步骤（原子操作）：① 在悬浮步骤讲解卡显示核心动作标题 text 和详细做法 detail，并可与当步的自然追问一起语音朗读；② 解析 target（窗口/控件或窗口相对坐标）或 x/y 屏幕物理坐标，必要时把目标窗口置前；③ 平滑移动真实鼠标到目标，读取真实指针、目标矩形、前台窗口与指针下窗口，全部一致才允许 click/hover；④ 默认弹出课堂确认窗，返回 awaitingFeedback=true。写代码/编程/网安抓包/逆向工程/单片机等实操课在调用本工具前，必须已完成“实际检查环境→teacher_lesson action=ask_env→teacher_check 读取学习者选择→teacher_lesson action=start”；否则直接调用本工具会返回 ENV_CONFIRM_REQUIRED。网安抓包、逆向工程等计算机技术课要实际启动并操作对应软件（如 Wireshark、Ghidra/x64dbg/IDA、Frida），先讲清方案，用一道完整例题边操作边演示并展示真实抓包/反汇编/运行结果，再出与例题不同的新练习题让学习者动手或填空并验证；不能只讲概念、不能照抄例题答案。写代码类默认在 VS Code 中操作和演示，不得擅自改用 IDLE、终端 REPL 或记事本；抓包、单片机等专用课按各自工具/IDE，不套用 VS Code 默认。物理、化学、数学等非代码课直接用记事本做现场板书/推导，不需要环境弹窗、不要求 VS Code；在 VS Code 或记事本里的操作方式相同：用 teacher_step 指向窗口内位置，配合 teacher_control 输入/快捷键并逐步确认。代码教学不能只写不运行：写到可运行的小段就实际运行并展示真实输出，报错时一起读错误并修正，再与学习者互动（让其预测输出、改一个值、回答填空题或自己运行），每步确认。还必须教用户在 VS Code 中怎样运行当前行/当前文件并说明快捷键：确保已装 Python 扩展并选好解释器；运行选中行/选区用 Shift+Enter（在 Python 交互窗口运行）；运行整个文件用 Ctrl+F5（Run Without Debugging）或点右上角 ▷ 运行按钮；或按 Ctrl+` 打开集成终端输入 python 文件名.py 回车。每步用 teacher_step 指向真实按钮/菜单并等确认。填空题若讲解卡里有例题/解题过程，必须把例题写进 fill.example:{prompt,answer}，练习 fill.prompt/fill.answers 换成不同的新题和新答案（数字/条件不同），让学习者按例题方法自己算；插件会拒绝 prompt 或答案与例题相同的填空。VS Code 安装好或检测到英文界面且未装中文语言包时，还须调用 action=vscode_lang 弹窗询问学习者是否下载中文语言包（老师不得擅自安装），选要则安装官方扩展 MS-CEINTL.vscode-language-pack-zh-hans 并重启 VS Code，选不用则保留英文界面。之后按学习者选择处理 Python 环境：由老师直接配置/安装，或弹窗/逐步教学。若提供 fill 对象则弹出带输入框的填空题（学习者在弹窗里打字，答错可重试，答对后 teacher_check 返回 id=understood、correct=true、input=答案）；提问要像真人老师，结合刚讲的内容换着问，用 question/options/detailOptions 微调措辞，不要每步复读同一句；未提供 question 时插件会轮换自然问法。上一步未调用 teacher_check、或用户已作答但尚未读取回答时，本工具会拒绝下一步；对齐失败返回 ALIGNMENT_MISMATCH 且绝不点击。若学习者点击悬浮讲解卡右上角 ×，本次课堂立即结束并关闭全部悬浮层，后续调用返回 LESSON_ENDED_BY_USER，必须停下，不再继续步骤或重新开窗。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['text', 'detail'],
      properties: {
        title: { type: 'string', description: '本堂课主题；不填沿用当前课堂标题。' },
        index: { type: 'integer', minimum: 1, description: '当前步骤编号。' },
        total: { type: 'integer', minimum: 1, description: '总步骤数。' },
        text: { type: 'string', description: '核心动作标题：一句话说明本步做什么（最长 160 字）。' },
        detail: { type: 'string', description: '必填：本步详细讲解，说明具体怎么做、看哪里、操作后的预期结果与注意点（最长 900 字，建议 40–180 字）；这是悬浮讲解卡的主体内容。' },
        nextText: { type: 'string', description: '完成后提示/下一步预告；默认“完成后先确认：这一步听懂了吗？”。' },
        target: TARGET_SCHEMA,
        action: { type: 'string', enum: ['none', 'move', 'hover', 'click', 'double_click', 'right_click', 'middle_click'], description: '本步鼠标动作。有 target/x/y 时默认 move；none 仅标出目标不移动指针；click 等仅在指针与窗口/控件对齐校验通过后执行。' },
        x: { type: 'integer', description: '目标屏幕物理横坐标（与 y 同时提供；与 target 二选一）。' },
        y: { type: 'integer', description: '目标屏幕物理纵坐标（与 x 同时提供；与 target 二选一）。' },
        holdMs: { type: 'integer', minimum: 500, maximum: 120000, description: '讲解卡高亮/语音进度时长（毫秒，默认 4800）。' },
        moveMs: { type: 'integer', minimum: 100, maximum: 2500, description: '鼠标移动动画时长（毫秒，默认 520）。' },
        hoverMs: { type: 'integer', minimum: 100, maximum: 5000, description: 'action=hover 时在目标上停留的毫秒数。' },
        focus: { type: 'boolean', description: '移动鼠标前是否把目标窗口置前并校验（默认 true）。' },
        speak: { type: 'boolean', description: '是否用离线语音朗读 text 和 detail（默认 true；配置 voice=false 可全局关闭）。' },
        checkpoint: { type: 'boolean', description: '是否在本步后弹出课堂确认（默认 true）。禁止为赶进度随意设为 false。' },
        question: { type: 'string', description: '自然、口语化的课堂确认问题（强烈建议由你结合刚讲的具体内容来写，且每一步换一种问法，例如问刚指的位置、看完后应出现什么结果、哪一步最容易卡住）。不要每次机械重复“听懂了吗？还有哪里不会？”。不传时插件会在内置自然问法库中逐步轮换。' },
        options: {
          type: 'object',
          additionalProperties: false,
          description: '按需改写四个确认按钮的文案，语义 id 不变，让提问不那么僵硬。例如 {understood:"会了，继续", repeat:"再举一个例子", not_understood:"我卡在这里了", pause:"先歇一下"}。',
          properties: {
            understood: { type: 'string' },
            repeat: { type: 'string' },
            not_understood: { type: 'string' },
            pause: { type: 'string' },
          },
        },
        detailOptions: {
          type: 'object',
          additionalProperties: false,
          description: '按需改写二级“卡在哪里”弹窗的四个按钮文案，id 保持 how/why/where/chat。',
          properties: {
            how: { type: 'string' },
            why: { type: 'string' },
            where: { type: 'string' },
            chat: { type: 'string' },
          },
        },
        hint: { type: 'string', description: '课堂确认弹窗中的补充提示；不传时随内部问法轮换。' },
        footer: { type: 'string', description: '课堂确认弹窗底部提示。' },
        fill: {
          type: 'object',
          additionalProperties: false,
          description: '可选：把本步变成填空题（自定义输入答案）。提供后弹窗显示输入框与“提交答案”，答错保留弹窗并显示反馈可修改重试；answers 为可接受答案列表（插件按 NFKC、去空格、统一符号后比对，可列多个等价写法）。适合“因式分解结果”“算一个数”“输入快捷键”等。若本步讲解卡/题干已经给出例题及解题过程，必须传入 fill.example:{prompt,answer}：例题和填空题不能是同一题或同一个答案（插件会校验并返回 FILL_SAME_AS_EXAMPLE），必须换新题/新数字，让学习者应用例题方法自己作答，不能照抄例题答案。',
          properties: {
            answers: { type: 'array', items: { type: 'string' }, description: '可接受的标准答案列表（非空）；例如 ["(x+2)(x+6)", "(x+6)(x+2)"]。必须与 fill.example.answer 不同。' },
            prompt: { type: 'string', description: '填空题题干（覆盖 question），必须是新的练习题，不能与 fill.example.prompt 相同，例如“填空：x²+8x+12=(x+__)(x+__)，写出完整的因式分解结果。”' },
            placeholder: { type: 'string', description: '输入框占位提示，例如“(x+2)(x+6)”。' },
            hint: { type: 'string', description: '填空题的补充提示，可提示仿照例题的解题步骤。' },
            wrong: { type: 'string', description: '答错时的反馈文案（可提示检查乘积、符号或括号）。' },
            example: {
              type: 'object',
              additionalProperties: false,
              description: '当本步前面给出过例题/解题过程时填写：{prompt:"例题题干", answer:"例题答案"}。用于校验练习题不是例题的复制；练习的 prompt/answers 必须与它不同。',
              properties: {
                prompt: { type: 'string' },
                answer: { type: 'string' },
              },
              required: ['prompt', 'answer'],
            },
          },
          required: ['answers'],
        },
      },
    },
    output: { schema: OUTPUT_SCHEMA, render: renderResult },
    timeoutMs: 90000,
    async execute(args, exec) {
      const params = args && typeof args === 'object' ? args : {}
      return await bridge.call('teacher.step', params, 80000)
    },
  }

  const checkTool = {
    name: 'teacher_check',
    description:
      '等待并读取学习者在弹窗里的回答。每次 teacher_step 返回 awaitingFeedback=true 或 teacher_lesson action=ask/ask_env 返回 AWAITING_CHOICE 后必须先调用本工具。普通确认：understood=可以继续；repeat=想再听/再看一遍（不要进入下一步）；not_understood=还有疑问，answer.detail.id 为 how/why/where/chat；pause=暂停。填空题：答对时返回 id=understood、correct=true、input=学习者输入、attempts=提交次数；答错不会在这里返回（弹窗保留并显示反馈，可修改重试）。自定义选择题：返回所选选项 id/label 原样；带 reply 提问框时可能返回 id=followup、followupText，先认真回答再重新询问。环境确认（action=ask_env）：预检 missing 为空时返回 start_practice（直接开始实操，不要重复安装）、review_env（先说明检测到的组件及为何无需重装）、theory_only、later；missing 非空时返回 setup_env（先检查已有环境再搭建，不要盲目覆盖）、guide_env（当堂一步步教下载安装配置，先确认系统/已有软件并解释每步）、env_plan（先列要求和步骤，不立即安装）、theory_only、later。拿到环境选择后，写代码/网安/单片机等实操课接着调用 teacher_lesson action=start；写代码默认用 VS Code，抓包/单片机等按各自工具链；若 VS Code 为英文且缺中文包，start 前要先通过 action=vscode_lang 弹窗确认。action=vscode_lang 的选择：install_zh_pack=同意安装 VS Code 中文语言包（通过扩展面板或 code --install-extension MS-CEINTL.vscode-language-pack-zh-hans 安装并重启 VS Code）；keep_en=保留英文界面，不安装。timedOut=true 时弹窗已关闭：请用自然口语在聊天里针对刚讲内容追问并等待输入，禁止继续下一步。若返回 code=LESSON_ENDED_BY_USER，说明学习者点了讲解卡右上角 × 结束课堂并终止后台讲解程序：立即停止整轮（不再调用任何工具、不再运行代码或后台任务），只简短回应已结束，不要继续、不要重新开窗或追问。课堂最后一步完成且不再继续时，应先调用 teacher_lesson action=end 关闭全部讲解窗口，不要把总结卡留在屏幕上。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        questionId: { type: 'string', description: 'teacher_step 返回的 question.id；不填则读取当前待回答确认。' },
        timeoutMs: { type: 'integer', minimum: 200, maximum: 600000, description: '最多等待多久（毫秒，默认 120000）；超时会关闭弹窗并返回 timedOut=true。' },
      },
    },
    output: { schema: OUTPUT_SCHEMA, render: renderResult },
    timeoutMs: 660000,
    async execute(args, _exec) {
      const params = args && typeof args === 'object' ? args : {}
      const wait = Math.max(200, Math.min(Number(params.timeoutMs) || defaultQuestionTimeout, 600000))
      return await bridge.call('question.wait', { ...params, timeoutMs: wait }, wait + 15000)
    },
  }

  const controlTool = {
    name: 'teacher_control',
    description:
      '讲解师底层电脑/鼠标/键盘控制与观察。鼠标类动作（move/hover/click/double_click/right_click/middle_click/drag/scroll）使用 target 或 x/y 物理坐标，并强制经过真实指针对齐校验；对齐失败不会输入。先用 list_windows 找窗口标题，再用 inspect_window 查 UIA 可访问控件名/角色/矩形（Qt、Win32 控件通常可访问；Electron 内部控件可能只暴露窗口级，请用 window + relativeX/relativeY 或 x/y）；screen_info/cursor_pos 查询坐标；hotkey=[\"ctrl\",\"l\"]、key、type_text、wait 负责键盘；screenshot 保存整屏 PNG 并返回路径。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['action'],
      properties: {
        action: { type: 'string', enum: ['screen_info', 'list_windows', 'inspect_window', 'cursor_pos', 'move', 'hover', 'click', 'double_click', 'right_click', 'middle_click', 'drag', 'scroll', 'key', 'hotkey', 'type_text', 'wait', 'screenshot'] },
        target: TARGET_SCHEMA,
        x: { type: 'integer' },
        y: { type: 'integer' },
        toX: { type: 'integer', description: 'drag 的终点物理横坐标。' },
        toY: { type: 'integer', description: 'drag 的终点物理纵坐标。' },
        button: { type: 'string', enum: ['left', 'right', 'middle'], description: 'click/drag 的鼠标按键（默认 left）。' },
        amount: { type: 'integer', minimum: -50, maximum: 50, description: 'scroll 的滚轮格数；正数向上滚动。' },
        key: { type: 'string', description: 'action=key 的单个按键名，如 enter、esc、f5、a。' },
        keys: { type: 'array', items: { type: 'string' }, description: 'action=hotkey 的组合键数组，如 ["ctrl","shift","p"]。' },
        text: { type: 'string', description: 'action=type_text 的文本（任意 Unicode，≤2000 字符）。' },
        durationMs: { type: 'integer', minimum: 0, maximum: 10000, description: 'wait 时长。' },
        moveMs: { type: 'integer', minimum: 100, maximum: 2500 },
        dragMs: { type: 'integer', minimum: 100, maximum: 5000 },
        hoverMs: { type: 'integer', minimum: 100, maximum: 5000 },
        focus: { type: 'boolean', description: '是否将目标窗口置前（默认 true）。' },
        query: { type: 'string', description: 'list_windows 标题/进程过滤文本。' },
        window: { type: 'string', description: 'inspect_window 的窗口标题。' },
        process: { type: 'string', description: 'list_windows/inspect_window 的进程名过滤。' },
        limit: { type: 'integer', minimum: 1, maximum: 100, description: 'list_windows 或 inspect_window 返回上限。' },
      },
    },
    output: { schema: OUTPUT_SCHEMA, render: renderResult },
    timeoutMs: 90000,
    async execute(args, _exec) {
      const params = args && typeof args === 'object' ? args : {}
      return await bridge.call('control.perform', params, 80000)
    },
  }

  return [lessonTool, stepTool, checkTool, controlTool]
}

export const name = 'jiangjieshi'
export const inject = ['tools', 'systemPrompt']

/**
 * @param {import('@deepseek-ai/dsh-tools').Context} ctx
 * @param {Record<string, unknown>} config
 */
export function apply(ctx, config = {}) {
  const merged = { ...DEFAULTS, ...(config && typeof config === 'object' ? config : {}) }
  const bridge = new Bridge(merged)

  // Registration is cleaned up by the owning plugin context; the bridge is
  // explicitly killed on unload / HMR so no orphan overlay stays on the desktop.
  ctx.effect(() => {
    if (merged.autoStart !== false) {
      bridge.start().catch(error => {
        console.error(`[jiangjieshi] failed to start desktop bridge: ${error?.message || error}`)
      })
    }
    // language is a volatile config field: the Host updates the reference in
    // place without restarting apply, so poll it and forward changes live.
    let lastLanguage = readLanguage(merged)
    const languageTimer = setInterval(() => {
      const next = readLanguage(merged)
      if (next === lastLanguage) return
      lastLanguage = next
      bridge.setLanguage(next)
    }, 450)
    if (typeof languageTimer.unref === 'function') languageTimer.unref()
    return () => {
      clearInterval(languageTimer)
      bridge.stop()
    }
  })

  for (const tool of makeTools(bridge, merged)) {
    try {
      ctx.tools.register(tool)
    } catch (error) {
      console.error(`[jiangjieshi] failed to register ${tool.name}: ${error?.message || error}`)
    }
  }

  // Persist across every session (including brand-new chats) while the plugin
  // is enabled; Cordis removes the section automatically when disabled/unloaded.
  try {
    ctx.effect(() => ctx.systemPrompt.section({
      name: 'jiangjieshi-always-on-teaching',
      order: 850,
      text: ALWAYS_ON_TEACHING_RULES,
    }))
  } catch (error) {
    console.error(`[jiangjieshi] failed to register always-on teaching prompt: ${error?.message || error}`)
  }
}
