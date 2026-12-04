// Pure time formatters for the Night Watch header. No Date.now() here: callers pass `now`.

const MIN = 60_000
const HOUR = 60 * MIN
const DAY = 24 * HOUR
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const FULL_WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const startOfDay = (d: Date): number => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()

/** "12 min", "4 h 12 min", "3 h", "2 d 3 h". Rounds down to whole minutes; under a minute reads "under 1 min". */
export function formatDuration(ms: number): string {
  const total = Math.max(0, Math.floor(ms / MIN))
  if (total < 1) return 'under 1 min'
  if (total < 60) return `${total} min`
  if (total < 24 * 60) {
    const h = Math.floor(total / 60)
    const m = total % 60
    return m === 0 ? `${h} h` : `${h} h ${m} min`
  }
  const d = Math.floor(total / (24 * 60))
  const h = Math.floor((total % (24 * 60)) / 60)
  return h === 0 ? `${d} d` : `${d} d ${h} h`
}

/** "tonight", "today", "tomorrow", a weekday ("Sunday") within the week, or "Mon 3 Jun", by local calendar day. */
export function dayWord(target: Date, now: Date): string {
  const diff = Math.round((startOfDay(target) - startOfDay(now)) / DAY)
  const h = target.getHours()
  if (diff === 0) return h >= 18 ? 'tonight' : 'today'
  if (diff === 1) return h < 5 && now.getHours() >= 18 ? 'tonight' : 'tomorrow'
  if (diff >= 2 && diff <= 6) return FULL_WEEKDAYS[target.getDay()]
  return `${WEEKDAYS[target.getDay()]} ${target.getDate()} ${MONTHS[target.getMonth()]}`
}

/** The weekly cron is `every: 604800` seconds in app.json. It sets an interval, not a time of day. */
export const WATCH_INTERVAL_MS = 7 * DAY

/** "Next watch: in about 6 d 4 h" from the last run plus the interval. */
export function formatNextWatch(lastRun: Date | null, now: Date, intervalMs: number = WATCH_INTERVAL_MS): string {
  if (!lastRun || Number.isNaN(lastRun.getTime())) return 'Next watch: on the first weekly run'
  const ms = lastRun.getTime() + intervalMs - now.getTime()
  if (ms <= 0) return 'Next watch: due now'
  return ms < MIN ? 'Next watch: in under 1 min' : `Next watch: in about ${formatDuration(ms)}`
}

/** "3 h ago", "just now". Future times read "just now". */
export function formatAgo(at: Date, now: Date): string {
  const ms = now.getTime() - at.getTime()
  if (ms < MIN) return 'just now'
  return `${formatDuration(ms)} ago`
}

/** "Last watch: 3 h ago · 5 sites · 2 changed". */
export function formatLastWatch(at: Date | null, now: Date, sites: number, changed: number): string {
  if (!at || Number.isNaN(at.getTime())) return 'Last watch: none yet'
  return `Last watch: ${formatAgo(at, now)} · ${sites} ${sites === 1 ? 'site' : 'sites'} · ${changed} changed`
}
