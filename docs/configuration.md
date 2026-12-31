# Configuration

Use `config.yaml` to set card sizes, statuses, badges and custom fields.
Use `project.yaml` to describe each deliverable and list its prerequisites
under `depends_on`.

## Adapt the cards

To filter the [demo](getting-started.md#try-the-example) by launch phase,
open [`demo/config.yaml`](https://github.com/stephprobst/PlanJa/blob/main/examples/config.yaml).
Add this entry under `fields`, aligned with `owner`.

```yaml
  phase:
    type: string
    label: Launch phase
    options: [Pilot, Rollout]
    show_in: drawer
```

Save `config.yaml`. Find `API` in `demo/project.yaml`. Add `phase: Pilot`
below `owner: Ben` at the same indentation. Save the file and select
**Publish the API** to see **Launch phase** in the details. You can now
filter by **Pilot**. Set `show_in` to `both` to show the phase on the card too.

In VS Code, press **Ctrl+Space** after `phase: ` to see the available
options. If you edited the settings while PlanJa was stopped, run
`planja schema demo` to refresh the suggestions.

## Set a card background by status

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
