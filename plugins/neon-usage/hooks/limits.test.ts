import { expect, test } from 'claude-code/testing'

import { expire, merge } from './limits'

const at = (hour: number, percentUsed: number) => ({
  kind: 'five_hour',
  percentUsed,
  resetsAt: `2026-12-10T${String(hour).padStart(2, '0')}:00:00Z`,
})

test('the freshest reading wins and a passed window empties', () => {
  // Another session saw more use in the same window.
  expect(merge([at(10, 60)], [at(10, 20)])).toEqual([at(10, 60)])
  // A new window replaces the old one, even though it is lower.
  expect(merge([at(10, 90)], [at(15, 5)])).toEqual([at(15, 5)])
  // An idle session with nothing of its own still shows the shared figure.
  expect(merge([at(10, 60)], [])).toEqual([at(10, 60)])
  expect(expire([at(10, 60)], Date.parse('2026-12-10T11:00:00Z'))).toEqual([{ kind: 'five_hour', percentUsed: 0 }])
})
