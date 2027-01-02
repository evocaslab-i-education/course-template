# Development flow

The path of a change from commit to release. The tiers are declared in [dev-flow.toml](../dev-flow.toml), drawn as a
model in [architecture/dev-flow/](architecture/dev-flow/atlas.yaml), and checked by the `dev-flow` hook.

| Tier | When | What runs |
| --- | --- | --- |
| T0 | commit | the hooks of `.pre-commit-config.yaml` |
| T1 | push | `just check`, run before asking for review |
| T2 | before a merge | the workflow `check` on the pull request; its job `gate` runs `just check` |
| T3 | pull request and `main` | the workflow `dev-flow`: the flow rules only |
| T4 | periodic | none |

A release is a `vX.Y.Z` tag on `main`. A pushed tag starts the workflow `release`, which runs the gate and creates the
GitHub release. A red T3 blocks a release, not a merge.
