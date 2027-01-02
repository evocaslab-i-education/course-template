# Explainers and cheat sheets in a course

An explainer is one HTML page under 50 kB: one idea per step, the learner predicts, then sees it. A cheat sheet is one
HTML page that prints on one A4 page. Both hold English, Ukrainian and Russian and load nothing from elsewhere. Without
a script every step shows, the options are a plain list, each answer is closed until the reader opens it, and the
language buttons still work (CSS only).

## Build

Sources are in `scripts/explainers/`; edit them, never a built page. Node, no packages.

| Command (in `scripts/explainers/`) | Result |
|---|---|
| `node sql.mjs` | one file per page in `build/explainers/`, to open or send alone |
| `node sql.mjs --course=en,uk --out=<block folder>` | page and `.js` file apart, linked back to the lesson |

`git.mjs`, `sql.mjs`, `net.mjs` and `sheets.mjs` build pages; `index.mjs` the contents page of the one-file form.
`--course` takes the languages of the lessons beside the page. `--only=sheet-sql` writes one page of those a script builds.

The names of the languages on the buttons, "Back" and "Next" come from `template/tools/course_words/`, as on every
other page. `translations.yaml` does not follow these pages: their three languages stand in one source, side by side, so
change all three together.

## In a course

Build into the block folder that teaches the idea, name every file in that block's `course.yaml` entry and link the
page from the lesson text after the learner has tried the idea once:

```yaml
pages: [sql-join.html, sql-join.js]
```

```markdown
[How a join makes its rows, step by step](sql-join.html?lang=en)
```

The site carries only the named `.html` and `.js` files of a course's own blocks. A block used from another course
cannot bring pages: its scripts would run on your host. The LMS policy (`script-src 'self'`,
`style-src 'self' 'unsafe-inline'`, `frame-src 'none'`) runs the named script files and the inline styles.

The check reads each script for network calls. It finds mistakes, not an author who hides one; `connect-src 'self'`
of the host is the guard, and it still allows calls to the course host itself.

## Checks

- `node claims.mjs [folder]`: claims that were once wrong do not return; runs `runs/claims.sh` (Git and SQLite).
  Docker lines rest on a run of 26 Dec 2026 and the documentation; `prune` was not run.
- `node outputs.mjs [folder]`: every shown output stands in `runs/`. Network numbers are one recorded run.
- `PLAYWRIGHT_CORE=<folder> node look.mjs [--dir=<folder>]`: every step at 375 px, light and dark, by keyboard, with
  contrast, target size, no request and a sheet on one page. Then look at `build/shots/` yourself.
- A native reader checks Ukrainian and Russian before learners see them. Not done yet.

The author of the block that links a page keeps it current: check again when the course moves to a new version of the
tool, when a learner reports an error, or after a year; then change the date in the footer. A line of a sheet marked
`*` is not taught yet.
