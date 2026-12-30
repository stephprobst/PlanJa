import dagre from '@dagrejs/dagre'
import type { Viewport } from '@xyflow/react'

export type Value = string | number | boolean
export type Label = { label: string; color: string }
export type Config = {
  card: { width: number; height: number }
  statuses: Record<string, Label & { background_color?: string; completed?: boolean }>
  badges: Record<string, Label>
  fields: Record<
    string,
    {
      type: string
      label: string
      unit?: string
      show_in: 'both' | 'drawer' | 'card' | 'hidden'
    }
  >
}
export type Card = {
  id: string
  title: string
  description: string
  placeholder: boolean
  status: string
  badges: string[]
  fields: Record<string, Value>
}
export type Layout = Record<string, [number, number]>
export type Annotation = { x: number; y: number; color: string } & (
  | { type: 'text'; text: string; font_size: number }
  | { type: 'box'; width: number; height: number; line_width: number }
)
export type Plan = {
  project: string
  name: string
  config: Config
  cards: Card[]
  edges: { source: string; target: string }[]
  layout: Layout
  annotations: Annotation[]
  revision: string
  statusMarkdown: string | null
  layoutValid: boolean
  diagnostics: {
    file: string
    field: string
    line: number | null
    severity: 'warning' | 'error'
    message: string
  }[]
}

export function place(plan: Plan, reset = false) {
  const { width, height } = plan.config.card
  const saved = new Map(Object.entries(plan.layout).map(([id, xy]) => [id.toLowerCase(), xy]))
  const positions: Layout = Object.create(null)
  const missing = plan.cards.filter(({ id }) => {
    const point = saved.get(id.toLowerCase())
    if (reset || !point) return true
    positions[id] = point
    return false
  })
  if (!missing.length) return positions

  const graph = new dagre.graphlib.Graph()
  graph.setGraph({ rankdir: 'LR', ranksep: 80, nodesep: 60 })
  graph.setDefaultEdgeLabel(() => ({}))
  // Prefix IDs so names such as "constructor" work with plain object lookups.
  for (const { id } of plan.cards) graph.setNode('#' + id, { width, height })
  for (const { source, target } of plan.edges) graph.setEdge('#' + source, '#' + target)
  dagre.layout(graph)
  const snap = (n: number) => Math.round(n / 20) * 20
  for (const { id } of missing) {
    const center = graph.node('#' + id)
    const x = snap(center.x - width / 2)
    let y = snap(center.y - height / 2)
    const taken = Object.values(positions)
    while (taken.some(([a, b]) => Math.abs(x - a) < width && Math.abs(y - b) < height)) {
      y += Math.ceil((height + 60) / 20) * 20
    }
    positions[id] = [x, y]
  }
  return positions
}

export type Filters = Record<string, string[]>
export type Settings = {
  theme: 'light' | 'dark' | 'system'
  filters: Filters
  hide: boolean
  locked: boolean
  mini: boolean
  drawerWidth?: number
  statusWidth?: number
  statusOpen?: boolean
  viewport?: Viewport
}
export function settingsFor(key: string): Settings {
  const defaults: Settings = { theme: 'system', filters: {}, hide: false, locked: false, mini: false }
  try {
    return { ...defaults, ...JSON.parse(localStorage.getItem(key) || '{}') }
  } catch {
    return defaults
  }
}

export function properties(card: Card, config: Config): Filters {
  const props: Filters = { badges: card.badges }
  if (!card.placeholder) {
    props.status = [card.status]
    props.completion = [config.statuses[card.status].completed ? 'Complete' : 'Incomplete']
  }
  for (const [field, value] of Object.entries(card.fields)) props['field.' + field] = [String(value)]
  return props
}

export function filterGroups({ cards, config }: Plan) {
  const labels = (entries: Record<string, Label>) =>
    Object.entries(entries).map(([value, { label }]) => ({ value, label }))
  return [
    { key: 'status', title: 'Status', options: labels(config.statuses) },
    {
      key: 'completion',
      title: 'Completion',
      options: ['Complete', 'Incomplete'].map((value) => ({ value, label: value })),
    },
    { key: 'badges', title: 'Badges', options: labels(config.badges) },
    ...Object.entries(config.fields).map(([key, field]) => {
      const values = cards.flatMap((c) => (Object.hasOwn(c.fields, key) ? [String(c.fields[key])] : []))
      return {
        key: 'field.' + key,
        title: field.label,
        options: [...new Set(values)].sort().map((value) => ({ value, label: value || '(empty)' })),
      }
    }),
  ].filter((group) => group.options.length)
}

export function matches(card: Card, config: Config, filters: Filters) {
  const props = properties(card, config)
  return Object.entries(filters).every(([key, choices]) =>
    choices.some((value) => props[key]?.includes(value)),
  )
}

export function searchText(card: Card, config: Config) {
  return [
    card.id,
    card.title,
    card.description,
    ...Object.values(properties(card, config)).flat(),
    config.statuses[card.status]?.label,
    ...card.badges.map((b) => config.badges[b].label),
  ]
    .join(' ')
    .toLowerCase()
}
