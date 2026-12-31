# PlanJa

**Interactive project planning for technical project managers who haven't forgotten how to code.**

![CI](https://github.com/stephprobst/PlanJa/actions/workflows/ci.yml/badge.svg)
![Python coverage](https://raw.githubusercontent.com/stephprobst/PlanJa/main/.github/coverage.svg)

PlanJa turns a YAML file into an interactive dependency map. Edit the plan
in your text editor and watch the map update in your browser when you save.
It runs locally and works offline without an account.

[Get started](https://github.com/stephprobst/PlanJa#install-planja) · [Documentation](https://stephprobst.github.io/PlanJa/) · [Roadmap](https://stephprobst.github.io/PlanJa/roadmap/) · [Contributing](https://github.com/stephprobst/PlanJa/blob/main/CONTRIBUTING.md) · [Report a security issue](https://github.com/stephprobst/PlanJa/blob/main/SECURITY.md)

![PlanJa shows a deployment waiting for security approval. Verification and monitoring both depend on the deployment.](https://raw.githubusercontent.com/stephprobst/PlanJa/main/docs/planja.png)

## What happens if the security review slips?

In the map above, Cara needs security approval before she can deploy.
A delay also pushes back Ben’s release checks and Dana’s monitoring.
Select a card to trace those connections in either direction.

- **Define your own deliverables.** Choose the fields, statuses, badges and colours that fit your project. Decide what appears on each card and what belongs in the details drawer.
- **Plan across teams.** Filter by owner or status to see who needs what.
- **Time travel via Git.** Step through commits to see the map and meeting notes as they were, without changing your working files.
- **Share a snapshot.** Export a PNG or send an interactive, read-only HTML file that opens in a browser.

## One pull request. The whole picture.

Your coding agent can update the project plan alongside the code.
You keep control through code reviews and PlanJa’s interactive map.

![An agent marks the search API as done in the same pull request as the code. PlanJa shows that the search interface and API docs depend on it.](https://raw.githubusercontent.com/stephprobst/PlanJa/main/docs/agent-planning.png)

- **No extra permissions.** Your agent already has access to the repository.
- **No hidden changes.** Review updates to the code and the plan in the same pull request.
- **Easy rollback.** Undo planning mistakes with Git.
- **A plan you can trust.** Check that the plan matches the code before you merge.

[Get started with a coding agent →](https://github.com/stephprobst/PlanJa/blob/main/docs/user-guide.md#work-with-a-coding-agent)

## Weekly status meetings

Keep meeting notes in `status.md` beside your plan.
Open **Status** to show progress, risks and decisions alongside the map.
In live mode, the notes update as you save. Here’s the read-only view from 12 May.

![The Git history picker shows the 12 May commit. The Atlas meeting notes and map are read-only, with a Back to live button.](https://raw.githubusercontent.com/stephprobst/PlanJa/main/docs/weekly-status.png)

## Install PlanJa

PlanJa requires Python 3.12 or later. Use uv to install PlanJa from PyPI
in its own environment.

```sh
uv tool install planja
```

## Try the example

Create a sample plan and open it in your browser.

```sh
planja init demo
planja run demo
```

Open `demo/project.yaml` in your editor. Find `Release` and change
`depends_on: [Review, Migration]` to `depends_on: [Review]`.
Save the file and watch the arrow from **Rehearse migration** disappear.
Press **Ctrl+C** in the terminal to stop PlanJa.

Run `planja export demo --output plan.html` to share a read-only map.
The file includes all cards, annotations and any notes in `status.md`.

To [work with a coding agent](https://github.com/stephprobst/PlanJa/blob/main/docs/user-guide.md#work-with-a-coding-agent), run `planja agents install demo`.
