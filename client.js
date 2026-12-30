/*
 * SPDX-License-Identifier: LicenseRef-MITNC-1.1
 * Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
 */
/* Client half: single-language language selector shown on the 讲解师 bundle page in DSH Plugins. */
window.__ModuleLoader__.load({
  id: 'dsh-jiangjieshi',
  factory(require) {
    const React = require('react')
    const h = React.createElement
    const NS = 'jiangjieshi'

    const COPY = {
      zh: {
        title: '插件语言',
        summary: '界面语言',
        auto: '自动（跟随系统）',
        zh: '简体中文',
        en: 'English',
        description: '选择讲解师悬浮卡、弹窗和默认提示使用的语言。',
        autoNote: '自动模式跟随系统语言；切换后立即生效并保存到插件配置。',
        loading: '正在读取设置…',
        unavailable: '当前无法读取配置',
        readOnly: '当前配置只读',
        saved: '已保存',
        failed: '保存失败',
        aria: '插件语言',
      },
      en: {
        title: 'Plugin language',
        summary: 'Language',
        auto: 'Auto (follow system)',
        zh: 'Simplified Chinese',
        en: 'English',
        description: 'Choose the language used by the instructor card, popups and built-in prompts.',
        autoNote: 'Auto follows the system language; changes apply immediately and are saved in plugin config.',
        loading: 'Loading settings…',
        unavailable: 'Configuration is unavailable',
        readOnly: 'Configuration is read-only',
        saved: 'Saved',
        failed: 'Save failed',
        aria: 'Plugin language',
      },
    }

    function makeLanguageSettings(form) {
      return function JiangjieshiLanguageSettings(props) {
        const [snapshot, setSnapshot] = React.useState(() => form.getSnapshot())
        const [saving, setSaving] = React.useState(false)
        const [notice, setNotice] = React.useState('') // 'saved' | 'failed' | '' (translated at render time)
        React.useEffect(() => {
          const update = () => setSnapshot(form.getSnapshot())
          const unsubscribe = form.subscribe(update)
          update()
          return typeof unsubscribe === 'function' ? unsubscribe : undefined
        }, [])

        const value = snapshot.value && typeof snapshot.value === 'object' ? snapshot.value.language : undefined
        const current = value === 'zh' || value === 'en' ? value : 'auto'
        const systemIsZh = String((typeof navigator !== 'undefined' && (navigator.language || (navigator.languages && navigator.languages[0]))) || 'zh').toLowerCase().startsWith('zh')
        const useEnglish = current === 'en' || (current === 'auto' && !systemIsZh)
        const c = useEnglish ? COPY.en : COPY.zh
        if (props.view === 'summary') return c.summary

        const unavailable = snapshot.status !== 'ready' || snapshot.writable === false
        const onChange = async (event) => {
          const next = event.target.value
          setSaving(true)
          setNotice('')
          try {
            const ok = typeof form.set === 'function'
              ? await form.set('language', next)
              : await form.mutate([{ op: 'set', path: ['language'], value: next }])
            setSnapshot(form.getSnapshot())
            setNotice(ok ? 'saved' : 'failed')
          } catch (error) {
            setNotice('failed')
          } finally {
            setSaving(false)
          }
        }
        const statusNote = snapshot.status === 'loading'
          ? c.loading
          : snapshot.status === 'unavailable'
            ? c.unavailable
            : snapshot.writable === false
              ? c.readOnly
              : ''
        const options = [
          { value: 'auto', label: c.auto },
          { value: 'zh', label: c.zh },
          { value: 'en', label: c.en },
        ]

        return h('div', { style: { display: 'flex', flexDirection: 'column', gap: '8px', padding: '4px 0 2px' } },
          h('div', { style: { display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' } },
            h('label', { htmlFor: 'jiangjieshi-language', style: { fontSize: '14px', fontWeight: 600 } }, c.title),
            h('select', {
              id: 'jiangjieshi-language',
              'aria-label': c.aria,
              value: current,
              disabled: unavailable || saving,
              onChange,
              style: {
                minWidth: '210px',
                padding: '6px 10px',
                borderRadius: '8px',
                border: '1px solid rgba(127,127,127,0.4)',
                background: 'rgba(127,127,127,0.12)',
                color: 'inherit',
                fontSize: '13px',
              },
            }, options.map(option => h('option', { key: option.value, value: option.value }, option.label))),
          ),
          h('p', { style: { margin: 0, fontSize: '12px', opacity: 0.72, lineHeight: 1.5 } }, c.description),
          h('p', { style: { margin: 0, fontSize: '12px', opacity: 0.68, lineHeight: 1.5 } }, c.autoNote),
          statusNote ? h('p', { style: { margin: 0, fontSize: '12px', color: '#c98b32' } }, statusNote) : null,
          notice ? h('p', { role: 'status', style: { margin: 0, fontSize: '12px', opacity: 0.8 } }, c[notice]) : null,
        )
      }
    }

    return {
      inject: ['slots', 'configForms'],
      apply(ctx) {
        const form = ctx.configForms.get(NS)
        const Component = makeLanguageSettings(form)
        ctx.slots.inject('plugins.bundle.config', () => ctx.slots.register({
          name: 'plugins.bundle.config',
          key: 'dsh-jiangjieshi',
        }, Component))
      },
    }
  },
})
