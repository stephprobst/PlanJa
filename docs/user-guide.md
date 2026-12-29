# PlanJa user guide

## Create your first plan

After [installing PlanJa](../CONTRIBUTING.md#install-from-source), run

```sh
planja init --empty launch
planja run launch
```

PlanJa opens an empty map in your browser. In your text editor, open
`launch/project.yaml`. Keep the first line and replace `{}` with this plan.

```yaml
Review:
  title: Security review
  description: Check the release before launch.
  owner: Alice
  status: active

Release:
  title: Deploy to production
  description: Roll out the approved version.
  owner: Cara
  depends_on: [Review]
```

Save the file. The arrow points from **Review** to **Release** because
the release needs the review. Add more cards the same way, listing only
their direct prerequisites in `depends_on`.

Edit the file to change a card. Drag the card in the browser to move it.
PlanJa saves positions separately in `layout.yaml`. If an edit breaks the
plan, the last valid map stays visible while you fix the error.

Press **Ctrl+C** in the terminal to stop PlanJa. Run `planja run launch`
to reopen the plan.

## Adapt the cards

Edit [`config.yaml`](../examples/config.yaml) to change fields, statuses
and badges. For example, under `fields` → `owner`, change `show_in: both`
to `show_in: drawer`. Save, then click a card to see its owner.

## Keep meeting notes

Create `status.md` beside `project.yaml`. Write your notes in Markdown
and select **Status** to see them alongside the map.

## Review earlier meetings

Commit `project.yaml`, `config.yaml`, `layout.yaml` and `status.md` together
in Git after each meeting. The history picker appears once Git has a commit
for the plan. Reload the page if you just created the repository.

Choose a commit to open a read-only view. Select **Back to live** to see
your latest edits.
