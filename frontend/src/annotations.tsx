import { useCallback, useEffect, useEffectEvent, useLayoutEffect, useRef, useState, type PointerEvent } from 'react'
import { NodeResizeControl, useReactFlow, type Node, type NodeChange, type NodeProps, type XYPosition } from '@xyflow/react'
import { RectangleHorizontal, Trash2, Type } from 'lucide-react'
import type { Annotation } from './plan'
import './annotations.css'

type Box = Extract<Annotation, { type: 'box' }>
type Bounds = Pick<Box, 'x' | 'y' | 'width' | 'height'>
type Draft = { index: number; note: Annotation }
export type AnnotationNode = Node<{
  index: number
  note: Annotation
  active: boolean
  edit?: (text?: string) => void
  begin: () => void
  resize: (bounds: Bounds, done: boolean) => void
}, 'annotation'>

function outline({ width: w, height: h }: Box) {
  // A small, fixed bow keeps the strokes steady while the box moves.
  const r = Math.min(5, w / 4, h / 4)
  return `M${r} 0 Q${w * .4} 3 ${w - r} 0 Q${w} 0 ${w} ${r}
    Q${w - 2} ${h * .6} ${w} ${h - r} Q${w} ${h} ${w - r} ${h}
    Q${w * .65} ${h + 3} ${r} ${h} Q0 ${h} 0 ${h - r}
    Q2 ${h * .4} 0 ${r} Q0 0 ${r} 0 Z`
}

function BoxHandles({ data }: Pick<AnnotationNode, 'data'>) {
  // React Flow replaces the touch handlers if a callback changes mid-drag.
  const latest = useRef(data)
  useLayoutEffect(() => { latest.current = data })
  const start = useCallback(() => latest.current.begin(), [])
  const move = useCallback((_: unknown, bounds: Bounds) => latest.current.resize(bounds, false), [])
  const end = useCallback((_: unknown, bounds: Bounds) => latest.current.resize(bounds, true), [])
  return (['top-left', 'top-right', 'bottom-left', 'bottom-right'] as const).map((position) => (
    <NodeResizeControl
      key={position}
      className="edit-only"
      position={position}
      onResizeStart={start}
      onResize={move}
      onResizeEnd={end}
    />
  ))
}

export function MapAnnotation({ data, width }: NodeProps<AnnotationNode>) {
  const { note, edit, active } = data
  const input = useRef<HTMLTextAreaElement>(null)
  // React Flow hides new nodes until it has measured them.
  const ready = !!edit && !!width
  useEffect(() => { if (ready) input.current?.focus() }, [ready])
  if (note.type === 'text') {
    const style = { color: note.color, fontSize: note.font_size }
    if (edit) return (
      <textarea
        className="note-text nodrag nopan nowheel"
        aria-label="Annotation text"
        style={style}
        ref={input}
        wrap="off"
        defaultValue={note.text}
        onBlur={(e) => edit(e.currentTarget.value)}
        onKeyDown={(e) => {
          e.stopPropagation()
          if (e.key === 'Escape') edit()
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) e.currentTarget.blur()
        }}
      />
    )
    return (
      <div className="note-text" style={style}>
        {note.text}
        {active && <span className="note-selection edit-only" />}
      </div>
    )
  }
  const path = outline(note)
  return (
    <>
      <svg width={note.width} height={note.height} fill="none" className="note-box">
        <path d={path} stroke={note.color} strokeWidth={note.line_width} strokeLinejoin="round" />
        <path d={path} stroke="transparent" strokeWidth={Math.max(14, note.line_width)} pointerEvents="stroke" />
      </svg>
      {active && <BoxHandles data={data} />}
    </>
  )
}

