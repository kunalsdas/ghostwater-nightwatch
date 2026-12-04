// Retry with backoff, so a backend that is still starting does not show an error on first load.

export interface BackoffOptions {
  /** Total time to keep retrying before the last error is thrown. */
  budgetMs: number
  firstDelayMs: number
  maxDelayMs: number
}

export const STARTUP_BACKOFF: BackoffOptions = { budgetMs: 10_000, firstDelayMs: 500, maxDelayMs: 2_000 }

/** Delays between attempts: doubling from `firstDelayMs`, capped, and never past the budget. */
export function backoffDelays(o: BackoffOptions): number[] {
  const out: number[] = []
  let spent = 0
  let next = o.firstDelayMs
  while (spent < o.budgetMs) {
    const d = Math.min(next, o.maxDelayMs, o.budgetMs - spent)
    out.push(d)
    spent += d
    next = Math.min(next * 2, o.maxDelayMs)
  }
  return out
}

/** Runs `fn`; on failure waits and tries again until the budget is used up, then throws the last error. */
export async function retryWithBackoff<T>(
  fn: () => Promise<T>,
  o: BackoffOptions = STARTUP_BACKOFF,
  sleep: (ms: number) => Promise<void> = (ms) => new Promise((r) => setTimeout(r, ms)),
  cancelled: () => boolean = () => false,
): Promise<T> {
  let last: unknown
  const delays = backoffDelays(o)
  for (let i = 0; i <= delays.length; i++) {
    try {
      return await fn()
    } catch (e) {
      last = e
    }
    if (i < delays.length) {
      await sleep(delays[i])
      if (cancelled()) break
    }
  }
  throw last
}
