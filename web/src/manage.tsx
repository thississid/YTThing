import { useState } from 'react'
import { Download, ExternalLink, Pencil, Plus, Trash2 } from 'lucide-react'
import { api, date, defaultCategoryCount, type Dashboard, type Job, type Preferences, type WatchImport } from './model'
import { Badge, Button, Dialog, Empty } from './ui'

export type Confirm = { title: string; description: string; label: string; action: () => Promise<void> }

export function Categories({ data, perform, confirm, browse }: {
  data: Dashboard; perform: (action: () => Promise<unknown>, message: string) => Promise<boolean>;
  confirm: (value: Confirm) => void; browse: (category: string) => void;
}) {
  const [editing, setEditing] = useState<string | null>(null)
  const [name, setName] = useState('')
  return <><section className="panel">
    <div className="panel-head spread"><div><h2>Channel categories</h2><p>Assign categories from any channel’s details.</p></div>
      <Button variant="default" onClick={() => { setName(''); setEditing('') }}><Plus size={16}/> New category</Button></div>
    <div className="category-list">{data.categories.map((category, index) => <div key={category} className="spread">
      <button className="text-link" onClick={() => browse(category)}>{category}</button>
      <div><span className="muted">{data.subscriptions.filter(row => row.category === category).length} channels</span>
        {index >= defaultCategoryCount && <>
          <Button icon variant="ghost" aria-label={`Rename ${category}`} onClick={() => { setName(category); setEditing(category) }}><Pencil size={15}/></Button>
          <Button icon variant="ghost" aria-label={`Delete ${category}`} onClick={() => confirm({
            title: 'Delete category?', description: `Channels assigned to “${category}” will return to their automatic category.`,
            label: 'Delete category', action: async () => { await perform(() => api('/categories/' + encodeURIComponent(category), 'DELETE'), 'Category deleted') },
          })}><Trash2 size={15}/></Button>
        </>}
      </div>
    </div>)}</div>
  </section>{editing !== null && <Dialog title={editing ? 'Rename category' : 'New category'} onClose={() => setEditing(null)}>
    <form className="dialog-body stack" onSubmit={async event => {
      event.preventDefault()
      if (await perform(() => api(editing ? '/categories/' + encodeURIComponent(editing) : '/categories', editing ? 'PUT' : 'POST', { name }), 'Category saved')) setEditing(null)
    }}>
      <label>Category name<input required autoFocus maxLength={60} value={name} onChange={event => setName(event.target.value)}/></label>
      <div className="dialog-actions"><Button onClick={() => setEditing(null)}>Cancel</Button><Button variant="default" type="submit">Save category</Button></div>
    </form>
  </Dialog>}</>
}

function WatchHistoryImport({ reload }: { reload: () => Promise<unknown> }) {
  const [file, setFile] = useState<File>()
  const [summary, setSummary] = useState<WatchImport>()
  const [error, setError] = useState('')
  const [importing, setImporting] = useState(false)

  return <section className="panel">
    <div className="panel-head"><h2>Import watch history</h2>
      <p>Choose a Google Takeout ZIP containing YouTube watch-history JSON. Processing stays on this device.</p></div>
    <form className="settings-body stack" onSubmit={async event => {
      event.preventDefault()
      if (!file || importing) return
      setImporting(true)
      setSummary(undefined)
      setError('')
      try {
        setSummary(await api<WatchImport>('/watch-history/import', 'POST', file))
        await reload()
      } catch (failure) {
        setError(failure instanceof Error ? failure.message : 'Could not import watch history.')
      } finally {
        setImporting(false)
      }
    }}>
      <label>Takeout ZIP<input type="file" accept=".zip,application/zip" required disabled={importing}
        onChange={event => { setFile(event.currentTarget.files?.[0]); setError(''); setSummary(undefined) }}/></label>
      <Button type="submit" variant="default" disabled={!file || importing}>{importing ? 'Importing…' : 'Import watch history'}</Button>
      {error && <p role="alert">{error}</p>}
      {summary && <div role="status">
        <strong>{summary.new.toLocaleString()} new · {summary.duplicate.toLocaleString()} duplicate · {summary.unmatched.toLocaleString()} unmatched</strong>
        <p>Unmatched watches lack a reliable match to a current subscription.</p>
        {summary.skipped > 0 && <p>{summary.skipped.toLocaleString()} skipped without a valid video ID or watch timestamp.</p>}
      </div>}
    </form>
  </section>
}

