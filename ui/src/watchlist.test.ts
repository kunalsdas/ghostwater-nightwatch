import assert from 'node:assert/strict'
import { test } from 'node:test'
import { filterSites, formatSummary, groupSites, summarise, statesOf } from './watchlist.ts'
import type { Category, ListedSite } from './watchlist.ts'

const mk = (id: string, category: Category, extra: Partial<ListedSite> = {}): ListedSite =>
  ({ id, name: `Pond ${id}`, district: 'Kamrup', state: 'Assam', category, kind: 'claim', inspection_conducted: 'No', ...extra })

const sites: ListedSite[] = [
  mk('A1', 'no_water'),
  mk('B1', 'check_coordinates'),
  mk('B2', 'check_coordinates', { state: 'Odisha', district: 'Puri', inspection_conducted: 'Yes' }),
  mk('C1', 'cant_tell'),
  mk('D1', 'water_confirmed'),
  mk('K1', 'no_water', { kind: 'control' }),
]

test('summary counts ponds only and formats the strip', () => {
  const s = summarise(sites)
  assert.equal(s.ponds, 5)
  assert.equal(s.notInspected, 4)
  assert.equal(formatSummary(s), "5 ponds on watch · 1 water confirmed · 1 no water seen · 2 coordinates need checking · 1 can't tell · 4 not yet inspected on the Mission register")
})

test('summary names water-before sites only when there are some', () => {
  assert.match(formatSummary(summarise([mk('P', 'water_before')])), /1 pond on watch .* 1 water before 2022 · 1 not yet/)
})

test('filter by state and by name, id or district', () => {
  assert.deepEqual(statesOf(sites), ['Assam', 'Odisha'])
  assert.deepEqual(filterSites(sites, { state: 'Odisha', query: '' }).map((s) => s.id), ['B2'])
  assert.deepEqual(filterSites(sites, { state: '', query: 'puri' }).map((s) => s.id), ['B2'])
  assert.deepEqual(filterSites(sites, { state: '', query: ' d1 ' }).map((s) => s.id), ['D1'])
  assert.deepEqual(filterSites(sites, { state: '', query: 'pond a' }).map((s) => s.id), ['A1'])
  assert.equal(filterSites(sites, { state: '', query: '' }).length, sites.length)
})

test('groups follow category order, preview 8, expand on request', () => {
  const many = Array.from({ length: 12 }, (_, i) => mk(`W${i}`, 'check_coordinates'))
  const g = groupSites([...many, mk('A1', 'no_water'), mk('C1', 'cant_tell')])
  assert.deepEqual(g.map((x) => x.category), ['no_water', 'check_coordinates', 'cant_tell'])
  assert.equal(g[1].total, 12)
  assert.equal(g[1].shown.length, 8)
  assert.equal(groupSites(many, new Set(['check_coordinates']))[0].shown.length, 12)
  assert.deepEqual(groupSites([]), [])
})
