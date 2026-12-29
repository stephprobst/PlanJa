# PlanJa — Initial implementation specification

Use this checklist to build V1. Keep `vision.md` permanently. Remove this file
once the release checks pass and the README, code and tests cover the behaviour.
The examples below define a starting configuration. Keep them editable.

## 1. Create a runnable package

- [ ] Use one repository with `src/planja/`, `frontend/`, `tests/`, `examples/`,
  `pyproject.toml`, `README.md`, `LICENSE` and both planning documents.
- [ ] Use Python 3.12+, uv, Typer, FastAPI, Uvicorn, Pydantic and ruamel.yaml.
  Use watchfiles for changes, pytest for tests, Ruff for linting and formatting,
  and ty for type checks. Commit lockfiles.
- [ ] Build the frontend with Vite, strict TypeScript, React, React Flow,
  Tailwind CSS and Dagre. Bundle compiled assets and local schemas in the wheel.
  Users need no Node.js, database, account or network after installation.
- [ ] Keep functions small and typed. Prefer direct solutions. Keep the app
  runnable after each milestone. Avoid abstractions for hypothetical features.
- [ ] Provide the commands below. Each takes an optional directory argument
  that defaults to the current directory. Explain failures and return a nonzero
  exit code. Warnings alone do not fail a command.

| Command | Behaviour |
|---|---|
| `planja init` | Create the six examples below, configuration and both schemas. |
| `planja init --empty` | Create the same files with an empty project mapping (`{}`). |
| `planja run` | Start the local server, open the browser and watch the project. |
| `planja validate` | Check the files without starting a server or changing them. |
| `planja schema` | Refresh the local schemas without starting a server. |

Check all target files before initialising. If any would be overwritten, stop
and name the conflicts. Only replace files known to be generated on refresh.

**Check** — Install a wheel in a clean environment. Run `planja --help` and
start the local page. Confirm a second init leaves existing files unchanged.

## 2. Define the files and validation rules

- [ ] Read UTF-8 YAML 1.2 safely. Reject duplicate keys. Preserve field order.
  Project and configuration files belong to the user. Never rewrite them on save.
- [ ] Ship a static `config.schema.json`. Generate `project.schema.json` locally
  from the validated configuration and current IDs. Use relative schema paths.
  Create `layout.yaml` when positions first need saving.
- [ ] Use this `config.yaml` as the example. Values such as dimensions and
  colours are defaults that the user can change.

```yaml
# yaml-language-server: $schema=./config.schema.json
card:
  width: 280
  height: 160
default_status: planned
statuses:
  planned: {label: Planned, color: "#64748B"}
  active: {label: In progress, color: "#2563EB"}
  blocked: {label: Blocked, color: "#B45309"}
  done: {label: Done, color: "#15803D", completed: true}
badges:
  external: {label: External review, color: "#B45309"}
  risk: {label: High risk, color: "#B91C1C"}
fields:
  owner:
    type: string
    required: true
    show_in: both
  team:
    type: string
    options: [Platform, Operations]
    show_in: hidden
  effort_days:
    type: number
    label: Estimated effort
    unit: days
    show_in: drawer
  rollback_ready:
    type: boolean
    label: Rollback ready
    show_in: card
  issue:
    type: url
    label: GitHub issue
    show_in: drawer
```

- [ ] Require positive card dimensions, a defined default status and valid
  labels and colours. Treat omitted `completed` and `required` as false.
  A status can have any name. Only `completed` affects filtering.
- [ ] Support string, number, boolean and URL fields. Optional `options` limit
  values to a list of the declared type. Respect field order, labels and units.
  Use the field name if the label is absent. Default visibility to `both`.
  Reject unknown settings and clashes with reserved fields.
- [ ] Include this `project.yaml` in the example and use it in tests.

