# The course tool as a package

Status: new courses, and courses updated with `copier update`, still carry `tools/`. A course is switched with
`scripts/switch_engine.py` of this repository.

## Engine and content

| Engine: the package `evocaslab-course-tool` | Content and settings: the course |
| --- | --- |
| everything that is in `tools/` today: the command, pages, scripts, styles, words, `judge` | `blocks/` with lessons, exercises, tests and answers |
| the pytest plugin of the reasons (`course_why`) | `course.yaml`, the lock files, `README.md`, `conftest.py` |
| | `pyproject.toml` (the pin), `uv.lock`, `justfile`, CI files |

## The pin

The source stays in this public repository; nothing is published to a package index. A course names one commit as a
source archive, and the hash of that archive, so a learner needs no git and a changed archive is refused:

```toml
[dependency-groups]
dev = ["evocaslab-course-tool @ https://github.com/evocaslab-i-education/course-template/archive/<commit>.zip#sha256=<hash>"]
```

`uv.lock` records the same hash. The commit must be on `main`, which is never rewritten. If GitHub ever packed the same
commit into other bytes, the download would be refused as well: raise the pin after you looked at what changed.

## The command

`uv run --script course check`. The file `course` in the root of a course holds no part of the tool: it installs what
`uv.lock` names (`uv sync --locked`) and starts it. For one release `tools/course.py` does the same, so editor buttons,
`justfile` recipes and texts that name it keep working.

## A learner: only uv, or no network

The first run needs GitHub and the package index; after it no network is needed. A first run without a network ends
with a message in English and Ukrainian that says so, and exit code 2.

## A course that needs something else

Settings go in `course.yaml` (`terms`, `audience`, `setup`, `check_seconds`) and tests are steered by `conftest.py`.
Code of the tool is not overridden in a course: the change is made here, so that every course gets it. A new language
file `course_words/<code>.yaml` in a course is not read by an installed tool yet; no course has one.

## Switching a course, and raising the version

`scripts/switch_engine.py <course> --commit <commit>` removes `tools/`, writes `course` and the alias, pins the commit
with its hash (a Rust course gets a `pyproject.toml` for it), changes the command in the lessons and locks. Before the
commit is pushed, `--archive <zip from git archive>` does the same with a copy in `.engine/`; such a course is a trial
and must not be pushed. To raise the version later, put the new commit and hash in `pyproject.toml`, then `uv lock` and
`just check`. The reader of the change opens
`https://github.com/evocaslab-i-education/course-template/compare/<old>...<new>`.

## A course that is already public

Old commits keep their copy and still work. The switch is an ordinary commit that removes `tools/` and adds the pin.
Block names do not change, so the progress in a learner's browser stays. If this repository were removed or made
private, a new machine could not run the check, and the course would need the copy back.

## A learner's exercise files

The package is installed into `.venv`. Raising the version changes `pyproject.toml` and `uv.lock` and nothing in
`blocks/`, and `copier update` never writes there. The tool writes where a command says so: `build/`, the lock files,
and `course.yaml` for `blanks` and `pin`.
