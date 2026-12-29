import { useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ReactFlowProvider, useReactFlow } from '@xyflow/react'
import { AlertTriangle } from 'lucide-react'
import { Drawer } from './cards'
import { exportMap } from './export'
import { useProject } from './live'
import { MapView } from './map'
import { filterGroups, matches, place, settingsFor, type Plan, type Settings } from './plan'
import { Toolbar } from './toolbar'
import '@xyflow/react/dist/style.css'
import './style.css'

function Project({ plan, live }: { plan: Plan; live: ReturnType<typeof useProject> }) {
  const flow = useReactFlow()
  const key = 'planja:' + plan.project
  const [settings, setSettings] = useState(() => settingsFor(key))
  const [selection, select] = useState<string>()
  const [busy, setBusy] = useState(false)
  const { positions, setPositions, failure, save } = live
  const { config, cards } = plan

  function change(patch: Partial<Settings>) {
    setSettings((previous) => ({ ...previous, ...patch }))
  }

  useEffect(() => {
    document.title = plan.name + ' · PlanJa'
    const options = filterGroups(plan)
    setSettings((previous) => {
      const filters: Settings['filters'] = {}
      for (const { key, options: values } of options) {
        const kept = previous.filters[key]?.filter((v) => values.some((o) => o.value === v))
        if (kept?.length) filters[key] = kept
      }
      return { ...previous, filters }
    })
  }, [plan])

  useEffect(() => {
    document.documentElement.dataset.theme = settings.theme
    try {
      localStorage.setItem(key, JSON.stringify(settings))
    } catch {
      /* Private browsing */
    }
  }, [key, settings])

  useEffect(() => {
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') select(undefined)
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [])

  const visible = useMemo(
    () =>
      new Set(cards.filter((c) => !settings.hide || matches(c, config, settings.filters)).map((c) => c.id)),
    [cards, config, settings.hide, settings.filters],
  )
  const selected = cards.find((c) => selection?.toLowerCase() === c.id.toLowerCase() && visible.has(c.id))

  function visit(id: string) {
    if (!visible.has(id)) {
      if (!confirm('Clear filters to show this deliverable?')) return
      change({ filters: {} })
    }
    const [x, y] = positions[id]
    select(id)
    const zoom = Math.min(1.25, (innerWidth - 420) / (config.card.width + 80))
    const offset = innerWidth > 900 ? 190 : 0
    flow.setCenter(x + config.card.width / 2 + offset / Math.max(zoom, 0.6), y + config.card.height / 2, {
      zoom: Math.max(zoom, 0.6),
      duration: 250,
    })
  }

  function drag(id: string, x: number, y: number, done: boolean) {
    setPositions((prev) => ({ ...prev, [id]: [x, y] }))
    if (done) save({ [id]: [x, y] })
  }

  function reset() {
    if (
      !confirm(
        'Replace all manual positions, including hidden cards, and remove unused positions from layout.yaml?',
      )
    )
      return
    const layout = place(plan, true)
    setPositions(layout)
    save(layout, true)
    requestAnimationFrame(() => flow.fitView({ padding: 0.1, maxZoom: 1.15 }))
  }

  async function download() {
    setBusy(true)
    try {
      await exportMap(flow.getNodes(), plan.name)
    } catch {
      alert('Could not export this map. Try hiding some cards or using a smaller layout.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Toolbar {...{ plan, settings, change, visible, visit, download, busy }} />
      <main>
        <MapView
          {...{ plan, positions, visible, settings, change, select, visit, drag, reset }}
          selected={selected?.id}
          beginDrag={live.beginDrag}
          disabled={!plan.layoutValid || !!failure}
        />
        {selected && <Drawer card={selected} plan={plan} close={() => select(undefined)} visit={visit} />}
      </main>
    </>
  )
}

function App() {
  const live = useProject()
  const { snapshot, connection, failure } = live
  const issues = snapshot?.diagnostics ?? []
  return (
    <ReactFlowProvider>
      {snapshot?.config ? (
        <Project key={snapshot.project} plan={snapshot as Plan} live={live} />
      ) : (
        <div className="empty">
          {snapshot ? 'Fix the errors and save your files to see the map.' : 'Opening PlanJa…'}
        </div>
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

createRoot(document.getElementById('root')!).render(<App />)
