import { useCallback, useEffect, useState } from 'react'
import { Archive, Check, ChevronDown, ChevronRight, CircleHelp, FlaskConical, History, House, LayoutList, Menu, Moon, PanelLeftClose, PanelLeftOpen, RefreshCw, Settings2, Sparkles, Sun, Tags, Trash2, X } from 'lucide-react'
import { Analytics, Metrics } from './analytics'
import { Channels } from './channels'
import { Categories, HistoryList, JobDetails, Settings, type Confirm } from './manage'
import { api, date, defaults, number, stored, type Channel, type Dashboard, type Filters, type Job, type Preview, type Session } from './model'
import { Avatar, Badge, Button, Dialog, Empty, cn } from './ui'

const routes = [
  ['Overview', House], ['All Subscriptions', LayoutList], ['Categories', Tags],
  ['Cleanup Recommendations', Sparkles], ['Unsubscribe History', History], ['Backups', Archive], ['Settings', Settings2],
] as const
type Page = typeof routes[number][0]
const subtitles: Record<Page, string> = {
  Overview: 'A clear view of the channels you follow on YouTube.',
  'All Subscriptions': 'Find, filter, and organize the channels in your library.',
  Categories: 'Organize your subscriptions by topic.',
  'Cleanup Recommendations': 'Review suggestions based on channel activity and your preferences.',
  'Unsubscribe History': 'Review past operations and recover from partial failures.',
  Backups: 'Download removal snapshots or re-subscribe to selected channels.',
  Settings: 'Manage your local app, account, and recommendation preferences.',
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [data, setData] = useState<Dashboard | null>(null)
  const [page, setPage] = useState<Page>('Overview')
  const [theme, setTheme] = useState(() => stored('yt.theme', 'light'))
  const [collapsed, setCollapsed] = useState(() => stored('yt.collapsed', false))
  const [mobile, setMobile] = useState(false)
  const [accountMenu, setAccountMenu] = useState(false)
  const [filters, setFilters] = useState<Filters>(() => ({ ...defaults, ...stored('yt.filters', defaults) }))
  const [selected, setSelected] = useState(new Set<string>())
  const [channel, setChannel] = useState<Channel | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [previewNonce, setPreviewNonce] = useState('')
  const [job, setJob] = useState<Job | null>(null)
  const [confirmation, setConfirmation] = useState<Confirm | null>(null)
  const [busy, setBusy] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [toast, setToast] = useState<{ text: string; error: boolean } | null>(null)
  const [error, setError] = useState('')
  const notify = useCallback((text: string, error = false) => setToast({ text, error }), [])
  const showError = useCallback((failure: unknown) => notify(failure instanceof Error ? failure.message : 'Something went wrong.', true), [notify])
  const account = session?.accounts.find(row => row.id === session.account)

  const load = useCallback(async () => {
    const result = await api<Dashboard>('/dashboard')
    setData(result)
    setSelected(previous => {
      const active = new Set(result.subscriptions.map(row => row.id))
      return new Set([...previous].filter(id => active.has(id)))
    })
    return result
  }, [])
  const boot = useCallback(async () => {
    setError('')
    try {
      const result = await api<Session>('/session')
      setSession(result)
      if (result.account) await load()
      else setData(null)
      if (new URLSearchParams(location.search).has('oauth')) {
        notify('Google sign-in was cancelled.', true)
        history.replaceState(null, '', '/')
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not load the dashboard.')
    }
  }, [load, notify])

  useEffect(() => { void boot() }, [boot])
  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem('yt.theme', JSON.stringify(theme)) }, [theme])
  useEffect(() => { localStorage.setItem('yt.collapsed', JSON.stringify(collapsed)) }, [collapsed])
  useEffect(() => { localStorage.setItem('yt.filters', JSON.stringify(filters)) }, [filters])
  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => setToast(null), 5500)
    return () => window.clearTimeout(timer)
  }, [toast])

  const jobId = job?.id
  const jobStatus = job?.status
  useEffect(() => {
    if (!jobId || !jobStatus || !['running', 'cancelling'].includes(jobStatus)) return
    let stopped = false
    let timer: number
    async function poll() {
      try {
        const next = await api<Job>('/jobs/' + jobId)
        if (stopped) return
        setJob(next)
        if (['running', 'cancelling'].includes(next.status)) timer = window.setTimeout(poll, 750)
        else {
          await load()
          notify(next.status === 'finished' ? 'Operation complete' : `Operation ${next.status}. Review the results.`)
        }
      } catch (failure) {
        if (!stopped) {
          showError(failure)
          timer = window.setTimeout(poll, 2500)
        }
      }
    }
    timer = window.setTimeout(poll, 500)
    return () => { stopped = true; window.clearTimeout(timer) }
  }, [jobId, jobStatus, load, notify, showError])

  function nav(target: Page) {
    setPage(target)
    setMobile(false)
  }

  function browse(category: string) {
    setFilters({ ...defaults, category })
    nav('All Subscriptions')
  }

  async function perform(action: () => Promise<unknown>, message: string) {
    setBusy(true)
    try {
      await action()
      await load()
      notify(message)
      return true
    } catch (failure) {
      showError(failure)
      return false
    } finally {
      setBusy(false)
    }
  }

  async function refresh(full = false) {
    if (syncing) return
    setSyncing(true)
    try {
      await api('/sync?full=' + full, 'POST')
      await boot()
      notify('Subscriptions synced')
    } catch (failure) { showError(failure) }
    finally { setSyncing(false) }
  }

  async function changeSession(path: string, body?: unknown) {
    setBusy(true)
    try {
      await api(path, 'POST', body)
      setSelected(new Set())
      setChannel(null)
      setPreview(null)
      setJob(null)
      setData(null)
      setAccountMenu(false)
      nav('Overview')
      await boot()
    } catch (failure) { showError(failure) }
    finally { setBusy(false) }
  }

  async function prepare() {
    try {
      setPreview(await api<Preview>('/cleanup/preview', 'POST', { ids: [...selected] }))
      setPreviewNonce(crypto.randomUUID())
    } catch (failure) { showError(failure) }
  }

  async function confirmRemoval() {
    if (!preview?.items.length || busy) return
    setBusy(true)
    try {
      setJob(await api<Job>('/cleanup', 'POST', { ids: preview.items.map(item => item.id), nonce: previewNonce, confirmation: 'UNSUBSCRIBE' }))
      setPreview(null)
      setSelected(new Set())
    } catch (failure) { showError(failure) }
    finally { setBusy(false) }
  }

  function recover(ids: string[], mode: 'RESUBSCRIBE' | 'RETRY') {
    if (!job) return
    const restore = mode === 'RESUBSCRIBE' || job.kind === 'restore'
    const nonce = crypto.randomUUID()
    setConfirmation({
      title: restore ? 'Confirm re-subscribe' : 'Confirm unsubscribe retry',
      description: restore
        ? `Re-subscribe to ${ids.length} channels? YouTube assigns new subscription dates and may reset notification preferences. Allow up to ${ids.length * 51} units before retries.`
        : `Retry removal for ${ids.length} channels? The app saves a new backup. Estimated quota is ${ids.length * 50} units before retries.`,
      label: restore ? 'Confirm re-subscribe' : 'Confirm retry',
      action: async () => { setJob(await api<Job>(`/jobs/${job.id}/recover`, 'POST', { ids, nonce, confirmation: mode })) },
    })
  }

  const jobDialog = job && !confirmation ? <JobDetails key={job.id} job={job}
    onClose={() => { setJob(null); void load().catch(showError) }}
    cancel={() => { api<Job>(`/jobs/${job.id}/cancel`, 'POST').then(setJob).catch(showError) }}
    recover={recover}/> : null
  const currentChannel = data?.subscriptions.find(row => row.id === channel?.id)
  const toastNode = toast && <div className={cn('toast', toast.error && 'toast-error')} role={toast.error ? 'alert' : 'status'}>
    {toast.error ? <CircleHelp size={18}/> : <Check size={18}/>}<span>{toast.text}</span><Button icon variant="ghost" aria-label="Dismiss message" onClick={() => setToast(null)}><X size={16}/></Button>
  </div>

  if (session && !session.account) return <div className="sign-in"><section className="panel">
    <img className="brand-mark" src="/sidknows.svg" alt=""/><h1>YTThing</h1><small className="brand-credit">Powered by SidKnows</small><p>Connect your YouTube account to organize and review your subscriptions locally.</p>
    <a className="button primary" href="/api/oauth/start">{session.demo ? 'Open demo' : 'Connect Google account'}<ChevronRight size={17}/></a>
  </section>{toastNode}</div>

  return <div className={cn('shell', collapsed && 'collapsed')}>
    {mobile && <button className="scrim" aria-label="Close navigation" onClick={() => setMobile(false)}/>}
    <aside className={cn('sidebar', mobile && 'mobile-open')}>
      <div className="brand"><img className="brand-mark" src="/sidknows.svg" alt=""/><div className="brand-copy"><strong>YTThing</strong><small>Powered by SidKnows</small></div></div>
      <nav aria-label="Main navigation">
        <p className="nav-caption">Workspace</p>
        {routes.map(([label, Icon], index) => <div key={label}>{index === 6 && <div className="nav-rule"/>}
          <button aria-current={page === label ? 'page' : undefined} title={label} onClick={() => nav(label)}><Icon size={18}/><span>{label}</span></button>
        </div>)}
      </nav>
      <div className="sidebar-bottom">
        <button className="sidebar-action" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} title="Switch theme">{theme === 'dark' ? <Sun size={18}/> : <Moon size={18}/>}<span>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span></button>
        <button className="sidebar-action collapse-action" onClick={() => setCollapsed(!collapsed)} title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>{collapsed ? <PanelLeftOpen size={18}/> : <PanelLeftClose size={18}/>}<span>Collapse sidebar</span></button>
      </div>
    </aside>
    <div className="workspace">
      <header className="topbar spread"><div className="breadcrumb">
        <Button icon variant="ghost" className="mobile-toggle" aria-label="Open navigation" onClick={() => setMobile(true)}><Menu size={20}/></Button>
        <span>Workspace</span><ChevronRight size={14}/><strong>{page}</strong></div>
        <div className="top-actions">
          {session?.demo && <span className="demo-chip"><FlaskConical size={13}/> Demo mode</span>}
          {account && <div className="account-control"><Button aria-expanded={accountMenu} onClick={() => setAccountMenu(!accountMenu)}>
            <Avatar name={account.name}/><span>{account.name}</span><ChevronDown size={14}/>
          </Button>{accountMenu && <div className="popover account-menu">
            {session?.accounts.map(row => <button key={row.id} onClick={() => row.id === account.id ? setAccountMenu(false) : void changeSession('/session/switch', { account: row.id })}>{row.name}{row.id === account.id && <Check size={15}/>}</button>)}
            {!session?.demo && <a href="/api/oauth/start">Connect another account</a>}
            <button onClick={() => void changeSession('/session/logout')}>Sign out</button>
          </div>}</div>}
        </div>
      </header>
      <main id="content">
        <div className="page-head spread"><div><h1>{page}</h1><p>{subtitles[page]}</p></div>
          {account && <div className="page-actions">{account.synced && <small>Synced {date(account.synced)}</small>}
            <Button variant="default" disabled={syncing || busy} onClick={() => void refresh()}><RefreshCw size={16} className={syncing ? 'spin' : undefined}/>{syncing ? 'Syncing…' : 'Sync subscriptions'}</Button>
          </div>}
        </div>
        {error ? <section className="panel"><Empty title={error}><Button onClick={() => void boot()}>Try again</Button></Empty></section>
          : !data ? <div className="skeleton" aria-label="Loading dashboard" role="status"><div/><div/><div/></div> : <>
          <div className={page === 'Overview' ? 'overview-layout' : undefined}>
          {page === 'Overview' && <><Metrics data={data} selected={selected.size}/><Analytics data={data}/></>}
          {(page === 'Overview' || page === 'All Subscriptions' || page === 'Cleanup Recommendations') && <>
            {page === 'Cleanup Recommendations' && <div className="panel recommendation-head">
              <Sparkles size={20}/><div><strong>Review suggestions before taking action</strong><p>Inactivity threshold is {data.preferences.months} months. Open any channel to see why it was classified.</p></div>
              <Button onClick={() => nav('Settings')}>Preferences</Button>
            </div>}
            <Channels key={page} channels={data.subscriptions}
              categories={data.categories} filters={filters} setFilters={setFilters} selected={selected} setSelected={setSelected}
              details={setChannel} review={() => void prepare()} overview={page === 'Overview'} cleanup={page === 'Cleanup Recommendations'} onBrowse={() => nav('All Subscriptions')}/>
          </>}
          </div>
          {page === 'Categories' && <Categories data={data} perform={perform} confirm={setConfirmation} browse={browse}/>}
          {(page === 'Backups' || page === 'Unsubscribe History') && <HistoryList data={data} backups={page === 'Backups'}
            open={id => { api<Job>('/jobs/' + id).then(setJob).catch(showError) }}/>}
          {page === 'Settings' && <Settings key={session?.account} reload={load} data={data} perform={perform} demo={!!session?.demo}
            logout={() => void changeSession('/session/logout')} refresh={() => void refresh(true)} revoke={() => setConfirmation({
              title: 'Revoke Google access?', description: 'This revokes the Google grant and deletes this account’s cached subscriptions, imported watch history, preferences, operations, and backups from this app.',
              label: 'Revoke access', action: () => changeSession('/session/revoke', { confirmation: 'REVOKE' }),
            })}/>}
        </>}
      </main>
    </div>
    {currentChannel && data && <Dialog title="Channel details" onClose={() => setChannel(null)}>
      <div className="dialog-body stack"><div className="detail-title"><Avatar name={currentChannel.name} image={currentChannel.image}/><div>
        <h3>{currentChannel.name}</h3><a className="text-link" href={currentChannel.url} target="_blank" rel="noreferrer">Open on YouTube <ChevronRight size={13}/></a>
      </div></div>
      {currentChannel.description && <p>{currentChannel.description}</p>}
      <dl className="detail-stats"><div><dt>Channel ID</dt><dd>{currentChannel.channel}</dd></div><div><dt>Subscribers</dt><dd>{currentChannel.subscribers === null ? '—' : number.format(currentChannel.subscribers)}</dd></div><div><dt>Total videos</dt><dd>{currentChannel.videos ?? '—'}</dd></div><div><dt>Last public upload (YouTube)</dt><dd>{date(currentChannel.uploaded)}</dd></div><div><dt>Last watched (from import)</dt><dd>{currentChannel.watched ? date(currentChannel.watched) : 'Unknown'}</dd></div><div><dt>Subscribed</dt><dd>{date(currentChannel.subscribed)}</dd></div><div><dt>Activity</dt><dd><Badge value={currentChannel.activity}/></dd></div></dl>
      <label>Category override<select value={currentChannel.override ?? ''} disabled={busy} onChange={event => void perform(
        () => api('/subscriptions/' + currentChannel.id, 'PATCH', { category: event.target.value || null }), 'Category updated')}>
        <option value="">Automatic · {currentChannel.suggestion ?? 'Uncategorized'}</option>{data.categories.map(category => <option key={category}>{category}</option>)}
      </select></label>
      <div className="stack"><Badge value={currentChannel.recommendation}/>{currentChannel.reasons.map(reason => <p key={reason}>{reason}</p>)}</div>
      </div>
    </Dialog>}
    {preview && <Dialog title="Review unsubscribe selection" onClose={() => { if (!busy) setPreview(null) }}>
      <div className="dialog-body stack">{toast?.error && <p role="alert" className="dialog-error">{toast.text}</p>}<p>{preview.demo ? 'Demo cleanup changes your local sample library only.' : 'Confirm to remove these subscriptions from YouTube. A backup will be saved before any request is sent.'}</p>
        <div className="spread"><strong>{preview.items.length} channels</strong><span className="muted">{number.format(preview.estimated_units)} estimated units</span></div>
        <p className="muted">{number.format(preview.quota.remaining)} units available. Retries may increase usage.{preview.demo && ' Demo calls use no Google quota.'}</p>
        <div className="review-list">{preview.items.map(item => <div key={item.id} className="spread"><div><Avatar name={item.name} image={item.image}/><strong>{item.name}</strong></div>
          <Button icon variant="ghost" disabled={busy} aria-label={`Remove ${item.name} from selection`} onClick={() => {
            const next = new Set(selected); next.delete(item.id); setSelected(next)
            setPreview({ ...preview, items: preview.items.filter(row => row.id !== item.id), estimated_units: preview.estimated_units - 50 })
          }}><X size={16}/></Button></div>)}</div>
        <div className="dialog-actions"><Button disabled={busy} onClick={() => { setPreview(null); notify('Dry run complete. No subscriptions changed.') }}>Finish dry run</Button>
          <Button variant="destructive" disabled={busy || !preview.items.length} onClick={() => void confirmRemoval()}><Trash2 size={16}/> Confirm unsubscribe</Button>
        </div>
      </div>
    </Dialog>}
    {jobDialog}
    {confirmation && <Dialog title={confirmation.title} onClose={() => { if (!busy) setConfirmation(null) }}>
      <div className="dialog-body stack"><p>{confirmation.description}</p><div className="dialog-actions">
        <Button disabled={busy} onClick={() => setConfirmation(null)}>Cancel</Button>
        <Button variant="destructive" disabled={busy} onClick={async () => {
          setBusy(true)
          try { await confirmation.action(); setConfirmation(null) }
          catch (failure) { showError(failure) }
          finally { setBusy(false) }
        }}>{confirmation.label}</Button>
      </div></div>
    </Dialog>}
    {toastNode}
  </div>
}