export function Settings({ data, perform, demo, logout, revoke, refresh, reload }: {
  data: Dashboard; perform: (action: () => Promise<unknown>, message: string) => Promise<boolean>;
  demo: boolean; logout: () => void; revoke: () => void; refresh: () => void; reload: () => Promise<unknown>;
}) {
  const [prefs, setPrefs] = useState<Preferences>(data.preferences)
  function update(category: string, value: string) {
    setPrefs(previous => ({
      ...previous,
      keep: [...previous.keep.filter(key => key !== category), ...(value === 'Keep' ? [category] : [])],
      review: [...previous.review.filter(key => key !== category), ...(value === 'Review' ? [category] : [])],
    }))
  }
  return <div className="settings-grid"><section className="panel">
    <div className="panel-head"><h2>Recommendation preferences</h2><p>Preferences affect suggestions. Cleanup always requires confirmation.</p></div>
    <form className="settings-body stack" onSubmit={event => {
      event.preventDefault()
      void perform(() => api('/preferences', 'PUT', prefs), 'Preferences saved')
    }}>
      <label>Inactivity threshold<select value={prefs.months} onChange={event => setPrefs({ ...prefs, months: Number(event.target.value) })}>{[3, 6, 12, 24].map(months => <option key={months} value={months}>{months} months</option>)}</select></label>
      <div className="preference-list">{data.categories.map(category => <label key={category}><span>{category}</span><select aria-label={category} value={prefs.keep.includes(category) ? 'Keep' : prefs.review.includes(category) ? 'Review' : 'No preference'} onChange={event => update(category, event.target.value)}><option>No preference</option><option>Keep</option><option>Review</option></select></label>)}</div>
      <Button type="submit" variant="default">Save preferences</Button>
    </form>
  </section><div className="stack"><WatchHistoryImport reload={reload}/><section className="panel">
    <div className="panel-head"><h2>Sync and quota</h2><p>Quota resets at midnight Pacific time.</p></div>
    <div className="settings-body stack"><span>{data.quota.remaining.toLocaleString()} of {data.quota.limit.toLocaleString()} estimated units remaining</span>
      <Button onClick={refresh}>Refresh all channel metadata</Button></div>
  </section><section className="panel">
    <div className="panel-head"><h2>Account and data</h2><p>{demo ? 'Demo activity stays in the demo database.' : 'Authorized data is stored locally. OAuth credentials use your system Keychain.'}</p></div>
    <div className="settings-body stack"><Button onClick={logout}>Sign out</Button>{!demo && <Button variant="destructive" onClick={revoke}>Revoke access and delete local data</Button>}
      <a className="text-link" href="https://www.youtube.com/t/terms" target="_blank" rel="noreferrer">YouTube Terms of Service <ExternalLink size={13}/></a>
      <a className="text-link" href="https://policies.google.com/privacy" target="_blank" rel="noreferrer">Google Privacy Policy <ExternalLink size={13}/></a>
    </div>
  </section></div></div>
}

