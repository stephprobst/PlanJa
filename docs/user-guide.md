# PlanJa user guide

## Open the demo

The demo follows a software release from design to deployment. After
[installing PlanJa from PyPI](getting-started.md), run

```sh
planja init demo
planja run demo
```

If you already created the demo, just run `planja run demo`. Keep the map
open in your browser and [`demo/project.yaml`](https://github.com/stephprobst/PlanJa/blob/main/examples/project.yaml)
open in your editor.

Click **Deploy to production**. Under **Depends on**, follow the link to
**Security review** to see what still needs approval. Press **Esc** to close the drawer.

If you use VS Code, install the **YAML** extension by Red Hat. Keep the
first line of each YAML file so the editor can suggest fields and card IDs.

## Work with a coding agent

Run `planja init --agents` for a new plan or `planja agents install` in
an existing project folder. Commit `AGENTS.md` and
`.agents/skills/planja/SKILL.md` with the plan to share the instructions.
After upgrading PlanJa, refresh them with `planja agents update`.

## Add a deliverable

Suppose the support team needs a briefing before you deploy. Add this
card at the end of `project.yaml`, with `Briefing` at the left margin.

```yaml
Briefing:
  title: Brief the support team
  description: |
    - [x] Draft the release notes
    - [ ] Walk through the rollback plan
  owner: Dana
  status: active
  depends_on: [API]
```

Under `Release`, replace the existing `depends_on` line to make the
briefing a prerequisite alongside the review and migration.

```yaml
  depends_on: [Review, Migration, Briefing]
```

Save the file. Select **Fit map** if the new card is out of view. Hover
over the briefing to trace **API → Briefing → Release**. Arrows point from
a prerequisite to the work that needs it. Use card IDs in `depends_on` so
you can change titles without breaking links.

When Dana finishes, change `[ ]` to `[x]` in the file. The card still says
**In progress** until you change its status from `active` to `done`.

If a save introduces an error, PlanJa keeps the last valid map on screen.
Check the message above the map, fix the file and save again.

## Adapt the cards

To filter work by launch phase, define a custom field. In
[`demo/config.yaml`](https://github.com/stephprobst/PlanJa/blob/main/examples/config.yaml), add this entry under
`fields`, aligned with `owner`.

```yaml
  phase:
    type: string
    label: Launch phase
    options: [Pilot, Rollout]
    show_in: drawer
```

Save `config.yaml`. In `project.yaml`, add `phase: Pilot` below
`owner: Dana` at the same indentation. Save and click the briefing to see
**Launch phase** in the drawer. You can now filter by **Pilot**. Set
`show_in` to `both` to show the phase on the card too.

In VS Code, press **Ctrl+Space** after `phase: ` to see the available
options. If you edited the settings while PlanJa was stopped, run
`planja schema demo` to refresh the suggestions.

### Set a card background by status

In `config.yaml`, add `background_color` to any entry under `statuses`.
Use a quoted six-digit hex colour. The demo gives every card marked
**Done** a light green background.

```yaml
  done:
    label: Done
    color: "#15803D"
    background_color: "#DCFCE7"
    completed: true
```

![The Done card is light green. The In progress card uses the theme’s white background.](status-background.png)

`color` controls the status label. Omit `background_color` to use the
theme’s card background.

## Add text and boxes to the map

Unlock the layout if needed. Use the two icons beside the lock.

- **Add text** (T). Click the map and type. Press **Enter** for each new
  line. Click outside the text or press **Ctrl+Enter** to save. Double-click
  the text to edit it. Press **Esc** to cancel an edit.
- **Draw box** (rectangle). Drag from one corner to the opposite corner.
  Drag the outline to move it or a corner to resize it. You can still
  select and move cards inside the box.

Drag text to move it. Select text or a box outline to change its colour,
adjust the font size or line width, or delete it. To delete the selection,
press **Delete** or click the bin. Click **Undo** to restore it before
you or someone else changes the layout again.

**Auto layout** moves only cards. Annotations stay visible when you
filter cards and appear in PNG and HTML exports. Check them before
sharing a filtered map.

![A box around three release checks and a handwritten reminder beside it](annotations.png)

## Keep meeting notes

Create `demo/status.md` and open **Status** in the browser. Try a short
update that records what the team decided and who will follow up.

```markdown
## Friday release

**At risk.** We still need security approval.

- [x] Dana briefed Support.
- [ ] Alice will confirm approval by Thursday noon.

**Decision** — Delay the release by one week if approval comes in late.
```

## Share an offline map

To save an interactive, read-only copy of the demo, run

```sh
planja export demo --output plan.html
```

Send `plan.html` to anyone who needs the map. They can open it in a browser
without installing PlanJa or connecting to the internet.

The command includes **all cards, annotations and the full contents of
`status.md`** when present. Review them before sharing. Fields marked
`show_in: hidden` stay out of the file. To share a filtered map or leave
out the notes, use **Export → Standalone HTML** in the browser.

Omit `demo` to export the current folder. Use `--output` or `-o` to choose
a file ending in `.html` or `.htm`. The command replaces that file if it
exists. If you specify a symbolic link, PlanJa checks the target's extension
and updates the target. The link stays in place.

Opening the copy fills in any missing card positions without changing
the project.

## Review earlier meetings

If you use Git, commit `project.yaml`, `config.yaml`, `layout.yaml` and
`status.md` together after each meeting.

Once you have a commit, reload the map. Open **Live · Working files**
and pick a meeting to see the plan and notes as they were. Select
**Back to live** to return to your edits.

## Start your own project

Press **Ctrl+C** to stop the demo. To start with an empty map, run

```sh
planja init --empty launch
planja run launch
```

In `launch/project.yaml`, keep the first line and replace `{}` with your
first card. You can reuse the briefing above. Leave out `depends_on`
until you have a prerequisite to link to.
