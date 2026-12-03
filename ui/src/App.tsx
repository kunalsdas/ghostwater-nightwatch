import { useAppApi } from '@kirocrew/app-sdk'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'

const BASE = '/api/apps/ghostwater-nightwatch'
const ATTRIBUTION = 'Contains modified Copernicus Sentinel data 2017–2026'

const C = {
  bg: '#07090D',
  water: '#00E5FF',
  alive: '#3DFFA8',
  ghost: 'rgba(220,235,255,0.55)',
  text: '#DCEBFF',
  dim: 'rgba(220,235,255,0.6)',
  line: 'rgba(220,235,255,0.14)',
  panel: 'rgba(220,235,255,0.04)',
}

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
  inspection_conducted: 'Yes' | 'No' | null
  location_agreement: { pdf_vs_portal_m: number | null; used: 'portal' | 'pdf' } | null
  success_story: boolean | null
  new_water_nearby: {
    area_m2: number
    centroid_offset_m: number
    first_seen: string
    before_frequency: number
    after_frequency: number
  } | null
  footprint_source_detail: string | null
}
interface Change { site_id: string; name: string; at: string; from: string[]; to: string[]; new_scenes: number }
interface Digest { run_id: string; created_at: string; headline: string; lines: string[]; attribution: string }
interface Run { id: string; status: string; path?: 'mcp' | 'direct' | null; steps: { name: string; status: string }[]; error: string | null }
interface SitesResponse { sites: Site[]; changes: Change[] }

const label = (v: string[]): string => (v.length ? v.join(' + ') : 'NONE')

function verdictStyle(v: string): CSSProperties {
  if (v === 'ALIVE') return { color: C.alive, border: `1px solid ${C.alive}` }
  if (v === 'GHOST') return { color: C.ghost, border: `1px dashed ${C.ghost}` }
  if (v === 'PRE_EXISTING') return { color: C.water, border: `1px solid ${C.water}` }
  return { color: C.dim, border: `1px solid ${C.line}` }
}

function Badge({ v }: { v: string }) {
  return (
    <span style={{ ...verdictStyle(v), borderRadius: 4, padding: '1px 7px', fontSize: 11, marginRight: 4, whiteSpace: 'nowrap' }}>
      {v}
    </span>
  )
}

const card: CSSProperties = { background: C.panel, border: `1px solid ${C.line}`, borderRadius: 8, padding: 16, marginBottom: 20 }
const h2: CSSProperties = { margin: '0 0 12px', fontSize: 13, letterSpacing: 2, textTransform: 'uppercase', color: C.water, fontWeight: 600 }
const th: CSSProperties = { textAlign: 'left', padding: '6px 8px', color: C.dim, fontWeight: 500, borderBottom: `1px solid ${C.line}` }
const td: CSSProperties = { padding: '8px', borderBottom: `1px solid ${C.line}`, verticalAlign: 'top' }

