// Run with: npm test  (Node's built-in runner; TZ is fixed by the script)
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { dayWord, formatAgo, formatDuration, formatLastWatch, formatNextWatch, nextWeeklyRun } from './format.ts'

const at = (s: string): Date => new Date(s) // local time, e.g. '2025-06-02T02:00:00'

test('formatDuration', () => {
  assert.equal(formatDuration(10_000), 'under 1 min')
  assert.equal(formatDuration(12 * 60_000), '12 min')
  assert.equal(formatDuration((4 * 60 + 12) * 60_000), '4 h 12 min')
  assert.equal(formatDuration(3 * 3_600_000), '3 h')
  assert.equal(formatDuration((51 * 60 + 59) * 60_000), '2 d 3 h')
  assert.equal(formatDuration(2 * 86_400_000), '2 d')
  assert.equal(formatDuration(-5), 'under 1 min')
})

test('next watch, tonight style', () => {
  assert.equal(formatNextWatch(at('2025-06-02T02:00:00'), at('2025-06-01T21:48:00')), 'Next watch: tonight 02:00 (in 4 h 12 min)')
})

test('next watch, other days', () => {
  assert.equal(formatNextWatch(at('2025-06-01T14:30:00'), at('2025-06-01T09:00:00')), 'Next watch: today 14:30 (in 5 h 30 min)')
  assert.equal(formatNextWatch(at('2025-06-01T22:00:00'), at('2025-06-01T09:00:00')), 'Next watch: tonight 22:00 (in 13 h)')
  assert.equal(formatNextWatch(at('2025-06-02T09:05:00'), at('2025-06-01T09:00:00')), 'Next watch: tomorrow 09:05 (in 1 d)')
  assert.equal(formatNextWatch(at('2025-06-09T02:00:00'), at('2025-06-02T02:00:00')), 'Next watch: Mon 9 Jun 02:00 (in 7 d)')
})

test('next watch, edge cases', () => {
  assert.equal(formatNextWatch(null, at('2025-06-01T00:00:00')), 'Next watch: with the next weekly run')
  assert.equal(formatNextWatch(new Date('nope'), at('2025-06-01T00:00:00')), 'Next watch: with the next weekly run')
  assert.equal(formatNextWatch(at('2025-06-01T00:00:00'), at('2025-06-01T00:00:00')), 'Next watch: due now')
  assert.equal(formatNextWatch(at('2025-05-31T00:00:00'), at('2025-06-01T00:00:00')), 'Next watch: due now')
  assert.equal(formatNextWatch(at('2025-06-01T02:00:30'), at('2025-06-01T02:00:00')), 'Next watch: today 02:00 (in under 1 min)')
})

test('dayWord', () => {
  assert.equal(dayWord(at('2025-06-02T01:00:00'), at('2025-06-01T20:00:00')), 'tonight')
  assert.equal(dayWord(at('2025-06-02T01:00:00'), at('2025-06-01T10:00:00')), 'tomorrow')
})

test('last watch', () => {
  const now = at('2025-06-01T12:00:00')
  assert.equal(formatLastWatch(at('2025-06-01T09:00:00'), now, 5, 2), 'Last watch: 3 h ago · 5 sites · 2 changed')
  assert.equal(formatLastWatch(at('2025-06-01T11:59:40'), now, 1, 0), 'Last watch: just now · 1 site · 0 changed')
  assert.equal(formatLastWatch(at('2025-05-30T09:00:00'), now, 0, 0), 'Last watch: 2 d 3 h ago · 0 sites · 0 changed')
  assert.equal(formatLastWatch(null, now, 3, 1), 'Last watch: none yet')
  assert.equal(formatAgo(at('2025-06-01T13:00:00'), now), 'just now')
})

test('weekly schedule: next Sunday 02:00 and its header text', () => {
  const now = at('2025-06-04T11:30:00') // Wednesday
  const next = nextWeeklyRun(now)
  assert.equal(next.getTime(), at('2025-06-08T02:00:00').getTime())
  assert.equal(formatNextWatch(next, now), 'Next watch: Sunday 02:00 (in 3 d 14 h)')
  assert.equal(formatNextWatch(nextWeeklyRun(at('2025-06-05T11:30:00')), at('2025-06-05T11:30:00')), 'Next watch: Sunday 02:00 (in 2 d 14 h)')
})

test('weekly schedule: Sunday boundaries', () => {
  assert.equal(nextWeeklyRun(at('2025-06-08T01:59:00')).getTime(), at('2025-06-08T02:00:00').getTime())
  assert.equal(nextWeeklyRun(at('2025-06-08T02:00:00')).getTime(), at('2025-06-15T02:00:00').getTime())
  assert.equal(formatNextWatch(nextWeeklyRun(at('2025-06-08T03:00:00')), at('2025-06-08T03:00:00')), 'Next watch: Sun 15 Jun 02:00 (in 6 d 23 h)')
  assert.equal(formatNextWatch(nextWeeklyRun(at('2025-06-07T22:00:00')), at('2025-06-07T22:00:00')), 'Next watch: tonight 02:00 (in 4 h)')
})
