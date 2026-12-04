import assert from 'node:assert/strict'
import { test } from 'node:test'
import { backoffDelays, retryWithBackoff, STARTUP_BACKOFF } from './retry.ts'

test('delays double, are capped, and add up to the 10 s budget', () => {
  const d = backoffDelays(STARTUP_BACKOFF)
  assert.deepEqual(d.slice(0, 4), [500, 1000, 2000, 2000])
  assert.equal(d.reduce((a, b) => a + b, 0), 10_000)
})

test('succeeds after transient failures without an error', async () => {
  let calls = 0
  const waited: number[] = []
  const v = await retryWithBackoff(async () => {
    calls += 1
    if (calls < 3) throw new Error('Request failed (502)')
    return 'ok'
  }, STARTUP_BACKOFF, async (ms) => { waited.push(ms) })
  assert.equal(v, 'ok')
  assert.deepEqual(waited, [500, 1000])
})

test('throws the last error once the budget is spent', async () => {
  let calls = 0
  let total = 0
  await assert.rejects(
    retryWithBackoff(async () => { calls += 1; throw new Error(`Request failed (502) #${calls}`) }, STARTUP_BACKOFF,
      async (ms) => { total += ms }),
    /Request failed \(502\) #\d+/,
  )
  assert.equal(total, 10_000)
  assert.equal(calls, backoffDelays(STARTUP_BACKOFF).length + 1)
})

test('stops waiting when cancelled', async () => {
  let calls = 0
  await assert.rejects(retryWithBackoff(async () => { calls += 1; throw new Error('x') }, STARTUP_BACKOFF, async () => {}, () => true))
  assert.equal(calls, 1)
})
