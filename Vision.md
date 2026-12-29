# A live map of project dependencies

I use the map during planning sessions to track progress across a multi-year
project, spot blockers and decide what can start next. GitHub Projects
remains the place where the team tracks individual tasks.

## Edit the plan in VS Code

I edit project.yaml in VS Code and keep the interactive map open beside it.
Each deliverable needs a unique ID (the YAML key), a title and a description.
Every project uses depends_on for the list of direct prerequisite IDs.
If there are none, I can omit the field or write depends_on: [].
Descriptions support Markdown. YAML comments stay off the map.

```yaml
# yaml-language-server: $schema=./project.schema.json
approval:
  title: Security approval
  description: Obtain written approval for the release.
  status: blocked  # Review scheduled for Friday
  badges: [external]

release:
  title: Production release
  description: |
    Deploy the approved build.
    See **GitHub issue #142** for the checklist.
  depends_on: [approval]
  owner: Release team
  effort_days: 3
  rollback_ready: true
```

## Choose what each card shows

I customise `project.schema.json` to change the cards without editing code.
A collapsed card shows the ID and title. Expanding it reveals the description.

- I can add optional text, number or boolean fields, such as the owner,
  estimated effort or whether a rollback plan is ready.
- For each field, I choose where it appears. I use the custom schema setting
  `x-show-in` to select `collapsed`, `expanded` or `both`. Missing fields stay hidden.
- I can define status values and colours. The card spells out the status
  so I can read it even when colours are hard to distinguish.
- I define each badge once in the schema with an ID, label and colour.
  For example, `external` displays an amber badge labelled “External review”.
  I can assign several badge IDs to a deliverable and show them in either view.

## Get feedback as I edit

The Red Hat YAML extension checks syntax and uses the schema to suggest
fields, status values and badge IDs. A local Python tool generates a separate
schema of valid dependency IDs on save. My schema references it so VS Code
can suggest IDs without the tool rewriting my settings.

On save, the tool checks for duplicate IDs, missing dependencies and cycles.
If a check fails, I see what to fix alongside the last valid map.
Otherwise, the browser updates immediately without losing my place.
I can review the plan and schema changes in Git after the session.

## Explore the map

An arrow from approval to release means the release needs approval first.
I can select either card to trace prerequisites and see what a delay affects.
I can filter out completed work and highlight chains of unfinished work.

I can pan, zoom and move cards. The layout stays put until I rearrange it.
Exploring the map never changes the YAML file.

## First version

Python watches the local files, validates the plan and uses NetworkX to
analyse dependencies. React Flow draws the map and ELK.js arranges the cards.
The tool runs locally without a database, sign-in or browser editor.

