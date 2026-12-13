import { Activity, CheckSquare, CircleMinus, Clock3, Layers3, Tags } from 'lucide-react'
import { Badge } from './ui'
import { date, number, tally, type Dashboard } from './model'

export function Metrics({ data, selected }: { data: Dashboard; selected: number }) {
  const channels = data.subscriptions
  const metrics = [
    ['Total subscriptions', channels.length, Layers3, 'violet'],
    ['Active channels', channels.filter(row => row.activity === 'Active').length, Activity, 'green'],
    ['Potentially inactive', channels.filter(row => row.activity === 'Potentially inactive').length, Clock3, 'amber'],
    ['Uncategorized', channels.filter(row => !row.category).length, Tags, 'blue'],
    ['Selected channels', selected, CheckSquare, 'violet'],
    ['Removed subscriptions', data.history.reduce((sum, job) => sum + job.removed, 0), CircleMinus, 'red'],
  ] as const
  return <div className="metrics">{metrics.map(([label, value, Icon, tone]) => <article className="panel metric" key={label}>
    <div className={`metric-icon ${tone}`}><Icon size={17}/></div><div><div className="metric-value">{number.format(value)}</div><div className="metric-label">{label}</div></div>
  </article>)}</div>
}

function Bars({ values }: { values: [string, number][] }) {
  const max = Math.max(1, ...values.map(([, count]) => count))
  return values.length ? <div className="bars">{values.map(([label, count]) => <div key={label}>
    <div className="spread"><span>{label}</span><strong>{count}</strong></div>
    <div className="bar-track"><span style={{ width: `${count * 100 / max}%` }}/></div>
  </div>)}</div> : <p className="chart-empty">No subscription data yet.</p>
}

export function Analytics({ data }: { data: Dashboard }) {
  const channels = data.subscriptions
  const categories = tally(channels, row => row.category ?? 'Uncategorized').sort((a, b) => b[1] - a[1])
  const visibleCategories = categories.length > 5
    ? [...categories.slice(0, 5), ['Other categories', categories.slice(5).reduce((sum, [, count]) => sum + count, 0)] as [string, number]]
    : categories
  const growth = tally(channels.filter(row => !!row.subscribed), row => row.subscribed!.slice(0, 4)).sort(([a], [b]) => a.localeCompare(b))
  let total = 0
  const cumulative = growth.map(([year, count]) => ({ year, count: total += count }))
  const colors: Record<string, string> = { Active: 'var(--teal)', 'Potentially inactive': 'var(--saffron)', Unavailable: '#e17083', Unknown: '#90a0bb' }
  const parts = tally(channels, row => row.activity)
  let start = 0
  const stops = parts.map(([status, count]) => {
    const end = start + count * 100 / channels.length
    const stop = `${colors[status]} ${start}% ${end}%`
    start = end
    return stop
  }).join(', ')
  const points = cumulative.map(({ count }, index) => [20 + index * 360 / Math.max(1, cumulative.length - 1), 112 - count * 88 / Math.max(1, total)])
  const path = points.map(([x, y], index) => `${index ? 'L' : 'M'}${x},${y}`).join(' ')
  const area = points.length ? `${path} L${points.at(-1)![0]},112 L20,112 Z` : ''
  return <>
    <div className="charts">
      <section className="panel chart"><div className="panel-head"><h2>Activity breakdown</h2><p>Based on the latest public upload</p></div>
        <div className="donut-content">
          <div className="donut" style={{ background: stops ? `conic-gradient(${stops})` : undefined }}>
            <div><strong>{number.format(channels.length)}</strong><small>Channels</small></div>
          </div>
          <div className="legend">{['Active', 'Potentially inactive', 'Unavailable', 'Unknown'].map(status => <div className="spread" key={status}>
            <span><i style={{ background: colors[status] }}/>{status}</span><strong>{parts.find(([key]) => key === status)?.[1] ?? 0}</strong>
          </div>)}</div>
        </div>
      </section>
      <section className="panel chart"><div className="panel-head"><h2>Subscriptions over time</h2><p>Cumulative by year for channels still in your library</p></div>
        {points.length ? <figure className="trend">
          <svg viewBox="0 0 400 125" role="img" aria-label={cumulative.map(({ year, count }) => `${year}: ${count}`).join(', ')}>
            <defs><linearGradient id="trend-fill" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop stopColor="var(--electric)" stopOpacity=".24"/><stop offset="1" stopColor="var(--electric)" stopOpacity=".02"/></linearGradient></defs>
            {[28, 56, 84, 112].map(y => <line key={y} x1="20" x2="380" y1={y} y2={y} className="chart-line" />)}
            <path d={area} fill="url(#trend-fill)"/><path d={path} fill="none" stroke="var(--accent)" strokeWidth="3" strokeLinejoin="round"/>
            {points.map(([x, y], index) => <circle key={x} cx={x} cy={y} r="3.6" fill="var(--accent)"><title>{cumulative[index].year}: {cumulative[index].count}</title></circle>)}
          </svg>
          <figcaption>{cumulative.map(({ year }) => <span key={year}>{year}</span>)}</figcaption>
        </figure> : <p className="chart-empty">No subscription dates yet.</p>}
      </section>
    </div>
    <div className="charts secondary">
      <section className="panel chart"><div className="panel-head"><h2>By category</h2></div><Bars values={visibleCategories}/></section>
      <section className="panel chart"><div className="panel-head"><h2>Cleanup recommendations</h2></div><Bars values={tally(channels, row => row.recommendation)}/>
        <div className="chart-history"><h3>Recent cleanup</h3>{data.history.length ? data.history.slice(0, 3).map(job => <div key={job.id} className="spread"><span>{date(job.created)} · {job.removed} removed</span><Badge value={job.status}/></div>) : <p>No cleanup operations yet.</p>}</div>
      </section>
    </div>
  </>
}
