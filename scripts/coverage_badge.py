"""Report Python statement coverage and refresh the README badge."""

from pathlib import Path

from coverage import Coverage

coverage = Coverage()
coverage.load()
percent = round(coverage.report(show_missing=True))
label = f"Python coverage: {percent}%"
svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="160" height="20" role="img" aria-label="{label}">
  <title>{label}</title>
  <rect width="160" height="20" rx="3" fill="#555"/>
  <path fill="#1565a5" d="M116 0h41q3 0 3 3v14q0 3-3 3h-41z"/>
  <g fill="#fff" font-family="Verdana,sans-serif" font-size="11" text-anchor="middle">
    <text x="58" y="14">Python coverage</text>
    <text x="138" y="14">{percent}%</text>
  </g>
</svg>
"""
Path(".github/coverage.svg").write_text(svg, encoding="utf-8", newline="\n")
