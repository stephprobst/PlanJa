import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { build } from 'vite'

// Both the browser and CLI fill in the same self-contained, offline viewer.
const { output } = await build()
const scripts = output.filter((item) => item.type === 'chunk')
const styles = output.filter((item) => item.fileName.endsWith('.css'))
if (scripts.length !== 1 || styles.length !== 1) throw new Error('Expected one script and one stylesheet')
const script = scripts[0].code
const css = styles[0].source
// Read licence headers before minification strips them from the shipped code.
const modules = Object.entries(scripts[0].modules)
  .filter(([id, info]) => info.renderedLength && !id.startsWith('\0') && id.includes('/node_modules/'))
  .map(([id]) => id)
execFileSync('uv', ['run', '--no-project', 'python', '-m', 'scripts.notices', scripts[0].fileName], {
  cwd: '..', input: JSON.stringify(modules), stdio: ['pipe', 'inherit', 'inherit'],
})
const license = readFileSync('../LICENSE', 'utf8')
const notices = readFileSync('../THIRD_PARTY.md', 'utf8')
if (/<\/script/i.test(license + notices)) throw new Error('Review embedded HTML in the licence notices')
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
<script type="text/plain" id="licenses">${license}\n${notices}</script>
</body>
</html>`
writeFileSync('../src/planja/static/standalone.html', html)
