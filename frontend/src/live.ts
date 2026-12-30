import { useCallback, useEffect, useRef, useState } from 'react'
import { useHistory } from './history'
import { api } from './session'
import { place, type Annotation, type Layout, type Plan } from './plan'

type Undo = Layout | Annotation[]
type SaveOptions = { reset?: boolean; previous?: Undo; annotations?: Annotation[] }
type Snapshot = Omit<Plan, 'config'> & { config: Plan['config'] | null }

export function useProject(standalone?: Plan) {
  const [snapshot, setSnapshot] = useState<Snapshot | undefined>(standalone)
  const timeline = useHistory(standalone ? undefined : snapshot?.project)
  const paused = !!timeline.current
  const [positions, setPositions] = useState<Layout>(() => standalone ? place(standalone) : {})
  const [connection, setConnection] = useState('')
  const [failure, setFailure] = useState('')
  const [undo, setUndo] = useState<Undo>()
  const [layoutVersion, setLayoutVersion] = useState(0)
  const revision = useRef('')
  const generated = useRef<Layout>({})
  const pending = useRef(Promise.resolve())
  const finishDrag = useRef<((cancel: boolean) => void) | null>(null)
  const request = useRef(0)
  const blocked = useRef(false)

  // Keep the revision from the start of a drag or text edit until it is
  // saved or cancelled. A stale change must reach the conflict check.
  const holdUpdates = useCallback(() => {
    let release!: () => void
    const editing = new Promise<void>((resolve) => { release = resolve })
    pending.current = pending.current.then(() => editing)
    return release
  }, [])

  function beginDrag(onCancel?: () => void) {
    finishDrag.current?.(true)
    const release = holdUpdates()
    finishDrag.current = (cancel) => {
      finishDrag.current = null
      if (cancel) {
        setPositions(positions)
        onCancel?.()
      }
      release()
    }
  }

  useEffect(() => {
    if (standalone || paused) return
    // React Flow can skip drag stop when a second finger starts a pinch.
    // Capture before it stops propagation, but give a normal drop time to save.
    function ended(event: Event) {
      if (event.type === 'blur' && event.target !== window) return
      const finish = finishDrag.current
      if (!finish) return
      window.setTimeout(() => {
        if (finishDrag.current === finish) finish(true)
      }, 0)
    }
    const events = ['mouseup', 'pointerup', 'pointercancel', 'touchend', 'touchcancel', 'blur']
    for (const event of events) window.addEventListener(event, ended, true)
    return () => {
      for (const event of events) window.removeEventListener(event, ended, true)
      finishDrag.current?.(true)
    }
  }, [standalone, paused])

  const save = useCallback((changes: Layout, { reset = false, previous, annotations }: SaveOptions = {}) => {
    finishDrag.current?.(false)
    if (annotations) setSnapshot((plan) => plan && { ...plan, annotations })
    setUndo(undefined)
    // Finish earlier drops before using the revision they returned.
    const write = pending.current.then(async () => {
      if (blocked.current) return
      try {
        const response = await api('layout', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            positions: changes,
            annotations,
            generated: reset ? undefined : generated.current,
            revision: revision.current,
            reset,
          }),
        })
        const result = await response.json()
        if (!response.ok) throw new Error(result.detail || 'Check layout.yaml.')
        revision.current = result.revision
        generated.current = {}
        if (pending.current === write) setUndo(previous)
      } catch (error) {
        blocked.current = true
        setFailure('Layout not saved. ' + (error instanceof Error ? error.message : 'Check the server.'))
      }
    })
    pending.current = write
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
        if (data.config) {
          // Keep unsaved cards in place across plan edits. A changed or
          // deleted layout takes precedence over these temporary positions.
          const external = revision.current !== data.revision
          const previous = external ? {} : generated.current
          const layout = place({ ...data, config: data.config, layout: { ...previous, ...data.layout } })
          if (external) {
            setLayoutVersion((version) => version + 1)
            setUndo(undefined)
          } else {
            setUndo((saved) => {
              // Only undoing auto layout depends on the set of cards.
              if (!saved || Array.isArray(saved)) return saved
              return Object.keys(saved).length === data.cards.length &&
                data.cards.every(({ id }) => Object.hasOwn(saved, id)) ? saved : undefined
            })
          }
          setPositions(layout)
          generated.current = Object.fromEntries(
            Object.entries(layout).filter(([id]) => !Object.hasOwn(data.layout, id)),
          )
        }
        revision.current = data.revision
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
  }, [standalone, paused])

  return { timeline, snapshot, positions, setPositions, connection, failure, beginDrag, holdUpdates, save, undo, layoutVersion }
}
