// Run with: npm test  (Node's built-in runner; TZ is fixed by the script)
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { dayWord, formatAgo, formatDuration, formatLastWatch, formatNextWatch } from './format.ts'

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

test('next watch is last run plus the weekly interval', () => {
  // last run 6 d 20 h ago -> 3 h 30 min left of 7 d; 1 h ago -> 6 d 23 h
  assert.equal(formatNextWatch(at('2025-06-01T00:00:00'), at('2025-06-01T01:00:00')), 'Next watch: in about 6 d 23 h')
  assert.equal(formatNextWatch(at('2025-05-25T08:00:00'), at('2025-05-31T03:30:00')), 'Next watch: in about 1 d 4 h')
  assert.equal(formatNextWatch(at('2025-05-25T00:00:00'), at('2025-05-31T20:30:00')), 'Next watch: in about 3 h 30 min')
})

test('next watch, edge cases', () => {
  assert.equal(formatNextWatch(null, at('2025-06-01T00:00:00')), 'Next watch: on the first weekly run')
  assert.equal(formatNextWatch(new Date('nope'), at('2025-06-01T00:00:00')), 'Next watch: on the first weekly run')
  assert.equal(formatNextWatch(at('2025-06-01T00:00:00'), at('2025-06-08T00:00:00')), 'Next watch: due now')
  assert.equal(formatNextWatch(at('2025-05-01T00:00:00'), at('2025-06-01T00:00:00')), 'Next watch: due now')
  assert.equal(formatNextWatch(at('2025-06-01T00:00:00'), at('2025-06-07T23:59:30')), 'Next watch: in under 1 min')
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

