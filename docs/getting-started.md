# Getting started

## Install PlanJa

You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Install PlanJa from PyPI in its own environment.

```sh
uv tool install planja
```

## Try the example

Create a sample release plan and open it in your browser.

```sh
planja init demo
planja run demo
```

If you already created the demo, run only the second command.

Select **Deploy to production**. Under **Depends on**, follow the link to
**Security review** to see what still needs approval. Press **Esc** to
close the details.

Open `demo/project.yaml` in your editor. Under `Release`, change
`depends_on: [Review, Migration]` to `depends_on: [Review]`. Save the file
and watch the arrow from **Rehearse migration** disappear. Undo the edit
and save again to restore the original plan.

If you use VS Code, install the **YAML** extension by Red Hat. Keep the
first line of each YAML file so the editor can suggest fields and card IDs.

Continue with the [user guide](user-guide.md#add-a-deliverable) or
press **Ctrl+C** in the terminal to stop PlanJa.
