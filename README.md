# course-template

Status: beta

Template for course repos that hold content only: atomic blocks in Ukrainian, English or more languages, paths, examples with tests,
one gate, hosted CI, a static site and a changelog. Content format `course/1`: `course.yaml` lists the blocks
(`id`, `requires`, `provides`, `status`, and the optional `slot`, `variant`, `version`) and the paths through them.

## Install

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), `just`, git and Node.js; Rust courses also need
cargo ([needs](needs.yaml)). Nothing else is installed: `uvx` fetches copier when you run it.

```bash
uv tool install rust-just
```

## Quick start

copier asks for the course's name, title, language of the examples (Python or Rust) and GitHub owner.

```bash
uvx copier copy gh:evocaslab-i-education/course-template my-course
cd my-course
git init
uv lock        # Python courses; for Rust: cargo generate-lockfile
git add -A
just check
```

Copy from the `gh:` address, not a local folder: copier writes the source into `.copier-answers.yml`, and a local path
there breaks `copier update` for everyone else. Later, `uvx copier update` brings template changes as a diff. `README.md`, `AGENTS.md`, `course.yaml`,
`CHANGELOG.md` and `blocks/` belong to the course and are never overwritten.

## What is in it

| Part | Where (in a course) |
| --- | --- |
| structure check, site, changelog | `tools/course.py` (`just course`, `just site`, `just changelog <tag>`) |
| words that texts for learners avoid | `tools/course_terms.yaml`: `check` warns with the better word; `terms` in `course.yaml` adds (`add`) or allows one with a reason (`allow`) |
| extra materials with a reason, and three times of a block (reading, practice, optional) | `materials` and `time` of a block, `just materials`, [for authors](template/docs/materials.md) |
| a reason for each refused answer, and recorded wrong answers | the mark `why` on a test, `mistakes.yaml` of a block, `just mistakes`, [for authors](template/docs/exercises.md) |
| per-unit versions, slots and variants | `version`, `slot`, `variant` of a block in `course.yaml` |
| blocks of another course at a pinned commit | `uses` in `course.yaml`, `<alias>:<block>`, `course.lock.json` (`just lock`, `just pin`) |
| links to practices, explainers and AI skills | `see` of a block; a public course may hold only public links |
| more languages, or only one | an entry in `languages`, the texts, `tools/course_words/<code>.yaml` (`uk`, `en` and `ru` are there), names of skills in `skills` |
| a warning for a translation older than its source | `translations.yaml`, written by `tools/course.py translated <lang> <block>...`; it compares content, not dates |
| a roadmap: one goal over several courses | `course roadmap check\|lock\|site <file>`, [format](docs/roadmap-format.md) |
| gate and CI | `just check`, `.github/workflows/check.yml` |
| the picture of the architecture page | `docs/architecture/pictures.yaml`, drawn to `<id>.svg` by `tools/course.py architecture`; `check` refuses an old one |
| Pages deploy | `.github/workflow-drafts/pages.yml`, enabled once the repo is public |
| Python or Rust examples | the `toolchain` question |

Not included: Q&A sheet tooling (it handles student data and stays in the private teacher repo).

## References

One written form for everything a course names. It says what a thing is, never where it is:

`<kind>:[[<publisher>/]<course>/]<id>[@<version>][?lang=..&variant=..][#<anchor>]`

| Part | Values | Without it |
| --- | --- | --- |
| kind | `block`, `practice`, `explainer`, `skill` | only in the short forms below |
| publisher | a short name we own, `publisher:` in `course.yaml` | the publisher of this course |
| course | the `course:` key, not the repo name | this course |
| id | a block id, or an ID such as `P-k7m3q` | required |
| version | a block's `version` (`2`) or a course's (`1.4.0`) | what `uses` pins |
| lang, variant | `?lang=en&variant=linux` | the reader's choice |
| anchor | a heading anchor | the top of the page |

Short forms of a block: `<id>` in this course, `<alias>:<id>` in a course of `uses`. `requires` and paths name
whole blocks, so they take no `?` and no `#`.

Host, organisation, repo and commit stand only in `uses`. When a repo is renamed, change that line and run
`just lock`. A renamed block or course keeps its old name in `aliases`; an id is never used again.

Learners' marks are kept under these names, so `course check` compares `course.yaml` with the commit where the branch
left `origin/main` and refuses a name that is gone. Add it to `aliases`, or to the course's `retired: [<name>]` when its
progress may be lost. A block that became a block of a course in `uses` goes to `moved: {<name>: '<alias>:<block>'}`: its
old marks then count for the new block ([why](docs/decisions/D-261226-moved-blocks.md)). The check reads only the git history that is already here: without `origin/main` it compares
nothing, and it does not know names that were gone from `origin/main` earlier.

