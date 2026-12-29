# PlanJa

Open a local YAML project as an interactive dependency map.

## Run from this checkout

Use Python 3.12 or later, uv and Node.js 22.12 or later. Run these commands
from the repository root.

```sh
npm ci --prefix frontend
npm run build --prefix frontend
uv sync --locked
uv run planja init demo
uv run planja run demo
```

Open `demo/project.yaml` in your editor. Save a change to update the map.
Press Ctrl+C in the terminal to stop the server.
