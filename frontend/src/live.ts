import { useCallback, useEffect, useRef, useState } from 'react'
import { place, type Layout, type Plan } from './plan'

type Snapshot = Omit<Plan, 'config'> & { config: Plan['config'] | null }

export function useProject() {
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const [positions, setPositions] = useState<Layout>({})
  const [connection, setConnection] = useState('')
  const [failure, setFailure] = useState('')
  const revision = useRef('')
  const pending = useRef(Promise.resolve())
  const request = useRef(0)
  const blocked = useRef(false)

  const save = useCallback((changes: Layout, reset = false) => {
    // Finish earlier drops before using the revision they returned.
    pending.current = pending.current.then(async () => {
      if (blocked.current) return
      try {
        const response = await fetch('/api/layout', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ positions: changes, revision: revision.current, reset }),
        })
        const result = await response.json()
        if (!response.ok) throw new Error(result.detail || 'Check layout.yaml.')
        revision.current = result.revision
      } catch (error) {
        blocked.current = true
        setFailure('Layout not saved. ' + (error instanceof Error ? error.message : 'Check the server.'))
      }
    })
  }, [])

  useEffect(() => {
    const refresh = async () => {
      const current = ++request.current
      await pending.current
      const writes = pending.current
      try {
        const response = await fetch('/api/snapshot')
        if (!response.ok) throw new Error()
        const data: Snapshot = await response.json()
        if (request.current !== current) return
        if (writes !== pending.current) return void refresh()
        setConnection('')
        revision.current = data.revision
        if (data.config) {
          const layout = place({ ...data, config: data.config })
          setPositions(layout)
          const added = Object.entries(layout).filter(([id]) => !Object.hasOwn(data.layout, id))
          if (data.layoutValid && added.length) save(Object.fromEntries(added))
        }
        setSnapshot(data)
      } catch {
        if (current === request.current) setConnection('Cannot read the project. Check the server and reload.')
      }
    }
    const events = new EventSource('/api/events')
    events.onopen = events.onmessage = refresh
    events.onerror = () => setConnection('Connection lost. Trying to reconnect…')
    void refresh()
    return () => { request.current++; events.close() }
  }, [save])

  return { snapshot, positions, setPositions, connection, failure, save }
}
