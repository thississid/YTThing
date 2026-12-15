import { useEffect, useState, type ReactNode } from 'react'
import { ArrowDown, ArrowUp, Check, ChevronLeft, ChevronRight, ExternalLink, LayoutGrid, List, Search, Settings2, SlidersHorizontal, X } from 'lucide-react'
import { activity, columns, compact, date, defaults, filterChannels, recommendations, stored, type Channel, type Filters, type Sort } from './model'
import { Avatar, Badge, Button, Empty } from './ui'

type Props = {
  channels: Channel[]; categories: string[]; filters: Filters; setFilters: (filters: Filters) => void;
  selected: Set<string>; setSelected: (ids: Set<string>) => void; details: (channel: Channel) => void;
  review: () => void; overview?: boolean; cleanup?: boolean; onBrowse?: () => void;
}

export function Channels({ channels, categories, filters, setFilters, selected, setSelected, details, review, overview, cleanup, onBrowse }: Props) {
  const [view, setView] = useState(() => stored('yt.view', 'list'))
  const [visible, setVisible] = useState<Sort[]>(() => stored('yt.columns.v2', [...stored<Sort[]>('yt.columns', ['name', 'category', 'activity', 'subscribers', 'uploaded']), 'watched']))
  const [sort, setSort] = useState<Sort>('name')
  const [desc, setDesc] = useState(false)
  const [advanced, setAdvanced] = useState(false)
  const [page, setPage] = useState(0)
  const [size, setSize] = useState(10)
  const [columnsOpen, showColumns] = useState(false)
  const results = filterChannels(channels, filters, sort, desc)
  const pageCount = Math.max(1, Math.ceil(results.length / size))
  const activePage = Math.min(page, pageCount - 1)
  const pageRows = results.slice(activePage * size, (activePage + 1) * size)
  const all = results.length > 0 && results.every(row => selected.has(row.id))
  const enabled = Object.values(filters).filter(Boolean).length
  const activeColumns = columns.filter(([key]) => visible.includes(key) || (cleanup && key === 'recommendation'))

  useEffect(() => { localStorage.setItem('yt.view', JSON.stringify(view)) }, [view])
  useEffect(() => { localStorage.setItem('yt.columns.v2', JSON.stringify(visible)) }, [visible])

  function filter(field: keyof Filters, value: string) {
    setFilters({ ...filters, [field]: value })
    setPage(0)
  }

  function toggle(id: string) {
    const next = new Set(selected)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setSelected(next)
  }

  function selectFiltered() {
    const next = new Set(selected)
    for (const row of results) {
      if (all) next.delete(row.id)
      else next.add(row.id)
    }
    setSelected(next)
  }

  function order(key: Sort) {
    setDesc(key === sort ? !desc : false)
    setSort(key)
    setPage(0)
  }

  function cell(row: Channel, key: Sort): ReactNode {
    if (key === 'name') return <button className="channel-link" onClick={() => details(row)}>
      <Avatar name={row.name} image={row.image}/><span><strong>{row.name}</strong><small>{row.description || row.channel}</small></span>
    </button>
    if (key === 'activity' || key === 'recommendation') return <Badge value={row[key]}/>
    if (key === 'category') return row.category ? <span className="category-chip">{row.category}</span> : <span className="muted">Uncategorized</span>
    if (key === 'watched') return row.watched ? date(row.watched) : 'Unknown'
    if (key === 'subscribed' || key === 'uploaded') return date(row[key])
    return row[key] === null ? '—' : compact.format(row[key])
  }

  return <section className="panel library">
    <div className="panel-head spread"><div><h2>{overview ? 'Subscription library' : 'Channels'}</h2><p>{results.length.toLocaleString()} channels {enabled ? 'match your filters' : 'in your library'}</p></div>
      {overview && <Button onClick={onBrowse}>View all <ChevronRight size={15}/></Button>}
      {!overview && results.length > 0 && <Button variant="ghost" onClick={selectFiltered}>{all ? 'Deselect filtered' : 'Select all filtered'} <Check size={15}/></Button>}
    </div>
    <div className="toolbar">
      <label className="search"><Search size={17}/><input aria-label="Search channels" placeholder="Search channels…" value={filters.search} onChange={event => filter('search', event.target.value)}/>{filters.search && <Button icon variant="ghost" aria-label="Clear search" onClick={() => filter('search', '')}><X size={14}/></Button>}</label>
      <select aria-label="Category filter" value={filters.category} onChange={event => filter('category', event.target.value)}><option value="">All categories</option>{['Uncategorized', ...categories].map(category => <option key={category}>{category}</option>)}</select>
      <select aria-label="Activity filter" value={filters.activity} onChange={event => filter('activity', event.target.value)}><option value="">All activity</option>{activity.map(status => <option key={status}>{status}</option>)}</select>
      <Button onClick={() => setAdvanced(!advanced)} aria-expanded={advanced}><SlidersHorizontal size={16}/> Filters {enabled ? <span className="filter-count">{enabled}</span> : null}</Button>
      <div className="toolbar-end">
        <div className="columns-control"><Button icon aria-expanded={columnsOpen} aria-label="Column visibility" onClick={() => showColumns(!columnsOpen)}><Settings2 size={17}/></Button>
          {columnsOpen && <div className="popover">{columns.slice(1).filter(([key]) => !cleanup || key !== 'recommendation').map(([key, label]) => <label key={key}><input type="checkbox" checked={visible.includes(key)} onChange={event => setVisible(event.target.checked ? [...visible, key] : visible.filter(value => value !== key))}/>{label}</label>)}</div>}
        </div>
        <div className="segmented" aria-label="Channel view">
          <Button icon variant="ghost" aria-pressed={view === 'list'} aria-label="Table view" onClick={() => setView('list')}><List size={17}/></Button>
          <Button icon variant="ghost" aria-pressed={view === 'grid'} aria-label="Grid view" onClick={() => setView('grid')}><LayoutGrid size={16}/></Button>
        </div>
      </div>
    </div>
    {advanced && <div className="advanced">
      <label>Minimum subscribers<input value={filters.min} min="0" type="number" onChange={event => filter('min', event.target.value)}/></label>
      <label>Maximum subscribers<input value={filters.max} min="0" type="number" onChange={event => filter('max', event.target.value)}/></label>
      <label>Subscribed after<input type="date" value={filters.subscribedAfter} onChange={event => filter('subscribedAfter', event.target.value)}/></label>
      <label>Subscribed before<input type="date" value={filters.subscribedBefore} onChange={event => filter('subscribedBefore', event.target.value)}/></label>
      <label>Last upload after<input type="date" value={filters.uploadedAfter} onChange={event => filter('uploadedAfter', event.target.value)}/></label>
      <label>Last upload before<input type="date" value={filters.uploadedBefore} onChange={event => filter('uploadedBefore', event.target.value)}/></label>
      <label>Recommendation<select value={filters.recommendation} onChange={event => filter('recommendation', event.target.value)}><option value="">All recommendations</option>{recommendations.map(value => <option key={value}>{value}</option>)}</select></label>
      <Button variant="ghost" onClick={() => { setFilters(defaults); setPage(0) }}>Clear filters</Button>
    </div>}
    {selected.size > 0 && <div className="selection spread">
      <span><strong>{selected.size.toLocaleString()} selected</strong> <button className="text-link" onClick={() => setSelected(new Set())}>Clear</button></span>
      <Button variant="default" onClick={review}>Review selection <ChevronRight size={15}/></Button>
    </div>}
    {!results.length ? <Empty title={channels.length ? 'No channels match' : 'Your library is empty'}>
      <p>{channels.length ? 'Change the filters to see more channels.' : 'Sync your account to load your YouTube subscriptions.'}</p>
      {enabled > 0 && <Button onClick={() => setFilters(defaults)}>Reset filters</Button>}
    </Empty> : view === 'list' ? <div className="table-scroll"><table>
      <thead><tr><th className="checkbox"><input type="checkbox" aria-label="Select all filtered channels" checked={all} ref={node => { if (node) node.indeterminate = !all && results.some(row => selected.has(row.id)) }} onChange={selectFiltered}/></th>
        {activeColumns.map(([key, label]) => <th key={key} aria-sort={sort === key ? (desc ? 'descending' : 'ascending') : 'none'}><button onClick={() => order(key)}>{label} {sort === key && (desc ? <ArrowDown size={12}/> : <ArrowUp size={12}/>)}</button></th>)}
        <th><span className="sr-only">YouTube link</span></th></tr></thead>
      <tbody>{pageRows.map(row => <tr key={row.id} data-selected={selected.has(row.id)}>
        <td className="checkbox"><input type="checkbox" aria-label={`Select ${row.name}`} checked={selected.has(row.id)} onChange={() => toggle(row.id)}/></td>
        {activeColumns.map(([key]) => <td key={key}>{cell(row, key)}</td>)}
        <td><a className="external" href={row.url} target="_blank" rel="noreferrer" aria-label={`Open ${row.name} on YouTube`}><ExternalLink size={15}/></a></td>
      </tr>)}</tbody>
    </table></div> : <div className="channel-grid">
      {pageRows.map(row => <article key={row.id} data-selected={selected.has(row.id)}>
        <div className="spread"><Avatar name={row.name} image={row.image}/><input type="checkbox" aria-label={`Select ${row.name}`} checked={selected.has(row.id)} onChange={() => toggle(row.id)}/></div>
        <button className="text-link channel-title" onClick={() => details(row)}>{row.name}</button>
        <p>{row.description || 'No channel description'}</p>
        <dl className="detail-stats">
          <div><dt>Last public upload (YouTube)</dt><dd>{date(row.uploaded)}</dd></div>
          <div><dt>Last watched (from import)</dt><dd>{row.watched ? date(row.watched) : 'Unknown'}</dd></div>
        </dl>
        <div className="spread"><Badge value={cleanup ? row.recommendation : row.activity}/><small>{row.subscribers === null ? '—' : compact.format(row.subscribers)} subscribers</small></div>
      </article>)}
    </div>}
    {results.length > 0 && <footer className="table-footer spread">
      <span>{activePage * size + 1}–{Math.min((activePage + 1) * size, results.length)} of {results.length} channels</span>
      <div><select aria-label="Rows per page" value={size} onChange={event => { setSize(Number(event.target.value)); setPage(0) }}>{[10, 25, 50].map(value => <option key={value} value={value}>{value} / page</option>)}</select>
        <Button icon aria-label="Previous page" disabled={activePage === 0} onClick={() => setPage(activePage - 1)}><ChevronLeft size={16}/></Button>
        <Button icon aria-label="Next page" disabled={activePage + 1 === pageCount} onClick={() => setPage(activePage + 1)}><ChevronRight size={16}/></Button></div>
    </footer>}
  </section>
}