export function HistoryList({ data, backups, open }: { data: Dashboard; backups: boolean; open: (id: string) => void }) {
  const history = backups ? data.history.filter(job => job.kind === 'remove') : data.history
  return <section className="panel">
    <div className="panel-head"><h2>{backups ? 'Removal backups' : 'Operations'}</h2><p>{backups ? 'Export or review snapshots saved before removal.' : 'Track removals, skipped items, and recovery attempts.'}</p></div>
    {!history.length ? <Empty title={backups ? 'No backups yet' : 'No cleanup operations yet'}><p>Confirmed cleanup operations will appear here.</p></Empty> : <div className="table-scroll"><table>
      <thead><tr><th>Date</th><th>Operation</th><th>Channels</th><th>Removed</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
      <tbody>{history.map(job => <tr key={job.id}><td>{date(job.created)}</td><td>{job.kind === 'remove' ? 'Unsubscribe' : 'Re-subscribe'}</td><td>{job.total}</td><td>{job.removed}</td><td><Badge value={job.status}/></td><td><div className="row-actions">
        <Button onClick={() => open(job.id)}>View details</Button>
        {backups && <a className="button outline icon" title="Download JSON" aria-label="Download JSON" href={`/api/jobs/${job.id}/export?format=json`}><Download size={15}/></a>}
      </div></td></tr>)}</tbody>
    </table></div>}
  </section>
}

export function JobDetails({ job, onClose, cancel, recover }: {
  job: Job; onClose: () => void; cancel: () => void; recover: (ids: string[], mode: 'RESUBSCRIBE' | 'RETRY') => void;
}) {
  const inProgress = ['running', 'cancelling'].includes(job.status)
  const done = job.items.filter(item => !['pending', 'running'].includes(item.status)).length
  const successful = job.items.filter(item => ['removed', 'restored'].includes(item.status)).length
  const failed = job.items.filter(item => item.status === 'failed').length
  const retry = job.items.filter(item => ['failed', 'interrupted', 'cancelled', 'quota'].includes(item.status))
  const restore = job.kind === 'remove' ? job.items.filter(item => ['removed', 'already_absent', 'interrupted'].includes(item.status)) : []
  const [excluded, setExcluded] = useState<Set<string>>(new Set())
  const chosen = (items: Job['items']) => items.filter(item => !excluded.has(item.id)).map(item => item.id)
  return <Dialog title={job.kind === 'remove' ? 'Unsubscribe operation' : 'Re-subscribe operation'} onClose={onClose}>
    <div className="dialog-body stack">
      <div className="spread"><Badge value={job.status}/><strong>{done} / {job.items.length} processed</strong></div>
      <progress aria-label="Operation progress" value={done} max={job.items.length}/>
      <div className="muted" role="status">{successful} succeeded · {failed} failed · {done - successful - failed} other</div>
      <div className="review-list">{job.items.map(item => <div key={item.id} className="spread">
        <div>{!inProgress && [...retry, ...restore].some(row => row.id === item.id) && <input type="checkbox" checked={!excluded.has(item.id)} aria-label={`Include ${item.name} in recovery`} onChange={event => {
          const next = new Set(excluded)
          if (event.target.checked) next.delete(item.id)
          else next.add(item.id)
          setExcluded(next)
        }}/> }<span><strong>{item.name}</strong>{item.error && <small>{item.error}</small>}</span></div>
        <Badge value={item.status}/>
      </div>)}</div>
      <div className="dialog-actions">
        <a className="button outline" href={`/api/jobs/${job.id}/export?format=csv`}>CSV</a>
        <a className="button outline" href={`/api/jobs/${job.id}/export?format=json`}>JSON</a>
        {inProgress ? <Button variant="destructive" disabled={job.status === 'cancelling'} onClick={cancel}>Cancel pending</Button> : <>
          {retry.length > 0 && <Button disabled={!chosen(retry).length} onClick={() => recover(chosen(retry), 'RETRY')}>Retry selected</Button>}
          {restore.length > 0 && <Button variant="default" disabled={!chosen(restore).length} onClick={() => recover(chosen(restore), 'RESUBSCRIBE')}>Re-subscribe selected</Button>}
        </>}
      </div>
    </div>
  </Dialog>
}
