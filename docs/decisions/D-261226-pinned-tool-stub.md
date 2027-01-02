---
id: D-261226-pinned-tool-stub
status: proposed
date: 2026-12-26
reopen_when: a course must build on a machine that never reaches GitHub, or uv stops installing from a git commit
---

# A course calls the tool at a pinned commit

Built as an opt-in: a course changes only when somebody runs `scripts/switch_engine.py` on it. It stays `proposed`
until a trial course has used it; then `D-261224-rendered-tool` gets `status: superseded` and
`superseded_by: D-261226-pinned-tool-stub`.

## Context

Every course carries a rendered copy of the course tool: about 68 files and 700 kB in `tools/`. A fix reaches a course
only through `copier update`, whose diff is mostly the tool, so courses stay behind. `D-261224-rendered-tool` is to be
reopened when courses can call the tool from this repository in their CI; since the repository is public, they can.

## Drivers

- A fix of the tool reaches a course as a small change that somebody reads.
- The same course commit gives the same check and the same site later.
- After the first run a course works without a network.
- Nothing a learner or an editor calls changes: it stays `uv run --script tools/course.py …`.

The older driver "a course must build with nothing but its own files" is given up: the first run needs GitHub.

## Considered options

| Option | Fits the drivers | Cost | Hard to undo | Evidence |
| --- | --- | --- | --- | --- |
| 1. keep the rendered copy | repeatable and offline; a fix is a large diff | none now, one `copier update` per course and fix | no | today's state |
| 2. `tools/course.py` is a stub that pins a commit | all four | the migration below | no: go back to an earlier template commit | tried by hand in a copy of one course, see Confirmation |
| 3. a released package on PyPI | all four, with versions | a release flow, a name to keep, an account to protect | yes: a published version stays | not tried |
| 4. a git submodule | repeatable; a clone without `--recurse-submodules` has no tool | learners must know submodules | no | not tried |

## Decision

Proposed: in the context of many small course repositories, facing tool fixes that do not arrive, we choose a stub with a
pinned commit over the rendered copy, to achieve one-line tool updates, accepting that the first run needs GitHub.

The command is a small file `course` in the root of a course (`engine/course` here), with `tools/course.py` as an
alias for one release. It names no version: the course's `pyproject.toml` pins the source archive of one commit and its
SHA-256, and `uv.lock` records it. The tool is installed in the course's environment and not in a script's own one,
so that the course's own pytest and editor see the same files.
`template/docs/engine.md` describes it. The migration plan below was written for the script stub: its steps 2, 4 and 8 are replaced by `scripts/switch_engine.py`.

## Migration plan

Each step ends with its own check; a failed one stops the plan.

1. **Find what a course changed in `tools/`.** For every course, compare `tools/` with the template commit in its
   `.copier-answers.yml`. The tool lets a course add `tools/course_words/<code>.yaml` for another language and a pin in
   `tools/course_atlas.json`; an installed tool reads both from its own folder. If a course uses one, the tool first
   learns to read it from the course folder. *Check:* a list with no unexplained difference.
2. **Pilot in one course**, on a branch: replace `tools/` by the stub with a commit of this repository's `main`.
   *Check:* the course's own gate; `diff -r` of `build/site` before and after shows nothing; `check` again with
   `uv run --offline --script`; the CI run on GitHub; the run buttons of VS Code, Zed and JetBrains; `mcp --setup`
   prints the same path.
3. **Move the sources** here from `template/tools/` to `tool/`, which is not rendered. Change with them: the
   `force-include` list and `cache-keys` in `pyproject.toml`, the `sys.path` lines and paths in `tests/`,
   `scripts/parse_check.py`, `scripts/update_ui.py`, `scripts/update_atlas.py`, `scripts/architecture.py`,
   `.gitleaks.toml`, and the table and picture of `ARCHITECTURE.md`. Today ruff and basedpyright see the tool only
   inside a rendered course, so this step also adds their rules and a run over `tool/` to `just check` here; without it
   the tool would lose its lint gate. *Check:* `just test`, `just install-check`, and a deliberate type error is refused.
4. **Render the stub** as `template/tools/course.py.jinja` with `{{ _copier_conf.vcs_ref_hash }}` as the commit. The
   value exists in copier 9.19.1; it was not tried in a render. *Check:* a render at a commit holds that commit's 40
   characters. If it does not, the commit becomes a line that a script writes.
5. **Let the gate test what is not pushed yet.** `scripts/render-check.sh` renders a commit that GitHub does not have, so
   it sets `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_0=url.file://<this checkout>.insteadOf` and
   `GIT_CONFIG_VALUE_0=https://github.com/evocaslab-i-education/course-template` for the rendered course. Not tried.
   *Check:* a deliberate error in the tool, committed and not pushed, makes the gate fail.
6. **Clean the rendered files** that served the copy: in `pyproject.toml` the dev dependencies `markdown-it-py`,
   `pygments`, `types-pygments` and `types-pyyaml`, the `tools/*.py` target of ruff and `extraPaths`, each only when
   nothing else uses it; `tools/course_ui/kit.json` in `.gitleaks.toml`; the table of the README; `docs/materials.md`,
   which names a file of the tool. The autofix workflow copies `tools/course.py` back into the template: it must stop,
   or it would put the stub over the source. *Check:* `just check` for both toolchains.
7. **Update the courses** one at a time with `copier update`, starting with the pilot. It deletes the copy and writes the
   stub. *Check per course:* its gate, and the same `build/site` as with the rendered tool at that commit.
8. **Later updates** change the commit in `tools/course.py`; the reviewer reads
   `https://github.com/evocaslab-i-education/course-template/compare/<old>...<new>`. `copier update` stays the way to
   get changes of the other template files, and moves the commit too.

**Rollback:** in a course, revert the commit of step 7; here, revert steps 3 to 6. No course data changes format, so
learners' progress is not touched in either direction.

## Consequences

- A course loses about 68 files; its `copier update` shows only files of the course.
- The first run on a machine, and each CI run without a cache, downloads the tool from GitHub. If this repository were
  deleted or made private, a new machine could not run the check: courses then need the rendered copy back.
- A reviewer of a pin change must open the compare link; the diff of the course no longer shows the tool's code.
- The third-party packages of the tool stay version ranges, as today. The pin does not make them repeatable; that needs a
  lock file for the script and is a separate choice.
- The pinned commit must stay reachable: `main` here is never rewritten.

## Confirmation

By hand on 2026-12-26, in a copy of one course with 32 pages: `check` gave 0 errors, in 7 seconds with the download, and
again with `--offline`; `site` wrote the same files as the rendered tool; `mcp --setup` printed the same path. Not
tried: the CI of a course, the editors, a render with `vcs_ref_hash`, `insteadOf`, Windows and macOS.
