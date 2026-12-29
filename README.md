# PlanJa

[![CI](https://github.com/stephprobst/PlanJa/actions/workflows/ci.yml/badge.svg)](https://github.com/stephprobst/PlanJa/actions/workflows/ci.yml)
[![Python coverage](.github/coverage.svg)](#run-the-checks)

PlanJa opens a local YAML file as an interactive dependency map. Edit the
file in your editor and keep the map open beside it.

## Install and open your first map

Use Python 3.12 or later and [uv](https://docs.astral.sh/uv/). Start by
[building the wheel from source](#build-from-source). Open a terminal in
the repository root and install the wheel from `dist`.

```sh
uv tool install ./dist/planja-0.1.1-py3-none-any.whl
planja init demo
planja run demo
```

Installation may need an internet connection. Once installed, PlanJa works
offline. The wheel requires exact versions of its Python dependencies.
You do not need Node.js or an account to use it. If you already installed
PlanJa with uv, add `--reinstall` after `uv tool install` to replace it.

Open `demo/project.yaml` in your editor. Change the title of `Review` and
save the file. The browser updates the card in place. Press **Ctrl+C** in
the terminal to stop the server. Next time, run `planja run demo` again.

## Open a private session

Each run opens a new private link on this computer. The browser removes
the key from the address bar and keeps it in the tab so you can reload.
If the browser does not open, or you use `--no-browser`, copy the full
link from the terminal, including the part after `#`.

Keep the link private. Anyone who can reach the local server and has the
link can view the plan and its history and move cards. Press **Ctrl+C**
to end the session and close the tab when you finish. Start PlanJa again
to get a new link. Old links and bookmarks cannot open a new session.

If you find a security issue, [report it privately](SECURITY.md).

## Choose a command

Each command accepts a folder path. Omit it to use the current folder.
Use `planja --help` or `planja run --help` for help.

| Command | When to use it |
| --- | --- |
| `planja init demo` | Create the six examples, settings and two local editor schemas. Add `--empty` to start with an empty project. Existing target files stop the command before it writes anything. |
| `planja run demo` | Start the server on this computer and open your browser. Use `--no-browser` to open the printed address yourself or `--port 8766` if the default port is busy. |
| `planja validate demo` | Check the plan, settings, layout and project notes without changing files. Warnings are allowed. Errors return a nonzero exit code. |
| `planja schema demo` | Update the two editor schemas without starting the server. The running server updates them automatically after valid edits. |

## Edit your plan

Use UTF-8 and YAML 1.2. Keep the schema comment on the first line. To start
with an empty project, replace the `{}` in `project.yaml` with your entries.

```yaml
# yaml-language-server: $schema=./project.schema.json
Review:
  title: Approve the design
  description: |
    - [x] Share the design
    - [ ] Collect feedback
  owner: Alice
  status: active
Release:
  title: Publish the release
  description: Deploy the approved build.
  owner: Ben
  depends_on: [Review]
```

The arrow goes from **Review** to **Release**. List only direct prerequisites.
You can refer to an ID before you define it. A dashed card marks the gap.
Circular dependencies are allowed. Changing one status leaves every other
status unchanged.

- Start an ID with a letter. Use English letters, digits, underscores and
  hyphens. Quote YAML keywords such as `"true"`. IDs ignore case, so
  `Review` and `review` refer to the same card.
- Give each card a title and description. The example settings also require
  an owner. Field names, statuses, badge IDs and option values match exactly.
- Use Markdown for notes, tables, code, task lists and links. Tasks are
  read-only in the drawer. PlanJa ignores raw HTML and images. Only HTTP
  and HTTPS links open when you click them.

### Get suggestions in VS Code

Install **YAML** by Red Hat. Keep `config.schema.json` and
`project.schema.json` beside their YAML files. Press **Ctrl+Space** on a
new indented line, after `status: `, or between the brackets in
`depends_on: []`. If suggestions are stale, save both YAML files and run
`planja schema` in the project folder. Use `planja validate` for checks
that need both files.

### Adapt the cards

Start with the [example settings](examples/config.yaml). In `config.yaml`,
set positive pixel values for `card.width` and `card.height`. Choose a
`default_status` from `statuses`. Give each status and badge a label and
a quoted six-digit hex color such as `"#2563EB"`. Mark finished statuses
with `completed: true` to use the completion filter. List badge IDs on a
card with `badges: [external, risk]`.

Define extra fields under `fields` in display order. For example, add this
entry alongside `owner` and use `region: North` on a deliverable.

```yaml
  region:
    type: string
    label: Region
    options: [North, South]
    show_in: drawer
```

Choose `string`, `number`, `boolean` or `url`. Use `required: true` to
require a field. Limit choices with `options` of the same type. Set `label`
to change the displayed name and `unit` to add text such as `days`.
Visibility defaults to `both`. Use `card`, `drawer` or `hidden` to limit
where a value appears. Click a `url` field on a card or in the drawer to
open it in a new tab. Hidden fields still work in searches and filters.
Keep `id`, `title`, `description`, `status`, `badges` and `depends_on`
for PlanJa.

## Explore the map

- Hover over a card. Blue marks its direct prerequisites and green marks
  the cards that depend on it. Click to open its details. Press **Esc**
  or click the canvas to close them.
- Drag the drawer’s left edge to change its width. You can also focus the
  edge with **Tab** and use the left and right arrow keys. Double-click
  the edge to reset it. The browser remembers the width for this project.
- Press **Ctrl+K** to search. Select a result to center it and read its
  notes. If filters hide it, you can clear them when you open it.
- In **Filters**, choose any number of values. A card must match at least
  one value in each group you use. Dim other cards or hide them and their
  arrows.
- Drag the canvas to pan. Scroll to zoom. Use **Fit map** to find all
  visible cards. The browser remembers the view, filters and theme for
  each project at the same local address.
- Drag a card to move it. **Lock layout** prevents accidental moves.
  **Auto layout** replaces all positions, including hidden cards, after
  you confirm.

## Keep meeting notes

Choose **Status** to open the left drawer. Create an optional UTF-8 file
named `status.md` beside `project.yaml`. Edit it in your text editor.
The drawer updates when you save. For example, you could write

```markdown
## Release review

The pilot is **on track**. We agreed to start with two partners.

- [x] Confirm the scope
- [ ] Review the rollback plan on Friday
```

Drag the right edge to resize the drawer. The browser remembers its width
and whether you left it open. On narrow screens, opening a card temporarily
hides the notes. Close the card to see them again.

## Review earlier meetings

With Git installed, commit `project.yaml`, `config.yaml`, `layout.yaml`
and `status.md` together after a meeting. Include the layout to keep the
exact card positions. PlanJa reads local commits and leaves your working
files and Git branch in place.

- Open **Live · Working files** to pick a commit by local date, time,
  last seven characters of its hash or commit message. The list shows
  changes to those four files on the current branch. Merged changes
  appear at the merge commit. The picker appears once Git has a matching
  commit. Reload the page if you just created the repository.
- Use the arrows to step back or forward. You can search, filter, zoom
  and open either drawer. Card positions are read-only. PlanJa calculates
  missing positions for this view without saving them.
- Choose **Back to live** to see your current files, including uncommitted
  edits. If an older plan is missing a required file or has invalid YAML,
  you can skip that commit with the arrows.

## Share a copy

Open **Export…** and choose a format.

- **PNG** saves an image of the whole map without the controls or drawer.
- **Standalone HTML** saves an interactive, read-only copy. Open the file
  in a browser with JavaScript enabled. You can search, filter, zoom and
  open details offline without installing PlanJa. Later edits to your
  project do not change the copy. To share meeting notes, select
  **Include project status in HTML** before choosing **Standalone HTML**.
  This includes the entire status file, even when you hide some cards.

You can export an earlier meeting the same way. The filename includes the
end of the commit hash. The copy contains only the version you selected.

Both formats include dimmed cards. Use **Hide others** to leave cards out.
The HTML file includes the notes, links and details of every included card.
Check these before sharing. Fields set to `hidden` and their filters are
omitted from the HTML file.

## Fix a problem

If a save breaks the plan, read the message above the map. Check the named
file and line for indentation, duplicate IDs, missing fields or invalid
values. Save again. The last valid map stays visible while you edit.

PlanJa stores positions in `layout.yaml`, separately from the plan. Each
line gives an ID and the top-left coordinates, for example `Review: [720, 0]`.
Renaming an ID creates a new position. Unused entries stay until you run
**Auto layout**.

If a layout save fails, check folder permissions. If another tab changed
the file, reload the map before moving the card again. For a broken layout,
fix the reported line or stop the server, move `layout.yaml` to a backup
and restart. The browser will arrange the cards again. Restore the backup
if you need the original positions.

## Build from source

Use Node.js 22.12 or later for the frontend. From the repository root, run
the following commands in order. The wheel includes the compiled map.

```sh
npm ci --ignore-scripts --prefix frontend
npm run build --prefix frontend
uv sync --locked
uv build --no-build-isolation
```

The wheel is now in `dist`. [Install it and open your first map](#install-and-open-your-first-map).
To work from the checkout, use `uv run planja` in place of `planja`. Repeat
the frontend build after changing browser code.

## Run the checks

GitHub Actions builds the frontend and Python package on Linux for pushes
and pull requests to `develop` and `main`. On pull requests it checks new
package versions in `uv.lock` and `frontend/package-lock.json` against
GitHub’s reviewed security advisories. Any matching advisory fails the
check, regardless of severity. Dependabot still monitors existing versions.
Dismissing an alert in the repository does not change this check.

To run the Python checks and update the coverage badge locally, run

```sh
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked ty check
uv run --locked coverage run -m pytest
uv run --locked python scripts/coverage_badge.py
```

The badge measures Python statements in `src/planja`. Include
`.github/coverage.svg` in your commit if the percentage changes.
CI checks it against the test results.

When updating dependencies, keep the direct and
indirect runtime versions in `pyproject.toml` in sync with `uv.lock`.
Wheel installers use the versions in `pyproject.toml`. Review the licenses
and run `uv run python scripts/notices.py` to update the bundled notices.

PlanJa uses the [MIT license](LICENSE). Keep the [third-party notices](THIRD_PARTY.md)
with copies of the app.
