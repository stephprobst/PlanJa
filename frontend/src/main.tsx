import { useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ReactFlowProvider, useReactFlow } from '@xyflow/react'
import { AlertTriangle } from 'lucide-react'
import { Drawer, drawerWidth, StatusDrawer, statusWidth, useStatusVisible } from './cards'
import { exportHtml, exportMap, type ExportFormat, type Standalone } from './export'
import { HistoryPicker } from './history'
import { useProject } from './live'
import { MapView } from './map'
import { filterGroups, matches, place, settingsFor, type Layout, type Plan, type Settings } from './plan'
import { startSession } from './session'
import { Toolbar } from './toolbar'
import '@xyflow/react/dist/style.css'
import './style.css'

const embedded = document.getElementById('planja-data')
const standalone: Standalone | undefined = embedded?.textContent ? JSON.parse(embedded.textContent) : undefined

function Project({ plan, live }: { plan: Plan; live: ReturnType<typeof useProject> }) {
  const flow = useReactFlow()
  const key = 'planja:' + plan.project
  const [saved, setSettings] = useState(() => standalone?.settings ?? settingsFor(key))
  const [selection, select] = useState<string>()
  const [busy, setBusy] = useState(false)
  const { setPositions, failure, save, timeline, undo } = live
  const { current, version, error, loading } = timeline
  const positions = version?.positions ?? live.positions
  const readOnly = standalone ? 'copy' : current ? 'commit' : false
  const unavailable = loading || !!error
  const emptyStatus = current
    ? 'This commit has no project notes.'
    : 'Save your meeting notes in `status.md` beside `project.yaml`. They will appear here.'
  const { config, cards } = plan

  function change(patch: Partial<Settings>) {
    setSettings((previous) => ({ ...previous, ...patch }))
  }

  // Keep the user's choices when a value is missing from an older plan.
  const filters = useMemo(() => {
    const active: Settings['filters'] = {}
    for (const { key, options } of filterGroups(plan)) {
      const kept = saved.filters[key]?.filter((v) => options.some((o) => o.value === v))
      if (kept?.length) active[key] = kept
    }
    return active
  }, [plan, saved.filters])
  const settings = { ...saved, filters }

  useEffect(() => {
    document.title = plan.name + ' · PlanJa'
    document.documentElement.dataset.theme = saved.theme
    if (standalone) return
    try {
      localStorage.setItem(key, JSON.stringify(saved))
    } catch {
      /* Private browsing */
    }
  }, [key, saved, plan.name])

  useEffect(() => {
    const escape = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.key !== 'Escape') return
      if (selection) select(undefined)
      else if (saved.statusOpen) change({ statusOpen: false })
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [selection, saved.statusOpen])

  const visible = useMemo(
    () =>
      new Set(cards.filter((c) => !settings.hide || matches(c, config, settings.filters)).map((c) => c.id)),
    [cards, config, settings.hide, settings.filters],
  )
  const selected = cards.find((c) => selection?.toLowerCase() === c.id.toLowerCase() && visible.has(c.id))

  const both = !!selected && !!settings.statusOpen
  const statusOpen = useStatusVisible(!!settings.statusOpen, both)
  function toggleStatus() {
    if (!statusOpen && !statusWidth(settings.statusWidth, true)) select(undefined)
    change({ statusOpen: !statusOpen })
  }

  function visit(id: string) {
    if (!visible.has(id)) {
      if (!confirm('Clear filters to show this deliverable?')) return
      change({ filters: {} })
    }
    const [x, y] = positions[id]
    select(id)
    const left = settings.statusOpen ? statusWidth(settings.statusWidth, true) : 0
    const width = innerWidth - left - drawerWidth(settings.drawerWidth, !!left)
    const zoom = Math.max(0.01, Math.min(1.25, width / (config.card.width + 80)))
    flow.setViewport({
      x: width / 2 - (x + config.card.width / 2) * zoom,
      y: document.querySelector('main')!.clientHeight / 2 - (y + config.card.height / 2) * zoom,
      zoom,
    }, { duration: 250 })
  }

  function drag(id: string, x: number, y: number, done: boolean) {
    if (readOnly) return
    setPositions((prev) => ({ ...prev, [id]: [x, y] }))
    if (done) save({ [id]: [x, y] })
  }

  function reset() {
    if (readOnly) return
    if (
      !confirm(
        'Replace all card positions, including hidden cards, and remove unused positions? Annotations stay in place.',
      )
    )
      return
    arrange(place(plan, true), positions)
  }

  function arrange(layout: Layout, previous?: Layout) {
    setPositions(layout)
    save(layout, { reset: true, previous })
    requestAnimationFrame(() => flow.fitView({ padding: 0.1, maxZoom: 1.15 }))
  }

  async function download(format: ExportFormat, includeStatus: boolean) {
    const name = current ? plan.name + '-' + current.hash.slice(-7) : plan.name
    setBusy(true)
    try {
      if (format === 'html') await exportHtml({ ...plan, name }, positions, visible, settings, includeStatus)
      else await exportMap(flow.getNodes(), name)
    } catch {
      alert(
        format === 'html'
          ? 'Could not create the HTML file. Check that PlanJa is running and reload the map.'
          : 'Could not export this map. Try hiding some cards or using a smaller layout.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Toolbar
        {...{ plan, settings, change, visible, visit, busy, timeline, toggleStatus, statusOpen, unavailable }}
        download={standalone ? undefined : download}
      />
      <main inert={unavailable} aria-busy={loading}>
        {settings.statusOpen && (
          <StatusDrawer
            markdown={plan.statusMarkdown?.trim() ? plan.statusMarkdown : emptyStatus}
            width={settings.statusWidth}
            resize={(statusWidth) => change({ statusWidth })}
            close={() => change({ statusOpen: false })}
            both={both}
          />
        )}
        <div className="relative min-w-0 flex-1 h-full">
          <MapView
            {...{ plan, positions, visible, settings, change, select, visit, drag, reset, readOnly }}
            selected={selected?.id}
            beginDrag={live.beginDrag}
            holdUpdates={live.holdUpdates}
            layoutVersion={live.layoutVersion}
            saveAnnotations={(annotations, previous) => save({}, { annotations, previous })}
            undo={undo && (Array.isArray(undo)
              ? { title: 'Restore deleted annotation', run: () => save({}, { annotations: undo }) }
              : { title: 'Undo auto layout', run: () => arrange(undo) })}
            disabled={!plan.layoutValid || !!failure}
          />
        </div>
        {selected && (
          <Drawer
            both={both}
            card={selected}
            plan={plan}
            close={() => select(undefined)}
            visit={visit}
            width={settings.drawerWidth}
            resize={(drawerWidth) => change({ drawerWidth })}
          />
        )}
      </main>
      {unavailable && <div className="historical-message" role="status">{error || 'Opening commit…'}</div>}
    </>
  )
}

function App() {
  const live = useProject(standalone?.plan)
  const { timeline } = live
  const { current, version, loading, error } = timeline
  const snapshot = version?.plan ?? live.snapshot
  const connection = current ? '' : live.connection
  const failure = current ? '' : live.failure
  const issues = loading || error ? [] : snapshot?.diagnostics ?? []
  const [open, toggle] = useState(false)
  return (
    <ReactFlowProvider>
      {snapshot?.config ? (
        <Project key={snapshot.project} plan={snapshot as Plan} live={live} />
      ) : (
        <>
          {snapshot && (
            <header>
              <HistoryPicker {...{ timeline, open, toggle }} disabled={false} />
            </header>
          )}
          <div className="empty">
            {error || (loading || !snapshot ? 'Opening PlanJa…' : 'Fix the errors and save your files to see the map.')}
          </div>
        </>
      )}
      {(connection || failure || issues.length > 0) && (
        <div className="alerts" role="alert">
          {(connection || failure) && (
            <div>
              {failure || connection} <button onClick={() => location.reload()}>Reload map</button>
            </div>
          )}
          {issues.map((issue, i) => (
            <div key={i} className={issue.severity}>
              <AlertTriangle />
              <span>
                <b>
                  {issue.file}
                  {issue.line && ':' + issue.line} {issue.field}
                </b>{' '}
                {issue.message}
              </span>
            </div>
          ))}
        </div>
      )}
    </ReactFlowProvider>
  )
}

const root = createRoot(document.getElementById('root')!)

function showPrivateLinkHelp() {
  root.render(
    <div className="empty" role="status">
      <strong>Open PlanJa with a private link</strong>
      <p>Use the link from the current session or restart <code>planja run</code> to open a new one.</p>
    </div>,
  )
}

if (standalone || startSession(showPrivateLinkHelp)) root.render(<App />)
else showPrivateLinkHelp()
