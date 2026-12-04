import { useAppApi } from '@kirocrew/app-sdk'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import { formatLastWatch, formatNextWatch, nextWeeklyRun } from './format'
import { retryWithBackoff } from './retry'
import { ALL_STATES, CATEGORY_LABEL, filterSites, formatSummary, groupSites, GROUP_PREVIEW, statesOf, summarise } from './watchlist'
import type { Category } from './watchlist'

const BASE = '/api/apps/ghostwater-nightwatch'
const ATTRIBUTION = 'Contains modified Copernicus Sentinel data 2017–2026'

const C = {
  bg: '#07090D',
  water: '#00E5FF',
  alive: '#3DFFA8',
  ghost: 'rgba(220,235,255,0.55)',
  before: '#FFB547',
  text: '#DCEBFF',
  dim: 'rgba(220,235,255,0.6)',
  line: 'rgba(220,235,255,0.14)',
  panel: 'rgba(220,235,255,0.04)',
}
const DISPLAY = "'Cormorant Garamond', Georgia, 'Times New Roman', serif"
const BODY = "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"

type StageName = 'scout' | 'analyst' | 'scribe'
type StageStatus = 'idle' | 'running' | 'done' | 'failed'

interface Site {
  id: string
  name: string
  district: string
  verdict: string[]
  confidence: string
  wording: string
  evidence_line: string
  last_checked: string | null
  last_verdict: string[]
  new_scenes: number
  last_error: string | null
  priority: number
  category: Category
  thumb_url?: string | null
  kind?: 'claim' | 'lost_water' | 'control' | null
  state?: string | null
  inspection_conducted?: 'Yes' | 'No' | null
  location_note?: string | null
  location_agreement?: { pdf_vs_portal_m: number | null; used: 'portal' | 'pdf' | null } | null
  success_story?: boolean | null
  new_water_nearby?: { area_m2: number | null; centroid_offset_m: number | null; first_seen: string | null } | null
  footprint_source_detail?: string | null
  request_url?: string | null
}
interface Change { site_id: string; name: string; at: string; from: string[]; to: string[]; new_scenes: number }
interface ReportGroup { key: string; title: string; total: number; items: { id: string; text: string }[]; more: string | null }
interface Digest {
  run_id: string; created_at: string; headline: string; lines: string[]; attribution: string
  groups?: ReportGroup[]; notes?: string[]
}
interface Run { id: string; status: string; path?: 'mcp' | 'direct' | null; error: string | null }
interface Stage { name: StageName; status: StageStatus; items: number; path: 'mcp' | 'direct' | null; at: string | null }
interface Counts { queued: number; rechecked: number; moved: number; failed: number; changed?: number }
interface Latest {
  run: (Run & { started_at: string | null; finished_at: string | null }) | null
  stages: Stage[]
  counts?: Counts
  schedule_seconds: number
}
interface WorldWatchRow {
  id: string; name: string; country: string | null; verdict_label: string | null
  first_year: number | null; last_year: number | null; first_km2: number | null; last_km2: number | null
}
interface SitesResponse { sites: Site[]; changes: Change[]; world_watch?: WorldWatchRow[] }

const VERDICT_LABEL: Record<string, string> = {
  ALIVE: 'Water confirmed',
  GHOST: 'No water seen',
  PRE_EXISTING: 'Water before 2022',
  CANT_TELL: "Can't tell",
}
const verdictLabel = (v: string[]): string => (v.length ? v.map((x) => VERDICT_LABEL[x] ?? x).join(' + ') : 'No verdict')
const verdictColor = (v: string): string =>
  v === 'ALIVE' ? C.alive : v === 'PRE_EXISTING' ? C.before : v === 'GHOST' ? C.ghost : C.dim
const COORDS_COLOR = '#9FB0C8'

