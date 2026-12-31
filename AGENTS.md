# Working on Project Planner / PlanJa

- Work only in this repository. Get explicit permission before using other sites, contacting people or acting on anyone's behalf.
- You are allowed to install dependencies listed in manifest files. Ask the human developer before installing anything else.
- Never push to `main`. Open a pull request for human review.
- Ask the human developer if you need more permissions or a decision.
- Use ISO 24495-1:2023 plain language for all text people read, including human-facing documentation, pull request, user message and chat reply.
- Read the assigned task and the relevant code. Keep documentation in `docs/` and link to existing guidance instead of repeating it.
- After [updating dependencies](docs/contributing.md#update-dependencies), run the build. Never edit or commit the generated licences in `docs/licenses/`.
- If a licence check fails, report the package, version and declared licence. Ask a maintainer before adding a new licence to the relevant list in `pyproject.toml` or `frontend/vite.config.ts`. If the declaration is missing, choose a release with clear terms or revert the update. Run the build again.
- Trust the licences that packages declare. Do not add package exceptions, copied licence files or custom checks.
- Keep shared documentation useful as features change. Avoid overly specific information that will become outdated. 
