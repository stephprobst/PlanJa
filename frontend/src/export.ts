import { getNodesBounds, type Node } from '@xyflow/react'
import { toCanvas } from 'html-to-image'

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
    skipFonts: true,
    filter: (node) => !node.classList?.contains('react-flow__edges'),
    style: { transform: `translate(${x}px, ${y}px)` },
  })
  ctx.drawImage(cards, 0, 0)
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve))
  if (!blob) throw new Error('Empty image')
  const link = document.createElement('a')
  link.download = name + '.png'
  link.href = URL.createObjectURL(blob)
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}
