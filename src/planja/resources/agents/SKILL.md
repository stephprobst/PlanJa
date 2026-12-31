---
name: planja
description: Use when preparing a pull request in a repository that uses PlanJa or when reviewing or editing PlanJa tasks, dependencies, settings, meeting notes or map annotations.
---

# Edit a PlanJa project

Read `project.yaml` and `config.yaml` together. Limit changes to the
user's request and the tasks your work affects. Preserve comments,
formatting and schema headers.

## Keep the plan current in pull requests

When a repository uses PlanJa, check `project.yaml` before opening or
updating a pull request (PR).

- If your work changes a task's status, update its `status` in the same
  PR. Choose a status from `config.yaml` that reflects actual progress.
- Update future tasks your work affects, including their descriptions
  and dependencies. If you identify follow-up work, update the task that
  covers it or add a new task if none exists.
- Flag every task change for review in the PR description. Under
  **PlanJa tasks to review**, list each task ID, what changed and why.
  For status changes, include the previous and new status.

## Install the PlanJa CLI

PlanJa requires Python 3.12 or later. If the `planja` command is missing,
run `uv tool install planja` and check the installation with `planja --help`.
If the shell still cannot find `planja`, run `uv tool dir --bin` and
use the `planja` executable in that directory.

## Add or edit a deliverable

Each top-level key in `project.yaml` is a unique ID. Replace `{}` with the
first entry in an empty plan. The demo requires an owner, so a new card
could look like this.

```yaml
Briefing:
  title: Brief the support team
  description: Walk through the rollback plan.
  owner: Dana
  depends_on: [API]
```

- Keep the ID when changing a title. IDs ignore case, so `API` and `api`
  refer to the same card. Use `[A-Za-z][A-Za-z0-9_-]*` and quote IDs
  like `"true"`.
- Include a nonblank `title`, a Markdown `description` and all fields
  marked `required` in `config.yaml`. Match field names, types and options
  exactly.
- Use one configured ID for `status` and a list of IDs for `badges`.
  Omitted status uses `default_status`. Checked tasks and completed
  prerequisites do not automatically change the status.

## Connect deliverables

If Release also needs the briefing, add `Briefing` to the existing list
under `Release` in the demo.

```yaml
  depends_on: [Review, Migration, Briefing]
```

The map now shows API → Briefing → Release. List only direct prerequisites.
Keep existing links unless asked to remove them. Check references before
renaming or deleting an ID. Cycles are allowed. Missing IDs produce
placeholders and warnings.

## Keep notes and layout separate

Use `status.md` for meeting notes. Edit `layout.yaml` only for requested
changes to card positions or `_annotations` (text and boxes). Annotations
stay visible in filtered PNG and HTML exports. Git history and HTML
snapshots are read-only.

## Check HTML exports before sharing

`planja export` includes all cards, annotations and the full contents of
`status.md` if present. Check for sensitive information before sharing
the file or publishing it on a website.

## Check the result

Run `planja validate` in the project folder. Check arrow directions against
the request and report changes, errors and warnings. If `planja run` is
stopped, run `planja schema` after changing IDs or settings unless Git
tracks either schema. Leave the generated files in `.planja/` out of
commits. Never edit them by hand.

## If you need more information

Do not open these links by default. Open the
[PlanJa user guide](https://stephprobst.github.io/PlanJa/user-guide/)
or the [GitHub repository](https://github.com/stephprobst/PlanJa)
only if you need information that these instructions and the project
files do not provide.
