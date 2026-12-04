// Pure helpers for the watchlist: summary counts, filters and groups. The category itself comes
// from the backend (`category`), which has the one display-category function.

export type Category = 'no_water' | 'check_coordinates' | 'cant_tell' | 'water_confirmed' | 'water_before'

export const CATEGORY_ORDER: readonly Category[] = ['no_water', 'check_coordinates', 'cant_tell', 'water_confirmed', 'water_before']

export const CATEGORY_LABEL: Readonly<Record<Category, string>> = {
  no_water: 'No water seen',
  check_coordinates: 'Coordinates need checking',
  cant_tell: "Can't tell",
  water_confirmed: 'Water confirmed',
  water_before: 'Water before 2022',
}

export interface ListedSite {
  id: string
  name: string
  district: string
  state?: string | null
  kind?: 'claim' | 'lost_water' | 'control' | null
  category: Category
  inspection_conducted?: 'Yes' | 'No' | null
}

export const GROUP_PREVIEW = 8

/** Control sites and world lakes are not ponds on the watchlist. */
export const isPond = (s: Pick<ListedSite, 'kind'>): boolean => s.kind !== 'control' && s.kind !== 'lost_water'

export interface Summary {
  ponds: number
  counts: Record<Category, number>
  notInspected: number
}

export function summarise(sites: readonly ListedSite[]): Summary {
  const counts: Record<Category, number> = { no_water: 0, check_coordinates: 0, cant_tell: 0, water_confirmed: 0, water_before: 0 }
  let ponds = 0
  let notInspected = 0
  for (const s of sites) {
    if (!isPond(s)) continue
    ponds += 1
    counts[s.category] += 1
    if (s.inspection_conducted === 'No') notInspected += 1
  }
  return { ponds, counts, notInspected }
}

/** "190 ponds on watch · 62 water confirmed · 31 no water seen · 44 coordinates need checking · 14 can't tell · 151 not yet inspected on the Mission register" */
export function formatSummary(s: Summary): string {
  const parts = [
    `${s.ponds} ${s.ponds === 1 ? 'pond' : 'ponds'} on watch`,
    `${s.counts.water_confirmed} water confirmed`,
    `${s.counts.no_water} no water seen`,
    `${s.counts.check_coordinates} coordinates need checking`,
    `${s.counts.cant_tell} can't tell`,
  ]
  if (s.counts.water_before > 0) parts.push(`${s.counts.water_before} water before 2022`)
  parts.push(`${s.notInspected} not yet inspected on the Mission register`)
  return parts.join(' · ')
}

export interface Filter {
  state: string
  query: string
}
export const ALL_STATES = ''

export function statesOf(sites: readonly ListedSite[]): string[] {
  return [...new Set(sites.map((s) => s.state).filter((x): x is string => typeof x === 'string' && x !== ''))].sort()
}

/** Keeps the incoming (inspection priority) order. The query matches name, id or district. */
export function filterSites<T extends ListedSite>(sites: readonly T[], f: Filter): T[] {
  const q = f.query.trim().toLowerCase()
  return sites.filter((s) => {
    if (f.state !== ALL_STATES && s.state !== f.state) return false
    if (!q) return true
    return [s.name, s.id, s.district].some((x) => typeof x === 'string' && x.toLowerCase().includes(q))
  })
}

export interface Group<T> {
  category: Category
  label: string
  total: number
  shown: T[]
}

/** Non-empty groups in category order. `expanded` lists the categories showing every site. */
export function groupSites<T extends ListedSite>(sites: readonly T[], expanded: ReadonlySet<Category> = new Set()): Group<T>[] {
  return CATEGORY_ORDER.flatMap((category) => {
    const all = sites.filter((s) => s.category === category)
    if (all.length === 0) return []
    return [{ category, label: CATEGORY_LABEL[category], total: all.length, shown: expanded.has(category) ? all : all.slice(0, GROUP_PREVIEW) }]
  })
}
