---
name: planja
description: Use when reviewing or editing PlanJa deliverables, dependencies, settings, meeting notes or map annotations.
---

# Edit a PlanJa project

Read `config.yaml` and `project.yaml` together. Change only what the user
requests. Preserve comments, formatting and schema headers.

- In `project.yaml`, each top-level key is a deliverable ID. Replace `{}`
  for the first card. Use `[A-Za-z][A-Za-z0-9_-]*` and quote IDs like
  `"true"`. IDs ignore case. Keep their spelling when editing titles.
- Give each card a nonblank `title`, a Markdown `description` and all
  required fields. Match names, types and options in `config.yaml` exactly.
  Use one configured ID for `status` and a list of IDs for `badges`.
  Omitted status uses `default_status`. Never infer completion from
  checkboxes or dependencies.
- List only direct prerequisites. Under `Release`, `depends_on: [Review]`
  draws Review → Release. Keep other prerequisites when adding one.
  Cycles are allowed. Missing IDs produce placeholders and warnings.
  Check references before removing or renaming an ID.
- Keep meeting notes in `status.md`. Leave `layout.yaml` alone unless
  asked to edit card positions or `_annotations` (text and boxes).
  Annotations remain visible in filtered PNG and HTML exports. HTML can
  also include notes. Git history and HTML snapshots are read-only.
- Run `planja validate` in the project folder. Check arrow directions
  against the request and report changes, errors and warnings. When
  `planja run` is stopped, use `planja schema` after ID or settings changes to
  refresh editor suggestions. Never edit generated schemas by hand.