function Properties({ note, update, pickColor, remove }: {
  note: Annotation
  update: (note: Annotation) => void
  pickColor: (value: string, done: boolean) => void
  remove: () => void
}) {
  const text = note.type === 'text'
  const size = text ? note.font_size : note.line_width
  const label = text ? 'Font size' : 'Line width'
  const color = text ? 'Text color' : 'Line color'
  // React's onChange also fires for each preview.
  const picker = useRef<HTMLInputElement>(null)
  const commitColor = useEffectEvent(() => pickColor(picker.current!.value, true))
  useLayoutEffect(() => {
    const input = picker.current!
    input.addEventListener('change', commitColor)
    return () => input.removeEventListener('change', commitColor)
  }, [])
  return (
    <div className="tools note-properties">
      <input type="color" title={color} aria-label={color} ref={picker} defaultValue={note.color}
        onInput={(e) => pickColor(e.currentTarget.value, false)} />
      <label>{label}
        <input type="number" min="0" step="any" key={size} defaultValue={size}
          onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur() }}
          onBlur={(e) => {
            const value = e.currentTarget.valueAsNumber
            if (value > 0 && value !== size)
              update(text ? { ...note, font_size: value } : { ...note, line_width: value })
            else e.currentTarget.value = String(size)
          }} />
      </label>
      <hr />
      <button title="Delete annotation" onClick={remove}><Trash2 /></button>
    </div>
  )
}

type Actions = {
  enabled: boolean
  layoutVersion: number
  clearCard: () => void
  beginDrag: (cancel?: () => void) => void
  holdUpdates: () => () => void
  save: (notes: Annotation[], previous?: Annotation[]) => void
}

