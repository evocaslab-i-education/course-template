# Instructions for AI agents

The copier template of course repos (format `course/1`).

- This repo is meant to be public: no student data, no client or private names, no solutions to exercises.
- A course made from it is public by default; a client's course stays private (the rule is in
  `template/AGENTS.md.jinja`). A repo goes public only after the publish checks pass and the owner names it.
- A file under `template/` reaches every course on `copier update`. Course-owned files are listed in `copier.yml`
  (`_skip_if_exists`).
- A new optional key in `course.yaml` keeps `course/1`; removing or re-meaning a key is `course/2`.
- Never edit on `main`; `just check` passes before a landing.
- Never weaken a generated course's gate without a `Gate-change:` line in the commit message.

## Development flow

dev-flow: tool

The template and its course tool are released by a `vX.Y.Z` tag, with no environments and no deploy.

- Development flow: [docs/dev-flow.md](docs/dev-flow.md); the tiers are declared in `dev-flow.toml`.
- T0 commit: `git commit`, with the hooks of `.pre-commit-config.yaml`. T1 push: `just check`, advisory. T2 landing: a
  pull request whose job `gate` passed. T3 after merge: the workflow `dev-flow`. T4 nightly: none.
- Changelog: a user-visible change adds a line to `CHANGELOG.md`.
- A refusal at commit or landing is fixed at its cause on the branch, then run again. Never `--no-verify` or `SKIP=`.
- WIP is committed (T0) and pushed. An unlanded or WIP branch merges `origin/main` first, then continues, and lands
  only by the dev flow.