export default function GhostwaterNightWatch() {
  const api = useAppApi()
  const [data, setData] = useState<SitesResponse | null>(null)
  const [digest, setDigest] = useState<Digest | null>(null)
  const [run, setRun] = useState<Run | null>(null)
  const [error, setError] = useState<string | null>(null)
  const timer = useRef<number | null>(null)

  const load = useCallback(async () => {
    try {
      const [s, d] = await Promise.all([
        api.get<SitesResponse>(`${BASE}/sites`),
        api.get<{ digests: Digest[] }>(`${BASE}/digests`),
      ])
      setData(s)
      setDigest(d.digests[0] ?? null)
      setError(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load the watchlist.')
    }
  }, [api])

  useEffect(() => {
    void load()
    return () => { if (timer.current) window.clearTimeout(timer.current) }
  }, [load])

  const poll = useCallback((id: string) => {
    timer.current = window.setTimeout(async () => {
      try {
        const r = await api.get<Run>(`${BASE}/runs/${id}`)
        setRun(r)
        if (r.status === 'queued' || r.status === 'running') poll(id)
        else void load()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Could not read the run.')
      }
    }, 1500)
  }, [api, load])

  const start = async () => {
    setError(null)
    try {
      const res = await api.post<{ run_id: string }>(`${BASE}/check`, { max_sites: 5 })
      setRun({ id: res.run_id, status: 'queued', steps: [], error: null })
      poll(res.run_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start the check.')
    }
  }

  const busy = run !== null && (run.status === 'queued' || run.status === 'running')

  return (
    <div style={{ background: C.bg, color: C.text, minHeight: '100%', padding: '24px 28px', overflowY: 'auto', flex: 1, fontSize: 13 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20, gap: 16, flexWrap: 'wrap' }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, color: C.water, letterSpacing: 1 }}>Ghostwater Night Watch</h1>
          <div style={{ color: C.dim, marginTop: 4 }}>The spirits keep watching. Sites with new satellite images are re-checked, then ranked by inspection priority.</div>
        </div>
        <button
          onClick={() => void start()}
          disabled={busy}
          style={{ background: busy ? 'transparent' : C.water, color: busy ? C.water : C.bg, border: `1px solid ${C.water}`,
            borderRadius: 6, padding: '9px 16px', fontWeight: 600, cursor: busy ? 'default' : 'pointer' }}
        >
          {busy ? 'Watching…' : 'Run night watch now'}
        </button>
      </div>

      {error && <div style={{ ...card, borderColor: C.ghost, borderStyle: 'dashed' }}>{error}</div>}

      {run && (
        <div style={card}>
          <h2 style={h2}>Current run{run.path ? ` · scene source: ${run.path}` : ''}</h2>
          <div>
            {run.steps.map((s) => (
              <span key={s.name} style={{ marginRight: 16, color: s.status === 'done' ? C.alive : C.water }}>
                {s.name}: {s.status}
              </span>
            ))}
            {run.steps.length === 0 && <span style={{ color: C.dim }}>{run.status}</span>}
          </div>
          {run.error && <div style={{ marginTop: 8, color: C.ghost }}>{run.error}</div>}
        </div>
      )}

      <div style={card}>
        <h2 style={h2}>Latest digest</h2>
        {digest ? (
          <>
            <div style={{ fontSize: 15, marginBottom: 8 }}>{digest.headline}</div>
            {digest.lines.map((l, i) => <p key={i} style={{ margin: '6px 0', color: C.dim }}>{l}</p>)}
            <div style={{ color: C.dim, marginTop: 8, fontSize: 11 }}>{digest.created_at}</div>
          </>
        ) : (
          <div style={{ color: C.dim }}>No digest yet. Run the night watch to write one.</div>
        )}
      </div>

      <div style={card}>
        <h2 style={h2}>Watchlist by inspection priority</h2>
        {!data ? <div style={{ color: C.dim }}>Loading…</div> : data.sites.length === 0 ? (
          <div style={{ color: C.dim }}>No Ghostwater site results found. Set GHOSTWATER_ROOT to the Ghostwater checkout.</div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  <th style={th}>#</th><th style={th}>Site</th><th style={th}>Verdict and evidence</th>
                  <th style={th}>New scenes</th><th style={th}>Last checked</th>
                </tr>
              </thead>
              <tbody>
                {data.sites.map((s) => (
                  <tr key={s.id}>
                    <td style={td}>{s.priority}</td>
                    <td style={td}><strong>{s.id}</strong><div style={{ color: C.dim }}>{s.name}{s.district ? `, ${s.district}` : ''}</div></td>
                    <td style={td}>
                      {s.verdict.map((v) => <Badge key={v} v={v} />)}
                      <div>{s.wording}</div>
                      <div style={{ color: C.dim }}>{s.evidence_line}</div>
                      {s.new_water_nearby && (
                        <div style={{ color: C.dim }}>
                          Outline re-anchored to water that appeared after construction ({Math.round(s.new_water_nearby.centroid_offset_m)} m from the reported point).
                        </div>
                      )}
                      {s.location_agreement && s.location_agreement.pdf_vs_portal_m !== null && (
                        <div style={{ color: C.dim }}>Location sources differ by {Math.round(s.location_agreement.pdf_vs_portal_m)} m.</div>
                      )}
                      {s.footprint_source_detail && <div style={{ color: C.dim }}>Outline source: {s.footprint_source_detail}</div>}
                      {s.inspection_conducted === 'Yes' && <div style={{ color: C.dim }}>Inspection already conducted.</div>}
                      {s.last_error && <div style={{ color: C.ghost }}>Last re-check failed: {s.last_error}</div>}
                    </td>
                    <td style={td}>{s.new_scenes}</td>
                    <td style={td}>{s.last_checked ?? 'not yet'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div style={card}>
        <h2 style={h2}>Verdict-change timeline</h2>
        {!data || data.changes.length === 0 ? (
          <div style={{ color: C.dim }}>No verdict has moved yet.</div>
        ) : (
          <ol style={{ listStyle: 'none', margin: 0, padding: 0, borderLeft: `1px solid ${C.water}` }}>
            {data.changes.map((c, i) => (
              <li key={`${c.site_id}-${c.at}-${i}`} style={{ padding: '0 0 14px 16px', position: 'relative' }}>
                <span style={{ position: 'absolute', left: -4, top: 4, width: 7, height: 7, borderRadius: '50%', background: C.water }} />
                <div style={{ color: C.dim, fontSize: 11 }}>{c.at}</div>
                <div>
                  <strong>{c.site_id}</strong> moved from {label(c.from)} to {label(c.to)} after {c.new_scenes} new clear {c.new_scenes === 1 ? 'image' : 'images'}.
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>

      <div style={{ color: C.dim, fontSize: 11, textAlign: 'center', paddingBottom: 8 }}>{ATTRIBUTION}</div>
    </div>
  )
}