export function useAnnotations(notes: Annotation[], actions: Actions) {
  const { enabled, layoutVersion, clearCard, beginDrag, holdUpdates, save } = actions
  const flow = useReactFlow()
  const [tool, setTool] = useState<Annotation['type']>()
  const [selected, select] = useState<number>()
  const [draft, setDraft] = useState<Draft>()
  const [editing, setEditing] = useState(false)
  const start = useRef<XYPosition | null>(null)
  const pendingColor = useRef<string | undefined>(undefined)

  useEffect(() => {
    if (editing) return holdUpdates()
  }, [editing, holdUpdates])

  // Keep React Flow's measured text bounds for dragging, fit view and export.
  const [sizes, setSizes] = useState<Record<string, { width: number; height: number }>>({})
  function measure(changes: NodeChange[]) {
    for (const change of changes) {
      if (change.type !== 'dimensions' || !change.dimensions || !change.id.startsWith('_text')) continue
      const { id, dimensions } = change
      const old = sizes[id]
      if (old?.width !== dimensions.width || old?.height !== dimensions.height)
        setSizes((prev) => ({ ...prev, [id]: dimensions }))
    }
  }

  function reset() {
    pendingColor.current = undefined
    start.current = null
    setTool(undefined)
    setEditing(false)
    setDraft(undefined)
    select(undefined)
  }

  // An external revision can give the same list index to a different note.
  useLayoutEffect(reset, [enabled, layoutVersion])

  function pickColor(value: string, done: boolean) {
    if (selected === undefined) return
    const note = notes[selected]
    const changed = value !== note.color.toLowerCase()
    pendingColor.current = changed && !done ? value : undefined
    change(selected, changed ? { ...note, color: value } : note, done)
  }

  // A map click can unmount the picker before its native change event.
  function finishColor() {
    if (pendingColor.current) pickColor(pendingColor.current, true)
  }

  function clear() {
    finishColor()
    reset()
  }

  function remove() {
    save(notes.filter((_, i) => i !== selected), notes)
    reset()
  }

  useLayoutEffect(() => {
    if (!enabled || (!tool && selected === undefined)) return
    function keyboard(e: KeyboardEvent) {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return
      if (e.key === 'Escape') {
        e.preventDefault()
        reset()
      }
      if (e.key === 'Delete' && selected !== undefined && !editing && !draft) remove()
    }
    window.addEventListener('keydown', keyboard)
    return () => window.removeEventListener('keydown', keyboard)
  })

  function choose(index: number, edit = false) {
    if (!enabled) return
    if (index !== selected || edit) finishColor()
    clearCard()
    if (index !== selected && index < notes.length) setDraft(undefined)
    select(index)
    setEditing(edit)
  }

  function change(index: number, note: Annotation, done = true) {
    if (!enabled) return
    if (note === notes[index]) return setDraft(undefined)
    if (!done) return setDraft({ index, note })
    setDraft(undefined)
    const next = notes.slice()
    if (index === selected && pendingColor.current) {
      note = { ...note, color: pendingColor.current }
      pendingColor.current = undefined
    }
    next[index] = note
    save(next)
  }

  function begin() {
    beginDrag(reset)
  }

  function point(e: PointerEvent) {
    const { x, y } = flow.screenToFlowPosition({ x: e.clientX, y: e.clientY }, { snapToGrid: false })
    return { x: Math.round(x), y: Math.round(y) }
  }

  function box(e: PointerEvent): Box {
    const { x, y } = point(e)
    const a = start.current!
    return {
      type: 'box', color: '#6883a6', line_width: 2,
      x: Math.min(x, a.x), y: Math.min(y, a.y),
      width: Math.abs(x - a.x), height: Math.abs(y - a.y),
    }
  }

  const overlay = enabled && tool && (
    <div className={`note-draw ${tool}`}
      onPointerDown={(e) => {
        if (e.button !== 0 || !e.isPrimary) return
        e.preventDefault()
        if (tool === 'text') {
          setDraft({ index: notes.length, note: { type: 'text', ...point(e), text: '', font_size: 24, color: '#5579bc' } })
          choose(notes.length, true)
          setTool(undefined)
        } else {
          e.currentTarget.setPointerCapture(e.pointerId)
          start.current = point(e)
          begin()
        }
      }}
      onPointerMove={(e) => {
        if (start.current && e.isPrimary) change(notes.length, box(e), false)
      }}
      onPointerCancel={reset}
      onPointerUp={(e) => {
        if (!start.current || !e.isPrimary) return
        const note = box(e)
        reset()
        if (note.width < 10 || note.height < 10) return
        change(notes.length, note)
        choose(notes.length)
      }}
    />
  )

  const displayed = notes.slice()
  if (enabled && draft) displayed[draft.index] = draft.note
  const nodes = displayed.map<AnnotationNode>((note, index) => {
    const active = enabled && selected === index
    const edit = active && editing && note.type === 'text' ? (text?: string) => {
      setEditing(false)
      setDraft(undefined)
      if (text?.trim() && text !== note.text) change(index, { ...note, text })
      else if (!notes[index]) select(undefined)
    } : undefined
    const id = '_' + note.type + index
    return {
      id,
      type: 'annotation',
      position: { x: note.x, y: note.y },
      className: 'annotation-' + note.type,
      zIndex: note.type === 'box' ? -1 : 1,
      draggable: enabled && !edit,
      focusable: enabled,
      ariaLabel: note.type === 'box' ? 'Box' : note.text,
      ...(note.type === 'box' ? { width: note.width, height: note.height } : { measured: sizes[id] }),
      data: {
        note, index, active, edit, begin,
        resize: ({ x, y, width, height }, done) => {
          if (note.type === 'box') change(index, { ...note, x, y, width, height }, done)
        },
      },
    }
  })

  const controls = (
    <>
      {(['text', 'box'] as const).map((kind) => (
        <button key={kind} title={kind === 'text' ? 'Add text' : 'Draw box'}
          disabled={!enabled} aria-pressed={tool === kind}
          onClick={() => {
            clear()
            clearCard()
            if (tool !== kind) setTool(kind)
          }}>
          {kind === 'text' ? <Type /> : <RectangleHorizontal />}
        </button>
      ))}
      <hr />
      {enabled && !editing && selected !== undefined && notes[selected] && (
        <Properties key={selected} note={notes[selected]} pickColor={pickColor}
          update={(note) => change(selected, note)} remove={remove} />
      )}
    </>
  )

  function drag({ data, position }: AnnotationNode, done: boolean) {
    change(data.index, { ...data.note, ...position }, done)
  }

  return { nodes, controls, overlay, clear, choose, drag, begin, measure }
}
