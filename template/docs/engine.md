# The course tool as a package

Status: a first slice. New and existing courses still carry `tools/`; nothing below is switched on by `copier update` yet.

## Engine and content

| Engine: the package `evocaslab-course-tool` | Content and settings: the course |
| --- | --- |
| everything that is in `tools/` today: the command, pages, scripts, styles, words, `judge` | `blocks/` with lessons, exercises, tests and answers |
| the pytest plugin of the reasons (`course_why`) | `course.yaml`, the lock files, `README.md`, `conftest.py` |
| | `pyproject.toml` (the pin), `uv.lock`, `justfile`, CI files |

## The pin

The source stays in this public repository; nothing is published to a package index. A course names one commit as a
source archive, so a learner needs no git:

```toml
[dependency-groups]
dev = ["evocaslab-course-tool @ https://github.com/evocaslab-i-education/course-template/archive/<40-character commit>.zip"]
```

`uv.lock` records the hash of the archive. The commit must be on `main`, which is never rewritten.

## A learner: only uv, or no network

`uv run course check` installs what `uv.lock` names and runs. The first run needs GitHub and the package index; after
it, `uv run --offline course check` works. A machine that never has a network cannot start, as today: `pytest` comes
from the index too.

Lesson texts and editor buttons say `tools/course.py`. A course that has such texts keeps this launcher, which holds
no part of the tool:

```python
"""Start the course tool that uv.lock pins."""

import sys

del sys.path[0]  # this file is also named course.py
from course import main

sys.exit(main())
```

## A course that needs something else

Settings go in `course.yaml` (`terms`, `audience`, `setup`, `check_seconds`) and tests are steered by `conftest.py`.
Code of the tool is not overridden in a course: the change is made here, so that every course gets it. A new language
file `course_words/<code>.yaml` in a course is not read by an installed tool yet; no course has one.

## Raising the version in many courses

In each course: put the new commit in `pyproject.toml`, then `uv lock` and `just check`, and commit the two files. One
script can do this over all courses, one branch and one check each; a course whose check fails stays on its old commit.
The reader of the change opens `https://github.com/evocaslab-i-education/course-template/compare/<old>...<new>`.

## A course that is already public

Old commits keep their copy and still work. The switch is an ordinary commit that removes `tools/` and adds the pin.
Block names do not change, so the progress in a learner's browser stays. If this repository were removed or made
private, a new machine could not run the check, and the course would need the copy back.

## A learner's exercise files

The package is installed into `.venv`. Raising the version changes `pyproject.toml` and `uv.lock` and nothing in
`blocks/`, and `copier update` never writes there. The tool writes where a command says so: `build/`, the lock files,
and `course.yaml` for `blanks` and `pin`.
