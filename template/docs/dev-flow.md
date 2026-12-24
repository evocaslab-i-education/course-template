# Development flow

The path of a change; the picture is the Atlas model in [architecture/dev-flow](architecture/dev-flow/atlas.yaml).

| Step | What runs |
| --- | --- |
| T0 commit | the `prek` hooks of `.pre-commit-config.yaml` on the changed files |
| T1 push | `just check`, advisory |
| T2 landing | `just check` on the merged tree; CI runs `.github/workflows/check.yml` |
| Pull request | `.github/workflows/autofix.yml` commits what the fixers change and runs `check.yml` on that commit; fork pull requests are check-only |

A red gate blocks a release tag, never a landing by itself; a refusal is fixed at its cause.