```yaml
# yaml-language-server: $schema=./project.schema.json
Design:
  title: Approve the design
  description: Agree on the release scope.
  owner: Alice
  team: Platform
  status: done
API:
  title: Publish the API
  description: Publish the agreed interface.
  owner: Ben
  team: Platform
  status: active
  depends_on: [design]
  effort_days: 5
Migration:
  title: Rehearse migration
  description: Verify the rollback procedure.
  owner: Cara
  team: Operations
  depends_on: [Design]
  rollback_ready: false
Review:
  title: Security review
  description: |
    Review the **production** configuration.
    - [x] Send the evidence
    - [ ] Obtain written approval
  owner: Alice
  status: blocked  # Review scheduled for Friday
  badges: [external, risk]
  depends_on: [API]
  issue: https://github.com/example/project/issues/142
Release:
  title: Deploy to production
  description: Deploy the approved build.
  owner: Cara
  team: Operations
  depends_on: [Review, Migration]
Verify:
  title: Verify the release
  description: Check service health after deployment.
  owner: Ben
  depends_on: [Release]
```

- [ ] Reserve the YAML key as the ID and `title`, `description`, `depends_on`,
  `status` and `badges` as built-in fields. Require only the ID, title and
  description by default. This example additionally requires `owner`.
- [ ] Match IDs against `^[A-Za-z][A-Za-z0-9_-]*$`. Quote YAML keywords such
  as `"true"` when used as IDs. Preserve spelling. Compare deliverable IDs
  case-insensitively everywhere, including layout lookups. Reject `API` and
  `api` as two definitions. Field names and configured options match exactly.
- [ ] Omitted `depends_on` and `badges` mean empty lists. Resolve badge and
  status IDs against the configuration. Apply the default status in memory.
  Do not hide false or zero values. Reject unknown fields and invalid types.
- [ ] Draw one arrow per distinct pair, from prerequisite to dependent.
  Accept cycles without warnings or special styling. Never compute readiness,
  infer completion or propagate status. An unknown prerequisite creates one
  dashed placeholder per missing ID and a warning. Replace it when defined.
- [ ] Generate field, status, badge, option and dependency suggestions for the
  Red Hat YAML extension. For dependency items, try `anyOf` with a known-ID
  enum and an ID-pattern string branch. Omit an empty enum. Verify suggestions
  in VS Code. A strict enum alone rejects valid case variants and future IDs.
  Keep semantic checks in Python. Never generate every case permutation.

**Check** — The example produces six cards and six arrows. `design` resolves
to `Design`. Test empty input mapping, omitted status, missing owner, bad field
types, duplicate IDs, cycles and placeholders. Check autocomplete offline.

## 3. Connect the editor and browser

- [ ] Bind to loopback only. Serve the compiled app and project data from the
  same origin. Restrict writes to layout data in the selected directory.
  Reject unexpected origins and paths. Serve no arbitrary local files.
- [ ] Watch the three YAML files. Combine bursts of save events, handle file
  replacement and ignore generated schemas and the app's own writes.
  Validate configuration and plan together. Refresh schemas when inputs change.
- [ ] Send change notifications through server-sent events. Fetch the latest
  snapshot over HTTP on startup, notification and reconnect. Include cards,
  edges, configuration, layout revision and diagnostics. Ignore stale replies.
- [ ] Keep the last valid map visible on invalid input. Show the file, field,
  line when available and a suggested correction. On first load, show errors
  without a graph if necessary. Recover automatically on the next valid save.
  A broken layout must never erase the plan or overwrite the broken file.

**Check** — Edit a title, introduce invalid YAML, then fix it. Confirm the
browser recovers without a refresh and without moving existing cards.

## 4. Build the map and drawer

- [ ] Target desktop Edge and Chrome. Use a restrained light and dark theme.
  Follow the system preference by default and offer an override. Bundle assets
  locally. Do not fetch remote fonts, images, analytics or scripts.
- [ ] Give every card the configured dimensions. Reserve fixed positions for
  ID, title, status and badge pills. Use readable text alongside colour.
  Truncate overflow with an ellipsis and make full values accessible.
- [ ] Render custom fields in configuration order. `card` and `drawer` limit
  placement, `both` shows the field in each view, `hidden` keeps it available
  for filtering without displaying it. Skip absent values.
- [ ] Use smooth left-to-right arrows. Hover highlights direct prerequisites
  and direct dependents in different colours. Dim unrelated cards and arrows.
  On pointer exit, restore the clicked selection. No transitive highlighting.
