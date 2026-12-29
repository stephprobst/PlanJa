import { useMemo, useState } from 'react'
import {
  Background,
  BaseEdge,
  getBezierPath,
  MarkerType,
  MiniMap,
  ReactFlow,
  useReactFlow,
  type Edge,
  type EdgeProps,
} from '@xyflow/react'
import { Focus, Lock, LockOpen, Map as MapIcon, Maximize, Minus, Plus, Undo2, Workflow } from 'lucide-react'
import { MapCard, type MapNode } from './cards'
import { matches, type Layout, type Plan, type Settings } from './plan'

const nodeTypes = { card: MapCard }
const snap: [number, number] = [20, 20]

function Arrow(props: EdgeProps) {
  const { sourceX: x, sourceY: y, targetX: tx, targetY: ty, data } = props
  const height = Number(data?.height)
  const top = Math.min(y, ty) - height / 2 - 30
  const path =
    tx < x && Math.abs(y - ty) < height
      ? `M${x},${y} C${x + 55},${y} ${x + 55},${top} ${x},${top} H${tx} C${tx - 55},${top} ${tx - 55},${ty} ${tx},${ty}`
      : getBezierPath(props)[0]
  return <BaseEdge path={path} markerEnd={props.markerEnd} style={props.style} />
}

const edgeTypes = { arrow: Arrow }

type Props = {
  plan: Plan
  positions: Layout
  visible: Set<string>
  settings: Settings
  change: (patch: Partial<Settings>) => void
  selected?: string
  select: (id?: string) => void
  visit: (id: string) => void
  readOnly: false | 'copy' | 'commit'
  beginDrag: () => void
  drag: (id: string, x: number, y: number, done: boolean) => void
  reset: () => void
  undo?: () => void
  disabled: boolean
}

