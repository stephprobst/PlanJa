# PlanJa user guide

## Open the demo

The demo follows a software release from design to deployment. After
[installing PlanJa from PyPI](../README.md#install-planja), run

```sh
planja init demo
planja run demo
```

If you already created the demo, just run `planja run demo`. Keep the map
open in your browser and [`demo/project.yaml`](../examples/project.yaml)
open in your editor.

Click **Deploy to production**. Under **Depends on**, follow the link to
**Security review** to see what still needs approval. Press **Esc** to close the drawer.

If you use VS Code, install the **YAML** extension by Red Hat. Keep the
first line of each YAML file so the editor can suggest fields and card IDs.

## Edit a plan with Codex or GitHub Copilot

For a new project, run `planja init --agents launch`. You can add `--empty`
to skip the sample cards. For an existing project, run
`planja agents install launch` instead. Replace `launch` with your project
folder or leave it out if you are already there.

Commit `AGENTS.md` and `.agents/skills/planja/SKILL.md` alongside the plan.
The first file points agents to the skill. The skill explains how to use
your settings and check changes. Try asking the agent to “Add a support
briefing before Release and keep its other prerequisites.”

If your Copilot client uses `.github/copilot-instructions.md`, add
`--copilot` to include that file too. Copilot looks for it at the repository
root. If the plan is in a subfolder, point your root instructions to the
skill in that folder.

After upgrading PlanJa, run `planja agents update launch`. Include
`--copilot` again to refresh the Copilot file. PlanJa keeps instructions
outside the `<!-- planja:start -->` and `<!-- planja:end -->` markers.
Put team rules there. If you edit the skill itself, PlanJa stops before
replacing it.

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
[`demo/config.yaml`](../examples/config.yaml), add this entry under
`fields`, aligned with `owner`.

```yaml
  phase:
    type: string
    label: Launch phase
    options: [Pilot, Rollout]
    show_in: drawer
```

Save the settings. In `project.yaml`, add `phase: Pilot` below
`owner: Dana` at the same indentation. Save and click the briefing to see
**Launch phase** in the drawer. You can now filter by **Pilot**. Change
`show_in` to `both` to show the phase on the card too.

### When to run `planja schema`

Your editor uses two schema files to suggest fields, allowed values and
card IDs. `planja init` creates these files, and `planja run` updates them
automatically when you save valid changes to `project.yaml` or `config.yaml`.

If you add `phase` while PlanJa is stopped, save `config.yaml` and run
`planja schema demo` from the folder that contains `demo`. This refreshes
suggestions without opening the map. In VS Code, press **Ctrl+Space**
after `phase: ` in `project.yaml` to see `Pilot` and `Rollout`.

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

PlanJa saves annotations under `_annotations` in `layout.yaml`. The `x` and
`y` coordinates mark the top left corner. **Auto layout** moves only cards.
Annotations stay visible when you filter cards and appear in both PNG
and HTML exports. Check them before sharing a filtered map.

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

## Review earlier meetings

If you use Git, commit `project.yaml`, `config.yaml`, `layout.yaml` and
`status.md` together after each meeting. PlanJa saves card positions in
`layout.yaml` when you move cards in the browser.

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
