import { getNodesBounds, type Node } from '@xyflow/react'
import { toCanvas } from 'html-to-image'
import type { Layout, Plan, Settings } from './plan'

// Chromium can lose SVG paths and marker references inside a foreignObject.
// Paint the same curves behind the card layer using map coordinates.
function paintArrows(viewport: HTMLElement, ctx: CanvasRenderingContext2D) {
  for (const path of viewport.querySelectorAll<SVGPathElement>('.react-flow__edge-path')) {
    const style = getComputedStyle(path)
    ctx.globalAlpha = path.closest('.faded') ? 0.27 : 1
    ctx.strokeStyle = ctx.fillStyle = style.stroke
    ctx.lineWidth = parseFloat(style.strokeWidth)
    ctx.stroke(new Path2D(path.getAttribute('d')!))
    const length = path.getTotalLength()
    const tip = path.getPointAtLength(length)
    const previous = path.getPointAtLength(Math.max(0, length - 2))
    ctx.save()
    ctx.translate(tip.x, tip.y)
    ctx.rotate(Math.atan2(tip.y - previous.y, tip.x - previous.x))
    ctx.fill(new Path2D('M0 0 L-10 -5 L-10 5 Z'))
    ctx.restore()
  }
}

export async function exportMap(nodes: Node[], name: string) {
  const viewport = document.querySelector<HTMLElement>('.react-flow__viewport')!
  await document.fonts.ready
  const bounds = getNodesBounds(nodes)
  const width = Math.ceil(bounds.width + 140)
  const height = Math.ceil(bounds.height + 140)
  const ratio = Math.min(2, 15000 / Math.max(width, height), Math.sqrt(32000000 / (width * height)))
  const x = 70 - bounds.x
  const y = 70 - bounds.y
  const canvas = document.createElement('canvas')
  canvas.width = width * ratio
  canvas.height = height * ratio
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = getComputedStyle(document.body).backgroundColor
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.save()
  ctx.setTransform(ratio, 0, 0, ratio, ratio * x, ratio * y)
  paintArrows(viewport, ctx)
  ctx.restore()
  const cards = await toCanvas(viewport, {
    width,
    height,
    pixelRatio: ratio,
    // The annotation font is already inlined in the application stylesheet.
    fontEmbedCSS: Array.from(document.querySelector<HTMLLinkElement>('link[rel="stylesheet"]')!.sheet!.cssRules)
      .filter((rule) => rule instanceof CSSFontFaceRule)
      .map((rule) => rule.cssText)
      .join('\n'),
    filter: (node) => !node.classList?.contains('react-flow__edges') && !node.classList?.contains('edit-only'),
    style: { transform: `translate(${x}px, ${y}px)` },
  })
  ctx.drawImage(cards, 0, 0)
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve))
  if (!blob) throw new Error('Empty image')
  download(blob, name + '.png')
}

function download(blob: Blob, filename: string) {
  const link = document.createElement('a')
  link.download = filename
  link.href = URL.createObjectURL(blob)
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}

export type ExportFormat = 'png' | 'html'
export type Standalone = { plan: Plan; settings: Settings }

function snapshot(
  plan: Plan,
  positions: Layout,
  visible: Set<string>,
  settings: Settings,
  includeStatus: boolean,
): Standalone {
  // Copy only the displayed data. The live snapshot also contains unused
  // positions, diagnostics, field options and references to hidden cards.
  const { card, statuses, badges } = plan.config
  const fields = Object.fromEntries(
    Object.entries(plan.config.fields)
      .filter(([, field]) => field.show_in !== 'hidden')
      .map(([key, { type, label, unit, show_in }]) => [key, { type, label, unit, show_in }]),
  )
  const cards = plan.cards
    .filter((c) => visible.has(c.id))
    .map((c) => ({
      id: c.id,
      title: c.title,
      description: c.description,
      status: c.status,
      badges: c.badges,
      placeholder: c.placeholder,
      fields: Object.fromEntries(Object.entries(c.fields).filter(([key]) => Object.hasOwn(fields, key))),
    }))
  const filters = Object.fromEntries(
    Object.entries(settings.filters).filter(([key]) =>
      !key.startsWith('field.') || Object.hasOwn(fields, key.slice(6)),
    ),
  )
  return {
    plan: {
      name: plan.name,
      statusMarkdown: includeStatus ? plan.statusMarkdown : null,
      config: { card, statuses, badges, fields },
      cards,
      edges: plan.edges.filter(({ source, target }) => visible.has(source) && visible.has(target)),
      annotations: plan.annotations,
      layout: Object.fromEntries(cards.map(({ id }) => [id, positions[id]])),
      project: '',
      revision: '',
      layoutValid: true,
      diagnostics: [],
    },
    settings: {
      theme: settings.theme, filters, hide: settings.hide, locked: true, mini: false,
      statusOpen: includeStatus,
    },
  }
}

export async function exportHtml(
  plan: Plan,
  positions: Layout,
  visible: Set<string>,
  settings: Settings,
  includeStatus: boolean,
) {
  const data = snapshot(plan, positions, visible, settings, includeStatus)
  const response = await fetch('/standalone.html')
  if (!response.ok) throw new Error('Missing offline viewer')
  const template = await response.text()
  // Even inside a JSON script block, an HTML parser recognizes a closing tag.
  const json = JSON.stringify(data).replaceAll('<', '\\u003c')
  const html = template.replace('<!--PLANJA_DATA-->', () => json)
  download(new Blob([html], { type: 'text/html;charset=utf-8' }), plan.name + '.html')
}