- [ ] A click selects the card and opens a side drawer. Clicking another card
  updates it. Escape or a click on the canvas clears selection and closes it.
  Keep card sizes, coordinates and viewport stable when the drawer opens.
- [ ] Show the full title and description in the drawer. Support Markdown
  tables, read-only task lists, links and code blocks. Disable raw HTML and
  remote images. Allow only HTTP(S) links opened by the user. No GitHub API.
- [ ] Use Ctrl+K to search IDs, titles, descriptions and property values.
  Selecting a result centres the card and opens its drawer. Make hidden matches
  reachable by offering to clear conflicting filters.
- [ ] Filter by status, completion, badge and custom fields. Match any selected
  value within a field and all active fields together. Dim non-matches by
  default. In hide mode, remove them and their incident arrows from view.
  Preserve positions. Never invent links between remaining cards.
- [ ] Remember zoom, pan, filters and theme locally in the browser per project.
  Discard obsolete filters. Use standard controls for pan, zoom and fit view.
  Add fit selection and a toggleable minimap if simple with React Flow.

**Check** — Hover over Review. Only API and Release are its direct neighbours.
Select Review and inspect its notes. Test Escape, search and combined filters.
Confirm the drawer never changes positions and the plan file stays untouched.

## 5. Persist the layout

- [ ] Use Dagre for left-to-right placement. Snap to a 20-pixel grid and show
  subtle dots. Allow manual overlap. Keep the viewport separate from map
  coordinates. Store each card's top-left corner in `layout.yaml`.

```yaml
Design: [0, 100]
API: [360, 0]
Migration: [360, 220]
Review: [720, 0]
Release: [1080, 100]
Verify: [1440, 100]
```

- [ ] On first load, arrange all cards. On later loads, keep saved positions.
  Use automatic placement only for new cards. Ignore orphaned entries until
  an explicit Auto Layout clears them. Do not infer renames.
- [ ] On drop, send the ID, finite x/y coordinates and expected layout revision
  over HTTP. Serialise writes, compare the current file revision and save
  atomically. On conflict, preserve external edits, warn and offer reload.
  Report write failures without implying that changes were saved.
- [ ] Lock Layout prevents dragging. Keep navigation available. Auto Layout
  resets the entire graph, including filtered cards, and saves the result.
  Make this scope clear before replacing manual positions.

**Check** — Drag, reload, add a deliverable and verify old positions. Test
locking, overlaps, orphan retention, reset and two conflicting browser tabs.

## 6. Verify and distribute

- [ ] Add low-cost image exports. Start with PNG of the whole graph at its
  current positions, respecting filters and excluding controls and drawer.
  Add SVG or other formats only when the same tooling gives reliable output
  with little work. Check text, arrows, badges, cropping and offline use.
- [ ] Run focused pytest tests, Ruff and ty during development. Compile the
  TypeScript frontend after UI changes. Before release or after substantial UI
  changes, manually check the workflows above in one Chromium browser.
  No automated Playwright suite, cross-browser matrix or coverage quota in V1.
- [ ] Try a temporary 200-deliverable plan. Check pan, zoom, hover, filtering,
  save and reload for responsiveness. Keep the shipped example small.
- [ ] License PlanJa under MIT. Review exact locked direct and transitive
  dependencies, bundled code, fonts and icons for redistribution compatibility.
  Prefer permissive licences. Include required notices and licences in release
  artifacts. Resolve incompatible or unclear terms before distribution.
- [ ] Write a permanent README in plain English following ISO 24495-1:2023.
  Lead with installation and the first map. Explain the four commands,
  VS Code setup, configuration, common errors and how to recover a layout.
  Test the instructions with a clean install. Prepare for PyPI without publishing.
- [ ] Keep scheduling, progress counters, hierarchy, automatic status changes,
  collaboration, browser content editing and API integrations outside V1.
- [ ] Verify all milestones, move lasting guidance into README and tests,
  keep `vision.md` and remove this temporary specification.

**Release check** — Install the wheel without frontend tools. With the network
disconnected, initialise a project, validate it, run the map, edit a card,
save a position, restart and export. Verify that only intended files changed.
