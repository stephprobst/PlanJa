import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { build } from 'vite'
import tailwind from 'tailwindcss/package.json' with { type: 'json' }

// Both the browser and CLI fill in the same self-contained, offline viewer.
const { output } = await build()
const scripts = output.filter((item) => item.type === 'chunk')
const styles = output.filter((item) => item.fileName.endsWith('.css'))
if (scripts.length !== 1 || styles.length !== 1) throw new Error('Expected one script and one stylesheet')
const script = scripts[0].code
const css = styles[0].source
const license = readFileSync('../LICENSE', 'utf8')
// Rollup sees JavaScript imports, but Tailwind enters the viewer through CSS.
const jsNotices = readFileSync('../.cache/frontend-js.txt', 'utf8')
const tailwindFile = new URL('LICENSE', import.meta.resolve('tailwindcss/package.json'))
const notices = `${jsNotices}

---

Name: ${tailwind.name}
Version: ${tailwind.version}
License: ${tailwind.license}
License Text:
===

${readFileSync(tailwindFile, 'utf8')}`
mkdirSync('../docs/licenses', { recursive: true })
writeFileSync('../docs/licenses/frontend.txt', notices)
const font = readFileSync('src/excalifont/LICENSE', 'utf8')
const credits = (notices + '\n\n' + font).replace(/<\/script/gi, '<\\/script')
const licenses = `<script type="text/plain" id="licenses">${credits}</script>`
const index = '../src/planja/static/index.html'
writeFileSync(index, readFileSync(index, 'utf8').replace('</body>', () => licenses + '\n</body>'))
const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; base-uri 'none'">
<title>PlanJa</title>
<style>${css}</style>
</head>
<body>
<div id="root"></div>
<noscript>Enable JavaScript to explore this map.</noscript>
<script type="application/json" id="planja-data"><!--PLANJA_DATA--></script>
<script type="module">${script.replace(/<\/script/gi, '<\\/script')}</script>
<script type="text/plain">${license}</script>
${licenses}
</body>
</html>`
writeFileSync('../src/planja/static/standalone.html', html)