const STAGES: { name: StageName; title: string; role: string }[] = [
  { name: 'scout', title: 'Scout', role: 'Finds new scenes' },
  { name: 'analyst', title: 'Analyst', role: 'Re-runs the engine' },
  { name: 'scribe', title: 'Scribe', role: 'Writes the report' },
]
const STATUS_COLOR: Record<StageStatus, string> = { idle: C.dim, running: C.water, done: C.alive, failed: C.before }

const fmt = (iso: string | null | undefined): string => {
  if (!iso) return 'not yet'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

const CSS = `
@font-face{font-family:'Cormorant Garamond';font-weight:600;font-style:normal;font-display:swap;
  src:url('/fonts/cormorant-garamond-latin-600-normal.woff2') format('woff2')}
.gw-root *{box-sizing:border-box}
.gw-flow{stroke-dasharray:6 6;animation:gw-dash 0.8s linear infinite}
.gw-pulse{animation:gw-pulse 1.4s ease-in-out infinite}
.gw-spin{animation:gw-spin 0.9s linear infinite}
.gw-row:hover{background:rgba(0,229,255,0.04)}
@keyframes gw-dash{to{stroke-dashoffset:-12}}
@keyframes gw-pulse{50%{opacity:.35}}
@keyframes gw-spin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion: reduce){.gw-flow,.gw-pulse,.gw-spin{animation:none}}
`

const card: CSSProperties = { background: C.panel, border: `1px solid ${C.line}`, borderRadius: 10, padding: 18, marginBottom: 20 }
const h2: CSSProperties = { margin: '0 0 14px', fontSize: 12, letterSpacing: 2.4, textTransform: 'uppercase', color: C.water, fontWeight: 600 }

function Spinner() {
  return (
    <svg className="gw-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.3" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  )
}

function Connector({ active, done }: { active: boolean; done: boolean }) {
  const color = active ? C.water : done ? C.alive : C.line
  return (
    <svg width="64" height="12" viewBox="0 0 64 12" style={{ flex: '0 0 auto' }} aria-hidden="true">
      <line className={active ? 'gw-flow' : undefined} x1="2" y1="6" x2="54" y2="6" stroke={color} strokeWidth="2" strokeLinecap="round" />
      <path d="M52 1l8 5-8 5" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function PipelineStrip({ stages }: { stages: Stage[] }) {
  const by = new Map(stages.map((s) => [s.name, s]))
  return (
    <div style={{ ...card, display: 'flex', alignItems: 'stretch', gap: 8, flexWrap: 'wrap' }} aria-label="Agent pipeline">
      {STAGES.map((def, i) => {
        const s = by.get(def.name)
        const status: StageStatus = s?.status ?? 'idle'
        const col = STATUS_COLOR[status]
        const prev = i > 0 ? by.get(STAGES[i - 1].name) : undefined
        return (
          <div key={def.name} style={{ display: 'contents' }}>
            {i > 0 && (
              <div style={{ display: 'flex', alignItems: 'center' }}>
                <Connector active={status === 'running'} done={prev?.status === 'done' && status !== 'idle'} />
              </div>
            )}
            <div style={{ flex: '1 1 200px', border: `1px solid ${status === 'idle' ? C.line : col}`, borderRadius: 10, padding: '12px 14px', minWidth: 190 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontFamily: DISPLAY, fontSize: 22, fontWeight: 600 }}>{def.title}</span>
                <span style={{ color: col, fontSize: 11, textTransform: 'uppercase', letterSpacing: 1.4, display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span className={status === 'running' ? 'gw-pulse' : undefined} style={{ width: 8, height: 8, borderRadius: '50%', background: col, display: 'inline-block' }} />
                  {status}
                </span>
              </div>
              <div style={{ color: C.dim, fontSize: 12, marginBottom: 8 }}>{def.role}</div>
              <div style={{ fontSize: 12, color: C.dim, display: 'grid', gap: 2 }}>
                <span>Last run: <span style={{ color: C.text }}>{fmt(s?.at)}</span></span>
                <span>Processed: <span style={{ color: C.text }}>{s ? s.items : 0} {def.name === 'scribe' ? 'report lines' : 'sites'}</span></span>
                <span>Data path: <span style={{ color: C.text }}>{s?.path === 'mcp' ? 'MCP' : s?.path === 'direct' ? 'Direct' : def.name === 'scribe' ? 'Local' : '–'}</span></span>
              </div>
            </div>
          </div>
        )
      })}
    </div>
  )
}

function Chip({ children }: { children: ReactNode }) {
  return (
    <span style={{ border: `1px solid ${C.line}`, color: C.dim, borderRadius: 999, padding: '1px 9px', fontSize: 11, whiteSpace: 'nowrap' }}>
      {children}
    </span>
  )
}

function VerdictTag({ v, coords }: { v: string; coords?: boolean }) {
  if (coords && v === 'GHOST') {
    return (
      <span style={{ color: COORDS_COLOR, border: `1px solid ${COORDS_COLOR}`, borderRadius: 4, padding: '1px 8px',
        fontFamily: DISPLAY, fontSize: 17, fontWeight: 600, whiteSpace: 'nowrap' }}>
        {CATEGORY_LABEL.check_coordinates}
      </span>
    )
  }
  const col = verdictColor(v)
  return (
    <span style={{ color: col, border: `1px ${v === 'GHOST' ? 'dashed' : 'solid'} ${col}`, borderRadius: 4, padding: '1px 8px',
      fontFamily: DISPLAY, fontSize: 17, fontWeight: 600, whiteSpace: 'nowrap' }}>
      {VERDICT_LABEL[v] ?? v}
    </span>
  )
}

const NOT_INSPECTED_CHIP = 'not yet inspected on the Mission register'

function chipsFor(s: Site): string[] {
  const out: string[] = []
  if (s.inspection_conducted === 'No') out.push(NOT_INSPECTED_CHIP)
  if (s.kind === 'control') out.push('Control site')
  const d = s.location_agreement?.pdf_vs_portal_m
  if (typeof d === 'number' && d > 150) out.push(`Location sources differ · ${Math.round(d)} m`)
  if (s.success_story) out.push('Mission success story')
  return out
}

const hasOffset = (s: Site): s is Site & { new_water_nearby: { centroid_offset_m: number } } =>
  typeof s.new_water_nearby?.centroid_offset_m === 'number'

function VerdictIcon({ v, size = 22 }: { v: string | undefined; size?: number }) {
  const common = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true }
  if (v === 'GHOST') {
    return <svg {...common}><path d="M5 21V11a7 7 0 0 1 14 0v10l-3-2-2 2-2-2-2 2-2-2z" strokeDasharray="3 2" /><circle cx="9.5" cy="11" r="1" /><circle cx="14.5" cy="11" r="1" /></svg>
  }
  if (v === 'ALIVE') return <svg {...common}><path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z" /></svg>
  if (v === 'PRE_EXISTING') return <svg {...common}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
  return <svg {...common}><circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h.01" /></svg>
}

/** Satellite thumbnail, or a neutral placeholder with the verdict icon when there is none (or it fails to load). */
function Thumb({ s }: { s: Site }) {
  const [failed, setFailed] = useState(false)
  const box: CSSProperties = { width: 48, height: 48, borderRadius: 6, border: `1px solid ${C.line}`, flex: '0 0 48px', background: '#0C1118' }
  if (!s.thumb_url || failed) {
    const v = s.verdict[0]
    return (
      <div role="img" aria-label={`No thumbnail for ${s.name || s.id}`} title="No thumbnail available"
        style={{ ...box, display: 'flex', alignItems: 'center', justifyContent: 'center', color: v ? verdictColor(v) : C.dim }}>
        <VerdictIcon v={v} />
      </div>
    )
  }
  return <img src={s.thumb_url} loading="lazy" decoding="async" alt={`Satellite thumbnail of ${s.name || s.id}`} width={48} height={48} style={{ ...box, objectFit: 'cover' }} onError={() => setFailed(true)} />
}

function SiteRow({ s, change }: { s: Site; change: Change | undefined }) {
  const chips = chipsFor(s)
  return (
    <li className="gw-row" style={{ display: 'flex', gap: 14, padding: '12px 8px', borderBottom: `1px solid ${C.line}`, alignItems: 'flex-start' }}>
      <div style={{ width: 26, color: C.dim, fontSize: 12, paddingTop: 4 }} title="Inspection priority">{s.priority}</div>
      <Thumb s={s} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <strong>{s.id}</strong>
          <span style={{ color: C.dim }}>{s.name}{s.district ? `, ${s.district}` : ''}</span>
        </div>
        <div style={{ margin: '6px 0', display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          {s.verdict.map((v) => <VerdictTag key={v} v={v} coords={s.category === 'check_coordinates'} />)}
          {change && (
            <span style={{ color: C.water, fontSize: 12 }} title={`Changed ${fmt(change.at)}`}>
              {verdictLabel(change.from)} → {verdictLabel(change.to)}
            </span>
          )}
        </div>
        <div>{s.wording}</div>
        <div style={{ color: C.dim, fontSize: 12 }}>{s.evidence_line}</div>
        {hasOffset(s) && (
          <div style={{ fontSize: 12, marginTop: 4 }}>New water found {Math.round(s.new_water_nearby.centroid_offset_m)} m from the registered point</div>
        )}
        {s.location_note && <div style={{ color: C.before, fontSize: 12, marginTop: 4 }}>{s.location_note}</div>}
        {chips.length > 0 && <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 8 }}>{chips.map((c) => <Chip key={c}>{c}</Chip>)}</div>}
        {s.last_error && <div style={{ color: C.before, fontSize: 12, marginTop: 6 }}>Last re-check failed: {s.last_error}</div>}
      </div>
      <div style={{ textAlign: 'right', fontSize: 12, color: C.dim, flex: '0 0 130px' }}>
        <div>{s.new_scenes} new {s.new_scenes === 1 ? 'scene' : 'scenes'}</div>
        <div>Checked {s.last_checked ? fmt(s.last_checked) : 'not yet'}</div>
        {s.request_url && (
          <a href={s.request_url} target="_blank" rel="noopener noreferrer" style={{ color: C.water, display: 'inline-block', marginTop: 6 }}
            title="Opens a public GitHub issue asking for a new check of this site">
            Request a check
          </a>
        )}
      </div>
    </li>
  )
}

const input: CSSProperties = { background: 'transparent', color: C.text, border: `1px solid ${C.line}`, borderRadius: 6, padding: '6px 10px', fontSize: 13, fontFamily: BODY }
const linkButton: CSSProperties = { background: 'transparent', color: C.water, border: 'none', cursor: 'pointer', fontFamily: BODY, fontSize: 12, padding: '4px 8px' }

function SummaryStrip({ sites }: { sites: Site[] }) {
  return <div role="status" aria-label="Watchlist summary" style={{ marginBottom: 14, color: C.text, lineHeight: 1.6 }}>{formatSummary(summarise(sites))}</div>
}

function Watchlist({ sites, lastChange }: { sites: Site[]; lastChange: Map<string, Change> }) {
  const [state, setState] = useState(ALL_STATES)
  const [query, setQuery] = useState('')
  const [expanded, setExpanded] = useState<ReadonlySet<Category>>(new Set())
  const [collapsed, setCollapsed] = useState<ReadonlySet<Category>>(new Set())
  const toggle = (set: ReadonlySet<Category>, c: Category): Set<Category> => {
    const next = new Set(set)
    if (!next.delete(c)) next.add(c)
    return next
  }
  const shown = filterSites(sites, { state, query })
  const groups = groupSites(shown, expanded)
  const states = statesOf(sites)
  return (
    <>
      <SummaryStrip sites={sites} />
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 12 }}>
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search name, id or district"
          aria-label="Search the watchlist" style={{ ...input, flex: '1 1 220px' }} />
        {states.length > 1 && (
          <select value={state} onChange={(e) => setState(e.target.value)} aria-label="Filter by state" style={input}>
            <option value={ALL_STATES}>All states</option>
            {states.map((st) => <option key={st} value={st}>{st}</option>)}
          </select>
        )}
      </div>
      {groups.length === 0 && <div style={{ color: C.dim }}>No sites match this search.</div>}
      {groups.map((g) => {
        const open = !collapsed.has(g.category)
        const all = expanded.has(g.category)
        return (
          <section key={g.category} aria-label={g.label} style={{ marginBottom: 12 }}>
            <button onClick={() => setCollapsed(toggle(collapsed, g.category))} aria-expanded={open}
              style={{ ...linkButton, color: C.text, fontSize: 13, letterSpacing: 1.2, textTransform: 'uppercase', width: '100%', textAlign: 'left',
                borderBottom: `1px solid ${C.line}`, padding: '8px 4px' }}>
              {open ? '▾' : '▸'} {g.label} <span style={{ color: C.dim }}>· {g.total}</span>
            </button>
            {open && (
              <>
                <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
                  {g.shown.map((s) => <SiteRow key={s.id} s={s} change={lastChange.get(s.id)} />)}
                </ul>
                {g.total > GROUP_PREVIEW && (
                  <button onClick={() => setExpanded(toggle(expanded, g.category))} style={linkButton}>
                    {all ? `Show first ${GROUP_PREVIEW}` : `Show all ${g.total}`}
                  </button>
                )}
              </>
            )}
          </section>
        )
      })}
    </>
  )
}

const km2 = (n: number | null): string => (n === null ? '–' : `${n} km²`)

function WorldWatch({ rows }: { rows: WorldWatchRow[] }) {
  return (
    <div style={card}>
      <h2 style={h2}>World Watch</h2>
      <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
        {rows.map((r) => (
          <li key={r.id} className="gw-row" style={{ display: 'flex', gap: 12, flexWrap: 'wrap', padding: '8px', borderBottom: `1px solid ${C.line}`, alignItems: 'baseline' }}>
            <strong style={{ flex: '1 1 180px' }}>{r.name}</strong>
            <span style={{ color: C.dim, flex: '0 1 140px' }}>{r.country ?? ''}</span>
            <span style={{ color: C.water, flex: '0 1 150px' }}>{r.verdict_label ?? 'No verdict'}</span>
            <span style={{ color: C.dim, flex: '0 1 200px' }} title="Open-water area, first to last observed year">
              {km2(r.first_km2)} → {km2(r.last_km2)}{r.first_year !== null && r.last_year !== null ? ` (${r.first_year}–${r.last_year})` : ''}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function NightReport({ digest, counts, runId }: { digest: Digest | null; counts: Counts | undefined; runId: string | undefined }) {
  if (!digest) {
    return (
      <div style={card}>
        <h2 style={h2}>Night report</h2>
        <div style={{ fontFamily: DISPLAY, fontSize: 22 }}>No report yet.</div>
        <div style={{ color: C.dim, marginTop: 6 }}>
          On the next weekly run, Scout looks for new clear Sentinel-2 images, Analyst re-checks only the sites that have some, and Scribe writes the report here.
          You can also run the night watch now.
        </div>
      </div>
    )
  }
  const showCounts = counts !== undefined && runId === digest.run_id
  return (
    <div style={{ ...card, borderColor: 'rgba(0,229,255,0.35)', background: 'linear-gradient(180deg, rgba(0,229,255,0.06), rgba(220,235,255,0.02))' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
        <h2 style={h2}>Night report</h2>
        <span style={{ color: C.dim, fontSize: 12 }}>{fmt(digest.created_at)}</span>
      </div>
      <div style={{ fontFamily: DISPLAY, fontSize: 26, lineHeight: 1.2, marginBottom: 10 }}>{digest.headline}</div>
      {showCounts && counts && (
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
          <Chip>{counts.queued} queued</Chip><Chip>{counts.rechecked} re-checked</Chip>
          <Chip>{counts.moved} verdict{counts.moved === 1 ? '' : 's'} moved</Chip>
          {counts.failed > 0 && <Chip>{counts.failed} to retry</Chip>}
        </div>
      )}
      {(digest.groups ?? []).map((g) => (
        <section key={g.key} style={{ marginBottom: 12 }} aria-label={g.title}>
          <div style={{ fontSize: 12, letterSpacing: 1.4, textTransform: 'uppercase', color: C.text, marginBottom: 6 }}>
            {g.title} <span style={{ color: C.dim }}>· {g.total}</span>
          </div>
          <ul style={{ margin: 0, padding: 0, listStyle: 'none' }}>
            {g.items.map((it, i) => (
              <li key={`${it.id}-${i}`} style={{ padding: '6px 0 6px 14px', color: C.dim, borderLeft: `2px solid ${C.water}`, marginBottom: 6 }}>{it.text}</li>
            ))}
            {g.more && <li style={{ padding: '2px 0 2px 14px', color: C.dim }}>{g.more}</li>}
          </ul>
        </section>
      ))}
      {(digest.groups ? digest.notes ?? [] : digest.lines).map((l, i) => (
        <div key={`n${i}`} style={{ padding: '4px 0 4px 14px', color: C.dim }}>{l}</div>
      ))}
    </div>
  )
}

export default function GhostwaterNightWatch() {
  const api = useAppApi()
  const [data, setData] = useState<SitesResponse | null>(null)
  const [digest, setDigest] = useState<Digest | null>(null)
  const [latest, setLatest] = useState<Latest | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const [now, setNow] = useState(() => new Date())
  const timer = useRef<number | null>(null)

  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 30_000)
    return () => window.clearInterval(t)
  }, [])

  const fetchAll = useCallback(async (): Promise<Latest> => {
    const [s, d, l] = await Promise.all([
      api.get<SitesResponse>(`${BASE}/sites`),
      api.get<{ digests: Digest[] }>(`${BASE}/digests`),
      api.get<Latest>(`${BASE}/runs/latest`),
    ])
    setData(s)
    setDigest(d.digests[0] ?? null)
    setLatest(l)
    setError(null) // a later success dismisses an earlier error
    return l
  }, [api])

  const load = useCallback(async (): Promise<Latest | null> => {
    try {
      return await fetchAll()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load the watchlist.')
      return null
    }
  }, [fetchAll])

  const poll = useCallback(() => {
    if (timer.current) window.clearTimeout(timer.current)
    timer.current = window.setTimeout(async () => {
      const l = await load()
      // Keep polling while a run is active, and after a failed request until one succeeds.
      if (l === null || (l.run && (l.run.status === 'queued' || l.run.status === 'running'))) poll()
    }, 1500)
  }, [load])

  useEffect(() => {
    let gone = false
    // The backend may still be starting: retry for 10 s before showing an error.
    retryWithBackoff(fetchAll, undefined, undefined, () => gone).then(
      (l) => { if (!gone && l.run && (l.run.status === 'queued' || l.run.status === 'running')) poll() },
      (e: unknown) => {
        if (gone) return
        setError(e instanceof Error ? e.message : 'Could not load the watchlist.')
        poll()
      },
    )
    return () => { gone = true; if (timer.current) window.clearTimeout(timer.current) }
  }, [fetchAll, poll])

  const start = async () => {
    setError(null)
    setStarting(true)
    try {
      await api.post<{ run_id: string }>(`${BASE}/check`, { max_sites: 5 })
      await load()
      poll()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start the check.')
    } finally {
      setStarting(false)
    }
  }

  const busy = starting || latest?.run?.status === 'queued' || latest?.run?.status === 'running'
  const stages: Stage[] = latest?.stages ?? []
  const lastStart = latest?.run?.started_at
  const next = latest ? nextWeeklyRun(now) : null
  const lastAt = latest?.run?.finished_at ?? lastStart
  const nextText = formatNextWatch(next, now)
  const lastText = formatLastWatch(lastAt ? new Date(lastAt) : null, now, latest?.counts?.rechecked ?? 0, latest?.counts?.changed ?? latest?.counts?.moved ?? 0)
  const lastChange = new Map<string, Change>()
  if (data) {
    for (const s of data.sites) {
      const c = data.changes.find((x) => x.site_id === s.id)
      if (c && s.last_checked && c.at === s.last_checked) lastChange.set(s.id, c)
    }
  }

  return (
    <div className="gw-root" style={{ background: C.bg, color: C.text, minHeight: '100%', padding: '26px 30px', overflowY: 'auto', flex: 1, fontSize: 13, fontFamily: BODY }}>
      <style>{CSS}</style>
      <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 22, gap: 16, flexWrap: 'wrap' }}>
        <div>
          <h1 style={{ margin: 0, fontFamily: DISPLAY, fontWeight: 600, fontSize: 34, letterSpacing: 1.5, lineHeight: 1 }}>
            GHOSTWATER <span style={{ color: C.water }}>· Night Watch</span>
          </h1>
          <div style={{ color: C.dim, marginTop: 8, display: 'grid', gap: 2 }}>
            <span style={{ color: C.text }}>{nextText}</span>
            <span>{lastText}</span>
          </div>
        </div>
        <button
          onClick={() => void start()}
          disabled={busy}
          style={{ background: busy ? 'transparent' : C.water, color: busy ? C.water : C.bg, border: `1px solid ${C.water}`, fontFamily: BODY,
            borderRadius: 8, padding: '10px 18px', fontWeight: 600, fontSize: 13, cursor: busy ? 'default' : 'pointer',
            display: 'inline-flex', alignItems: 'center', gap: 8 }}
        >
          {busy && <Spinner />}
          {busy ? 'Watching…' : 'Run night watch now'}
        </button>
      </header>

      {error && <div style={{ ...card, borderColor: C.ghost, borderStyle: 'dashed' }}>{error}</div>}
      {latest?.run?.error && <div style={{ ...card, borderColor: C.before }}>{latest.run.error}</div>}

      <PipelineStrip stages={stages} />
      <NightReport digest={digest} counts={latest?.counts} runId={latest?.run?.id} />

      <div style={card}>
        <h2 style={h2}>Watchlist by inspection priority</h2>
        {!data ? <div style={{ color: C.dim }}>Loading…</div> : data.sites.length === 0 ? (
          <div style={{ color: C.dim }}>No Ghostwater site results found. Set GHOSTWATER_ROOT to the Ghostwater checkout.</div>
        ) : (
          <Watchlist sites={data.sites} lastChange={lastChange} />
        )}
      </div>

      {data && data.world_watch && data.world_watch.length > 0 && <WorldWatch rows={data.world_watch} />}

      <div style={card}>
        <h2 style={h2}>Verdict-change timeline</h2>
        {!data || data.changes.length === 0 ? (
          <div style={{ color: C.dim }}>No verdict has moved yet.</div>
        ) : (
          <ol style={{ listStyle: 'none', margin: 0, padding: 0, borderLeft: `1px solid ${C.water}` }}>
            {data.changes.map((c, i) => (
              <li key={`${c.site_id}-${c.at}-${i}`} style={{ padding: '0 0 14px 16px', position: 'relative' }}>
                <span style={{ position: 'absolute', left: -4, top: 4, width: 7, height: 7, borderRadius: '50%', background: C.water }} />
                <div style={{ color: C.dim, fontSize: 11 }}>{fmt(c.at)}</div>
                <div>
                  <strong>{c.site_id}</strong> moved from {verdictLabel(c.from)} to {verdictLabel(c.to)} after {c.new_scenes} new clear {c.new_scenes === 1 ? 'image' : 'images'}.
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>

      <footer style={{ color: C.dim, fontSize: 11, textAlign: 'center', padding: '6px 0 10px' }}>{ATTRIBUTION}</footer>
    </div>
  )
}
