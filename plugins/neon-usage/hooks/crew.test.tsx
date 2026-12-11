import { expect, mock, test } from 'claude-code/testing'

const BAND = {
  plugin: 'neon-usage',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 30,
    bodyColumns: 120,
    scroll: { offset: 0, bodyRows: 29 },
    view: {},
  },
} as const

test('an agent proposes, can be changed, and starts only on Launch', async ($, on) => {
  const sent: string[] = []
  let drafts = 0
  mock.clock(on)
  mock.store(on)
  on('session.usage', () => ({ value: { startedAt: 0, context: { window: 200000 }, rateLimits: [] } }))
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => ({ value: { isAnswered: true, text: `Task ${++drafts}` } }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_, e) => {
    sent.push(e.text)
    return { text: e.text }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of ['terminal', 'desktop', 'vscode', 'mobile'] as const) {
    const ui = await $.ui.mount({ ...BAND, surface })
    for (const id of ['owl', 'vicki', 'mouse', 'rydia']) {
      expect(await ui.find({ key: `crew-${id}` })).toBeDefined()
    }
    await ui.unmount()
  }

  const ui = await $.ui.mount({ ...BAND, surface: 'desktop' })
  await ui.press({ key: 'crew-mouse' })
  await ui.press({ key: 'other' })
  await ui.press({ key: 'revise' })
  await ui.input({ key: 'change', text: 'make it smaller' })
  expect(sent.length).toBe(0)
  expect(await ui.find({ type: 'Text', text: /Task 3/ })).toBeDefined()
  await ui.press({ key: 'launch' })
  expect(sent).toEqual(['Use the jt-agents:mouse subagent to do this task, then report back: Task 3'])
  expect(await ui.find({ key: 'launch' })).toBeUndefined()
  await ui.unmount()
})
