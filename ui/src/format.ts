// Pure time formatters for the Night Watch header. No Date.now() here: callers pass `now`.

const MIN = 60_000
const HOUR = 60 * MIN
const DAY = 24 * HOUR
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const pad = (n: number): string => String(n).padStart(2, '0')
const clock = (d: Date): string => `${pad(d.getHours())}:${pad(d.getMinutes())}`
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

/** "tonight", "today", "tomorrow" or "Mon 3 Jun", by local calendar day. */
export function dayWord(target: Date, now: Date): string {
  const diff = Math.round((startOfDay(target) - startOfDay(now)) / DAY)
  const h = target.getHours()
  if (diff === 0) return h >= 18 ? 'tonight' : 'today'
  if (diff === 1) return h < 5 && now.getHours() >= 18 ? 'tonight' : 'tomorrow'
  return `${WEEKDAYS[target.getDay()]} ${target.getDate()} ${MONTHS[target.getMonth()]}`
}

/** "Next watch: tonight 02:00 (in 4 h 12 min)". */
export function formatNextWatch(next: Date | null, now: Date): string {
  if (!next || Number.isNaN(next.getTime())) return 'Next watch: with the next weekly run'
  const ms = next.getTime() - now.getTime()
  if (ms <= 0) return 'Next watch: due now'
  return `Next watch: ${dayWord(next, now)} ${clock(next)} (in ${formatDuration(ms)})`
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
