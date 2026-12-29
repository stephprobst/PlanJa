import { memo, type CSSProperties } from 'react'
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { ArrowDownLeft, ArrowUpRight, X } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Card, Config, Label, Plan } from './plan'

export type MapNode = Node<{ card: Card; config: Config }, 'card'>

function labelStyle(label: Label) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(label.color.slice(i, i + 2), 16))
  const bright = 0.21 * r + 0.72 * g + 0.07 * b > 155
  return { '--ink': label.color, '--label': bright ? '#263449' : label.color } as CSSProperties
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
            {view === 'drawer' && url ? (
              <a href={url} target="_blank" rel="noopener noreferrer">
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
  const { card } = data
  return (
    <>
      <Handle type="target" position={Position.Left} />
      <article className={card.placeholder ? 'missing-card' : ''}>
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

type DrawerProps = {
  plan: Plan
  card: Card
  close: () => void
  visit: (id: string) => void
}

export function Drawer({ plan, card, close, visit }: DrawerProps) {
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
    <aside className="drawer" aria-label="Deliverable details">
      <div className="flex items-center gap-3">
        <strong className="identifier">{card.id}</strong>
        <Status {...data} />
        <button className="ml-auto" title="Close details (Esc)" onClick={close}>
          <X />
        </button>
      </div>
      <h2>{card.title}</h2>
      <Badges {...data} />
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
          {card.description}
        </Markdown>
      </div>
      <Fields {...data} view="drawer" />
      {links('Depends on', before)}
      {links('Needed by', after)}
    </aside>
  )
}