A course declares every block that it builds on, also of a course that is not public yet. Such a block is shown by its
title and "not public yet", with no link and none of its text, until the used course says `visibility: public` at the pin
([why](docs/decisions/D-261226-needs-without-links.md)).

## What the check can prove

`course check` reads only the course folder. It refuses a lock whose digest does not match its content, so an edit by
hand is found. It cannot prove that the lock tells the truth about a source: someone who edits the maps can write a new
digest too. `course lock --check` compares the lock with the sources at their pins; `just check` runs it with
`--skip-unreadable`, which warns about a repository this machine cannot read. A repository
that can be read but has no such commit is an error.

`check` and the build believe `visibility: public` in the lock; neither asks the network. `course public`, in
`just check`, compares it with the `course.yaml` at each pin that this machine holds, and says "not proven" for the
rest. `course public --online` opens every course declared public, this one and those in `uses`, as a visitor who is
not signed in; a `404`, no answer or a pin that cannot be read fails. The Pages workflow runs it before the build.

`course samples` runs what a lesson shows with its output (`python`, and `bash` with `uv run python` or `cargo run`) and
compares the two, in every language. It starts programs of the course, so it is not a part of `check`; `just check`
runs both. It does not look at samples in other languages, and a wrong output with `not-run: <why>` on its fence stays
unseen, so the reasons are printed.

The warnings for readers (`tools/course_readers.py`) look at marks, not at sense: a task counts as told when its
function or number stands in the exercise section, however little is said there, and one told only in prose is
reported although it is there. Whether a repository is open is not asked from the network.

`course answers` finds a shown answer by running the exercise's own tests on it, so it is as good as those tests: a
weak test lets a wrong code count as an answer. It is for Python exercises that are functions, and only warns.

`course mistakes` puts the wrong answers of each `mistakes.yaml` in place and warns about one that passes or is refused
without a reason in a language of the course ([for authors](template/docs/exercises.md)). A reason that is not the mark
`why` is known only by its letters and length, not by its sense.

The site turns only `https`, `http`, `mailto` and relative addresses into links, and copies only code, data and
raster images of a shared block (no HTML, SVG or JavaScript).

## The course tool without a copy

The tool is also a command, built from the same files, at the commit you name:

```bash
uvx --from "git+https://github.com/evocaslab-i-education/course-template@<commit>" course check
```

Name a full commit SHA, also for a local clone: `uvx --from "git+file:///path/to/course-template@<commit>"`. A plain folder
(`--from .`) is for work on the tool itself; its `cache-keys` in `pyproject.toml` make uv rebuild after an edit.

A course's own recipes and hooks still use the rendered copy, `tools/course.py`: it is pinned by `_commit` in
`.copier-answers.yml` and moves with `uvx copier update` ([why](docs/decisions/D-261224-rendered-tool.md)).

## Working on the template

`just check` tests the course tool, renders both toolchains and runs each rendered course's gate. It needs uv, just,
Node.js, git and cargo ([needs](needs.yaml)).

## Use with AI agents

An agent that creates or edits a course can read
[skills/course-template/SKILL.md](skills/course-template/SKILL.md): how to render a course, check it and keep
solutions out of it. It runs no scripts of its own.

## Docs map

[Why this and not another system](WHY.md), [architecture](ARCHITECTURE.md), [`tree.json` for hosts](docs/tree-format.md), [roadmaps](docs/roadmap-format.md), [user stories](docs/user-stories.md), [decisions](docs/decisions/D-261224-rendered-tool.md),
[contributing](CONTRIBUTING.md),
[support](SUPPORT.md), [security](SECURITY.md), [changelog](CHANGELOG.md), [brand](docs/brand.md)
([values](brand/brand.yaml)), [the questions of a new course](copier.yml).

## Licence

Code: [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE), at your choice. Texts:
[CC BY 4.0](LICENSE-CONTENT.md). Names and logos are not licensed: all rights reserved.

## How this is built

Much of this repository is written with AI coding agents under the maintainer's direction. Changes pass the automated
checks before they land; not every line is reviewed by a person. Working rules: [AGENTS.md](AGENTS.md).

## Needs

What it takes to run and work on this repo: [docs/needs.md](docs/needs.md), generated from `needs.yaml`.
