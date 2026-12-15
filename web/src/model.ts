export type Channel = {
  id: string; channel: string; name: string; image: string | null; description: string; url: string;
  subscribers: number | null; videos: number | null; subscribed: string | null; uploaded: string | null; watched: string | null;
  category: string | null; override: string | null; suggestion: string | null; activity: string;
  recommendation: string; reasons: string[];
}
export type Account = { id: string; name: string; synced: string | null }
export type Session = { account: string | null; accounts: Account[]; demo: boolean }
export type Quota = { limit: number; spent: number; remaining: number }
export type History = { id: string; status: string; kind: string; created: string; total: number; removed: number }
export type Item = { id: string; name: string; channel: string; url: string; subscribed: string | null; removed: string | null; status: string; error: string | null }
export type Job = Omit<History, 'removed' | 'total'> & { items: Item[] }
export type Preferences = { months: number; keep: string[]; review: string[] }
export type Dashboard = { subscriptions: Channel[]; categories: string[]; preferences: Preferences; quota: Quota; history: History[] }
export type WatchImport = { new: number; duplicate: number; unmatched: number; skipped: number }
export type Preview = { items: Pick<Channel, 'id' | 'name' | 'url' | 'image'>[]; estimated_units: number; quota: Quota; demo: boolean }
export const activity = ['Active', 'Potentially inactive', 'Unavailable', 'Unknown']
export const recommendations = ['Keep', 'Review', 'Unsubscribe Candidate', 'Unclassified']
export const defaultCategoryCount = 15

export async function api<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const response = await fetch('/api' + path, {
    method,
    ...(data instanceof File
      ? { headers: { 'Content-Type': 'application/zip' }, body: data }
      : data === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  })
  const result = await response.json()
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Check the values and try again.')
  return result as T
}

export type Filters = {
  search: string; category: string; activity: string; recommendation: string; min: string; max: string;
  subscribedAfter: string; subscribedBefore: string; uploadedAfter: string; uploadedBefore: string;
}
export const defaults: Filters = {
  search: '', category: '', activity: '', recommendation: '', min: '', max: '',
  subscribedAfter: '', subscribedBefore: '', uploadedAfter: '', uploadedBefore: '',
}
export type Sort = 'name' | 'category' | 'activity' | 'subscribers' | 'videos' | 'subscribed' | 'uploaded' | 'watched' | 'recommendation'
export const columns: [Sort, string][] = [
  ['name', 'Channel'], ['category', 'Category'], ['activity', 'Activity'],
  ['subscribers', 'Subscribers'], ['uploaded', 'Last public upload (YouTube)'], ['watched', 'Last watched (from import)'],
  ['subscribed', 'Subscribed'],
  ['videos', 'Videos'], ['recommendation', 'Recommendation'],
]
export function filterChannels(channels: Channel[], filters: Filters, sort: Sort, desc: boolean) {
  const search = filters.search.trim().toLowerCase()
  const matches = (actual: string | null, after: string, before: string) => {
    const day = actual?.slice(0, 10)
    return (!after || Boolean(day && day >= after)) && (!before || Boolean(day && day <= before))
  }
  return channels.filter(row =>
    (!search || [row.name, row.description, row.channel].some(value => value.toLowerCase().includes(search))) &&
    (!filters.category || (row.category ?? 'Uncategorized') === filters.category) &&
    (!filters.activity || row.activity === filters.activity) &&
    (!filters.recommendation || row.recommendation === filters.recommendation) &&
    (!filters.min || (row.subscribers !== null && row.subscribers >= Number(filters.min))) &&
    (!filters.max || (row.subscribers !== null && row.subscribers <= Number(filters.max))) &&
    matches(row.subscribed, filters.subscribedAfter, filters.subscribedBefore) &&
    matches(row.uploaded, filters.uploadedAfter, filters.uploadedBefore)
  ).sort((a, b) => {
    const left = a[sort], right = b[sort]
    if (left === null) return right === null ? 0 : 1
    if (right === null) return -1
    const order = typeof left === 'number' && typeof right === 'number' ? left - right : String(left).localeCompare(String(right))
    return desc ? -order : order
  })
}
export const compact = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 })
export const number = new Intl.NumberFormat('en')
export function date(value: string | null) {
  return value ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '—'
}
export function tally<T>(items: T[], series: (item: T) => string) {
  const counts = new Map<string, number>()
  for (const item of items) {
    const key = series(item)
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return [...counts]
}
export function stored<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem(key) ?? 'null') ?? fallback
  } catch {
    return fallback
  }
}
