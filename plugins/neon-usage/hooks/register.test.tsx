import { expect, mock, test } from 'claude-code/testing'

const BAND = {
  plugin: 'neon-usage',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 10,
    bodyColumns: 120,
    scroll: { offset: 0, bodyRows: 9 },
    view: {},
  },
} as const

test('gauges, percentages and warning colours on every surface', async ($, on) => {
  mock.clock(on)
  mock.store(on)
  on('session.usage', () => ({
    value: {
      startedAt: 0,
      context: { window: 200000, percent: 42 },
      rateLimits: [
        { kind: 'five_hour', percentUsed: 93 },
        { kind: 'seven_day', percentUsed: 75 },
      ],
      cost: { usd: 1.5 },
    },
  }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))

  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of ['desktop', 'vscode'] as const) {
    const ui = await $.ui.mount({ ...BAND, surface })
    const svg = await ui.find({ type: 'Svg' })
    expect(String(svg?.props.alt)).toBe('CRITICAL, CONTEXT 42%, 5-HOUR 93%, WEEKLY 75%, COST 15%')
    const source = String(svg?.props.source)
    expect(source.includes('#ff9f1c')).toBe(true)
    expect(source.includes('#ff3b30')).toBe(true)
    if (surface === 'desktop') console.log('SVG:' + source)
    await ui.unmount()
  }

  for (const surface of ['terminal', 'mobile'] as const) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect((await ui.find({ type: 'Text', text: /15%/ }))?.text).toBe(' 15%')
    await ui.unmount()
  }
})
