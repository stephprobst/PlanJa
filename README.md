# PlanJa

**Interactive project planning for technical project managers who haven't forgotten how to code.**

[![CI](https://github.com/stephprobst/PlanJa/actions/workflows/ci.yml/badge.svg)](https://github.com/stephprobst/PlanJa/actions/workflows/ci.yml)
[![Python coverage](.github/coverage.svg)](CONTRIBUTING.md#run-the-checks)

PlanJa turns a YAML file into an interactive dependency map. Edit the plan
in your text editor and watch the map update in your browser when you save.
It runs locally and works offline without an account.

[Get started](#try-the-example) · [User guide](docs/user-guide.md) · [Contributing](CONTRIBUTING.md)

![PlanJa shows a deployment waiting for security approval. Verification and monitoring both depend on the deployment.](docs/planja.png)

## What happens if the security review slips?

In the map above, Cara needs security approval before she can deploy.
A delay also pushes back Ben’s release checks and Dana’s monitoring.
Select a card to trace those connections in either direction.

- **Define your own deliverables.** Choose the fields, statuses, badges and colours that fit your project. [Decide what appears on each card](docs/user-guide.md#adapt-the-cards) and what belongs in the details drawer.
- **Plan across teams.** Filter by owner or status to see who needs what.
- **Time travel via Git.** [Step through commits](docs/user-guide.md#review-earlier-meetings) to see the map and meeting notes as they were, without changing your working files.
- **Share a snapshot.** Export a PNG or send an interactive, read-only HTML file that opens in a browser.

## Weekly status meetings

Keep [meeting notes](docs/user-guide.md#keep-meeting-notes) in `status.md` beside your plan.
Open **Status** to show progress, risks and decisions alongside the map.
In live mode, the notes update as you save. Here’s the read-only view from 12 May.

![The Git history picker shows the 12 May commit. The Atlas meeting notes and map are read-only, with a Back to live button.](docs/weekly-status.png)

## Try the example

[Install PlanJa from source](CONTRIBUTING.md#install-from-source), then run

```sh
planja init demo
planja run demo
```

Open `demo/project.yaml` in your editor. In the [sample plan](examples/project.yaml),
find `Release` and change `depends_on: [Review, Migration]` to `depends_on: [Review]`.
Save the file and watch the arrow from **Rehearse migration** disappear.
Press **Ctrl+C** in the terminal to stop PlanJa.

See the [user guide](docs/user-guide.md) to create your own plan, customise
cards and explore Git history.

## Project links

[Report a bug](https://github.com/stephprobst/PlanJa/issues) · [Report a security issue privately](SECURITY.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY.md)
