import {
  memo, useLayoutEffect, useRef, useState, useSyncExternalStore, type CSSProperties, type ReactNode,
} from 'react'
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { ArrowDownLeft, ArrowUpRight, X } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Card, Config, Label, Plan } from './plan'
import './drawers.css'

export type MapNode = Node<{ card: Card; config: Config }, 'card'>

function rgb(color: string) {
  return [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16))
}

function labelStyle(label: Label) {
  const [r, g, b] = rgb(label.color)
  const bright = 0.21 * r + 0.72 * g + 0.07 * b > 155
  return { '--ink': label.color, '--label': bright ? '#263449' : label.color } as CSSProperties
}

function cardStyle(backgroundColor: string): CSSProperties {
  // Use relative luminance to pick the text palette independently of the map theme.
  const [r, g, b] = rgb(backgroundColor).map((channel) => {
    const c = channel / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
  const light = luminance > 0.179
  const style = { backgroundColor, colorScheme: light ? 'light' : 'dark' }
  // Mid-tone backgrounds need more contrast than the usual muted labels provide.
  if (luminance > 0.05 && luminance < 0.65) {
    const ink = light ? 'black' : 'white'
    return { ...style, '--text': ink, '--muted': ink, '--accent': ink } as CSSProperties
  }
  return style
}

export function Status({ card, config }: MapNode['data']) {
  if (card.placeholder) return <span className="missing">Missing</span>
  const status = config.statuses[card.status]
  return (
    <span className="pill status" style={labelStyle(status)} title={status.label}>
      <i />
      <span>{status.label}</span>
    </span>
  )
}

function Badges({ card, config }: MapNode['data']) {
  const badges = card.badges.map((b) => config.badges[b])
  if (!badges.length) return null
  return (
    <div className="badges flex gap-1.5" title={badges.map((b) => b.label).join(', ')}>
      {badges.map((badge, i) => (
        <span key={i} style={labelStyle(badge)} className="pill">
          {badge.label}
        </span>
      ))}
    </div>
  )
}

function Fields({ card, config, view }: MapNode['data'] & { view: 'card' | 'drawer' }) {
  const fields = Object.entries(config.fields).filter(
    ([key, f]) => Object.hasOwn(card.fields, key) && (f.show_in === 'both' || f.show_in === view),
  )
  if (!fields.length) return null
  const lines = fields.map(([key, field]) => {
    const value = String(card.fields[key])
    const text = field.unit ? value + ' ' + field.unit : value
    return { key, label: field.label, text, url: field.type === 'url' ? value : null }
  })
  // Reserve room for the header, title and any badges. Never show half a row.
  const space = config.card.height - 105 - (card.badges.length ? 24 : 0)
  const limit = view === 'card' ? Math.max(1, Math.floor(space / 22)) : lines.length
  return (
    <dl title={view === 'card' ? lines.map((l) => l.label + ': ' + l.text).join('\n') : undefined}>
      {lines.slice(0, limit).map(({ key, label, text, url }, index) => (
        <div key={key}>
          <dt>{label}</dt>
          <dd>
            {url ? (
              <a
                className="nodrag nopan"
                href={url}
                title={url}
                target="_blank"
                rel="noopener noreferrer"
                onClick={(event) => event.stopPropagation()}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') event.stopPropagation()
                }}
              >
                {text}
              </a>
            ) : (
              text
            )}
          </dd>
          {index === limit - 1 && lines.length > limit && <span className="ml-auto">…</span>}
        </div>
      ))}
    </dl>
  )
}

export const MapCard = memo(function MapCard({ data }: NodeProps<MapNode>) {
  const { card, config } = data
  const background = !card.placeholder && config.statuses[card.status].background_color
  return (
    <>
      <Handle type="target" position={Position.Left} />
      <article
        className={card.placeholder ? 'missing-card' : ''}
        style={background ? cardStyle(background) : undefined}
      >
        <div className="flex items-center justify-between gap-2">
          <strong className="identifier truncate" title={card.id}>
            {card.id}
          </strong>
          <Status {...data} />
        </div>
        <h2 title={card.title}>{card.title}</h2>
        <Fields {...data} view="card" />
        <Badges {...data} />
      </article>
      <Handle type="source" position={Position.Right} />
    </>
  )
})

const minWidth = 280
const defaultWidth = 380
const defaultStatusWidth = 320
const mapSpace = 300
const paired = matchMedia(`(min-width: ${minWidth * 2 + mapSpace}px)`)

function watchPairing(change: () => void) {
  paired.addEventListener('change', change)
  return () => paired.removeEventListener('change', change)
}

export function useStatusVisible(enabled: boolean, both: boolean) {
  const canPair = useSyncExternalStore(watchPairing, () => paired.matches)
  return enabled && (!both || canPair)
}

export function drawerWidth(width = defaultWidth, both = false) {
  // Leave room for the map controls between two open drawers.
  const maxWidth =
    both && paired.matches
      ? (innerWidth - mapSpace) / 2
      : Math.min(innerWidth * 0.95, Math.max(defaultWidth, innerWidth * 0.72))
  return Math.round(Math.min(maxWidth, Math.max(minWidth, width)))
}

