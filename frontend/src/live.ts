import { useCallback, useEffect, useRef, useState } from 'react'
import { useHistory } from './history'
import { api } from './session'
import { place, type Layout, type Plan } from './plan'

type Snapshot = Omit<Plan, 'config'> & { config: Plan['config'] | null }

export function useProject(standalone?: Plan) {
  const [snapshot, setSnapshot] = useState<Snapshot | undefined>(standalone)
  const timeline = useHistory(standalone ? undefined : snapshot?.project)
  const paused = !!timeline.current
  const [positions, setPositions] = useState<Layout>(standalone?.layout ?? {})
  const [connection, setConnection] = useState('')
  const [failure, setFailure] = useState('')
  const revision = useRef('')
  const pending = useRef(Promise.resolve())
  const finishDrag = useRef<() => void>(() => {})
  const request = useRef(0)
  const blocked = useRef(false)

  // Keep the revision from the start of the drag, even if a file changes
  // while the pointer is down. A stale drop must reach the conflict check.
  function beginDrag() {
    const dragging = new Promise<void>((resolve) => {
      finishDrag.current = resolve
    })
    pending.current = pending.current.then(() => dragging)
  }

  const save = useCallback((changes: Layout, reset = false) => {
    finishDrag.current()
    // Finish earlier drops before using the revision they returned.
    pending.current = pending.current.then(async () => {
      if (blocked.current) return
      try {
        const response = await api('layout', {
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
    if (standalone || paused) return
    const refresh = async () => {
      const current = ++request.current
      const writes = pending.current
      await writes
      if (current !== request.current) return
      try {
        const response = await api('snapshot')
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
        if (current === request.current)
          setConnection('Cannot read the project. Check the server and reload.')
      }
    }
    const controller = new AbortController()
    const { signal } = controller
    let retry: number | undefined
    async function connect() {
      try {
        // EventSource cannot send the Authorization header. Every chunk,
        // including the initial greeting, is a signal to read the latest plan.
        const response = await api('events', { signal })
        if (!response.ok || !response.body) throw new Error()
        const reader = response.body.getReader()
        while (!(await reader.read()).done) void refresh()
      } catch {
        if (signal.aborted) return
      }
      if (!signal.aborted) {
        setConnection('Connection lost. Trying to reconnect…')
        retry = window.setTimeout(connect, 2500)
      }
    }
    void connect()
    return () => {
      controller.abort()
      request.current++
      clearTimeout(retry)
    }
  }, [save, standalone, paused])

  return { timeline, snapshot, positions, setPositions, connection, failure, beginDrag, save }
}