export function MapView({
  plan,
  positions,
  visible,
  settings,
  change,
  selected,
  select,
  visit,
  readOnly,
  beginDrag,
  drag,
  reset,
  undo,
  disabled,
}: Props) {
  const flow = useReactFlow()
  const [hover, setHover] = useState<string>()
  const [zoom, setZoom] = useState(settings.viewport?.zoom ?? 1)
  const focus = hover && visible.has(hover) ? hover : selected
  const { config } = plan
  const { filters, locked, mini } = settings

  const { edges, relations } = useMemo(() => {
    const dim = new Set(plan.cards.filter((c) => !matches(c, config, filters)).map((c) => c.id))
    const relations = new Map<string, string>()
    const edges: Edge[] = []
    for (const { source, target } of plan.edges) {
      if (!visible.has(source) || !visible.has(target)) continue
      const direction = target === focus ? 'incoming' : source === focus ? 'outgoing' : ''
      if (direction) relations.set(target === focus ? source : target, direction)
      const color = direction === 'incoming' ? '#1672e7' : direction ? '#0c9b81' : '#899bb3'
      edges.push({
        id: source + ':' + target,
        source,
        target,
        type: 'arrow',
        data: config.card,
        className: (focus ? !direction : dim.has(source) || dim.has(target)) ? 'faded' : '',
        style: { stroke: color, strokeWidth: direction ? 3 : 2 },
        markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 12, color },
      })
    }
    return { edges, relations }
  }, [plan, config, visible, focus, filters])

  const cardData = useMemo(
    () => plan.cards.filter((c) => visible.has(c.id)).map((card) => ({ card, config })),
    [plan, visible, config],
  )
  const nodes = useMemo<MapNode[]>(
    () =>
      cardData.map((data) => {
        const { card } = data
        const id = card.id
        const [x, y] = positions[id]
        const state =
          focus === id
            ? 'focused'
            : relations.get(id) || (focus || !matches(card, config, filters) ? 'faded' : '')
        return {
          id,
          type: 'card',
          data,
          ...config.card,
          ariaRole: 'button',
          position: { x, y },
          className: state,
          ariaLabel: id + ' ' + card.title,
        }
      }),
    [cardData, positions, focus, relations, config, filters],
  )
  const canMove = !readOnly && !disabled && !locked
  return (
    <>
      <ReactFlow<MapNode>
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        defaultViewport={settings.viewport}
        fitView={!settings.viewport}
        fitViewOptions={{ padding: 0.1, maxZoom: 1.15 }}
        minZoom={0.01}
        maxZoom={2.5}
        snapToGrid
        snapGrid={snap}
        nodesConnectable={false}
        elementsSelectable={false}
        edgesFocusable={false}
        nodesDraggable={canMove}
        deleteKeyCode={null}
        selectionKeyCode={null}
        onKeyDown={(e) => {
          const id = (e.target as HTMLElement).closest<HTMLElement>('.react-flow__node')?.dataset.id
          if (id && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault()
            select(id)
          }
        }}
        onNodeClick={(_, node) => select(node.id)}
        onNodeMouseEnter={(_, node) => setHover(node.id)}
        onNodeMouseLeave={() => setHover(undefined)}
        onPaneClick={() => {
          select()
          setHover(undefined)
        }}
        onNodeDragStart={beginDrag}
        onNodeDrag={(_, node) => drag(node.id, node.position.x, node.position.y, false)}
        onNodeDragStop={(event, node) => {
          if (event.type !== 'touchcancel') drag(node.id, node.position.x, node.position.y, true)
        }}
        onMove={(_, viewport) => setZoom(viewport.zoom)}
        onMoveEnd={(_, viewport) => change({ viewport })}
        attributionPosition="bottom-left"
      >
        {zoom > 0.28 && <Background gap={20} size={1.3} color="var(--dots)" />}
        {mini && <MiniMap position="bottom-left" pannable zoomable nodeColor="var(--line)" />}
      </ReactFlow>
      {!visible.size && (
        <div className="empty">
          {plan.cards.length ? (
            <>
              No deliverables match.<button onClick={() => change({ filters: {} })}>Clear filters</button>
            </>
          ) : readOnly ? (
            'This plan has no deliverables.'
          ) : (
            <>
              Add your first deliverable in <code>project.yaml</code> and save the file.
            </>
          )}
        </div>
      )}
      <div className="tools navigation">
        <button title="Zoom out" onClick={() => flow.zoomOut()}>
          <Minus />
        </button>
        <button title="Actual size" onClick={() => flow.zoomTo(1)}>
          {Math.round(zoom * 100)}%
        </button>
        <button title="Zoom in" onClick={() => flow.zoomIn()}>
          <Plus />
        </button>
        <hr />
        <button title="Fit map" onClick={() => flow.fitView({ padding: 0.1, maxZoom: 1.15 })}>
          <Maximize />
        </button>
        {selected && (
          <button title="Fit selection" onClick={() => visit(selected)}>
            <Focus />
          </button>
        )}
        <button title="Toggle minimap" aria-pressed={mini} onClick={() => change({ mini: !mini })}>
          <MapIcon />
        </button>
      </div>
      {focus && (
        <div className="legend tools">
          <span className="incoming">Prerequisite</span>
          <span className="outgoing">Dependent</span>
        </div>
      )}
      {readOnly === 'commit' && !selected && (
        <div className="tools layout readonly"><Lock /> Read-only</div>
      )}
      {!readOnly && (
        <div className="tools layout">
          <button
            title={locked ? 'Unlock layout' : 'Lock layout'}
            disabled={disabled}
            aria-pressed={locked}
            onClick={() => change({ locked: !locked })}
          >
            {locked ? <Lock /> : <LockOpen />}
            <span className="caption">{locked ? 'Unlock layout' : 'Lock layout'}</span>
          </button>
          <hr />
          <button title="Auto layout" disabled={!canMove || !plan.cards.length} onClick={reset}>
            <Workflow />
            <span className="caption">Auto layout</span>
          </button>
          {undo && (
            <button title="Undo auto layout" disabled={!canMove} onClick={undo}>
              <Undo2 />
              <span className="caption">Undo</span>
            </button>
          )}
        </div>
      )}
    </>
  )
}