export function statusWidth(width = defaultStatusWidth, both = false) {
  if (both && !paired.matches) return 0
  const size = drawerWidth(width, both)
  return innerWidth >= minWidth + mapSpace ? Math.min(size, innerWidth - mapSpace) : size
}

type PanelProps = {
  width?: number
  both?: boolean
  resize: (width: number) => void
}

function Panel({
  width, both = false, resize, left = false, children,
}: PanelProps & { left?: boolean; children: ReactNode }) {
  const constrain = left ? statusWidth : drawerWidth
  const [size, setSize] = useState(() => constrain(width, both))
  const offset = useRef(0)
  const direction = left ? 1 : -1

  useLayoutEffect(() => {
    const fit = () => setSize(constrain(width, both))
    fit()
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  }, [width, both, constrain])

  function commit(value?: number) {
    const next = constrain(value, both)
    setSize(next)
    if (next) resize(next)
  }

  if (!size) return null
  return (
    <aside
      className={left ? 'drawer status-drawer' : 'drawer'}
      id={left ? 'project-status' : 'details'}
      aria-label={left ? 'Project status' : 'Deliverable details'}
      style={{ width: size }}
    >
      <div
        className="drawer-grip"
        role="separator"
        tabIndex={0}
        aria-label={left ? 'Resize project status' : 'Resize details'}
        aria-orientation="vertical"
        aria-valuemin={constrain(minWidth, both)}
        aria-valuemax={constrain(Infinity, both)}
        aria-valuenow={size}
        aria-valuetext={size + ' pixels'}
        title="Drag to resize. Double-click to reset."
        onPointerDown={(e) => {
          if (e.button !== 0 || !e.isPrimary) return
          offset.current = size - direction * e.clientX
          e.currentTarget.setPointerCapture(e.pointerId)
        }}
        onPointerMove={(e) => {
          if (e.currentTarget.hasPointerCapture(e.pointerId))
            setSize(constrain(offset.current + direction * e.clientX, both))
        }}
        onLostPointerCapture={() => commit(size)}
        onDoubleClick={() => commit()}
        onKeyDown={(e) => {
          if (e.key === 'ArrowLeft') commit(size - direction * 20)
          else if (e.key === 'ArrowRight') commit(size + direction * 20)
          else if (e.key === 'Home') commit(minWidth)
          else if (e.key === 'End') commit(Infinity)
          else return
          e.preventDefault()
        }}
      />
      <div className="drawer-scroll">{children}</div>
    </aside>
  )
}

const Notes = memo(function Notes({ markdown }: { markdown: string }) {
  return (
    <div className="notes">
      <Markdown
        skipHtml
        remarkPlugins={[remarkGfm]}
        disallowedElements={['img']}
        urlTransform={(url) => (/^https?:\/\//i.test(url) ? url : '')}
        components={{
          a: ({ href, children }) =>
            href ? (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            ) : (
              <>{children}</>
            ),
        }}
      >
        {markdown}
      </Markdown>
    </div>
  )
})

export function StatusDrawer({
  markdown, close, ...panel
}: PanelProps & { markdown: string; close: () => void }) {
  return (
    <Panel {...panel} left>
      <div className="status-heading flex items-center justify-between gap-3">
        <h2>Project status</h2>
        <button title="Close project status" onClick={close}>
          <X />
        </button>
      </div>
      <Notes markdown={markdown} />
    </Panel>
  )
}

type DrawerProps = PanelProps & {
  plan: Plan
  card: Card
  close: () => void
  visit: (id: string) => void
}

export function Drawer({ plan, card, close, visit, ...panel }: DrawerProps) {
  const data = { card, config: plan.config }
  const before = plan.edges.filter((e) => e.target === card.id).map((e) => e.source)
  const after = plan.edges.filter((e) => e.source === card.id).map((e) => e.target)
  function links(title: string, ids: string[]) {
    if (!ids.length) return null
    return (
      <section>
        <h3>{title}</h3>
        {ids.map((id) => (
          <button key={id} onClick={() => visit(id)}>
            {ids === before ? <ArrowDownLeft className="incoming" /> : <ArrowUpRight className="outgoing" />}
            <b>{id}</b> {plan.cards.find((c) => c.id === id)?.title}
          </button>
        ))}
      </section>
    )
  }
  return (
    <Panel {...panel}>
      <div className="flex items-center gap-3">
        <strong className="identifier">{card.id}</strong>
        <Status {...data} />
        <button className="ml-auto" title="Close details (Esc)" onClick={close}>
          <X />
        </button>
      </div>
      <h2>{card.title}</h2>
      <Badges {...data} />
      <Notes markdown={card.description} />
      <Fields {...data} view="drawer" />
      {links('Depends on', before)}
      {links('Needed by', after)}
    </Panel>
  )
}
