# `tree.json` (`course-tree/1`)

The file at the root of a built course site (`just site`). It is the contract for a program that hosts courses (a
learning management system, for example): such a program reads this file and never `course.yaml`.

A sample: [tests/vectors/tree.json](../tests/vectors/tree.json), which a test compares with what the tool writes.

## Rules for a reader

- Refuse a file whose `format` is not `course-tree/1`.
- Ignore keys that you do not know. A new key keeps the format; removing a key or changing its meaning gives
  `course-tree/2`.
- The bytes are the same for the same commit of the course, the same pins and the same version of the tool. Text is
  UTF-8 and ends with one newline.
- The content is written by course authors: escape titles, and follow a `url` only as a path inside the site or as an
  `https:` address.

## The file

| Key | What |
| --- | --- |
| `format` | `course-tree/1` |
| `course` | the name of the course, the `course:` of `course.yaml` |
| `tool` | the version of the course tool that wrote the file |
| `commit` | the 40 characters of the course's commit, or `null` (below) |
| `paths` | the paths of this course, in the author's order: `id`, `title`, `blocks` (node ids, in the order of study) |
| `skills` | skill id to its name per language |
| `nodes` | every block of the course and all they require, also from other courses; a block comes after those it requires |

`title` and `url` hold one entry per language of the course; the same languages in every node.

A build without `--strict` leaves a block of a linked course that it cannot read out of `paths`, without a message. A
host that needs every block of a path builds with `--strict`, which fails instead.

`commit` is `null` when the site was built from a folder that is not the top of a git repository, or that had
uncommitted or untracked files (ignored ones do not count). A host that must know which content it serves builds from
a clean checkout and refuses `null`.

## A node

| Key | What |
| --- | --- |
| `id` | the name of the block in this file: `<block>`, or `<course>:<block>` from another course |
| `progress` | the name that progress is kept under, `<course>/<slot>`; the same in every course that uses the block |
| `was` | earlier `progress` names (renames): a done mark or an answer under one of them still counts |
| `course` | the course that the block comes from |
| `title` | per language |
| `kind` | `lesson`, `practice`, `setup` or `reference` |
| `version` | the `version` of the block, 1 when it names none; it rises when the content changes much |
| `changes` | what its versions changed, the newest first: `version`, `date` (`2026-12-25`), `kind`, `text` per language |
| `level` | 1 and up |
| `status` | `stub`, `draft` or `ready` |
| `step` | 1 for a block without requirements, else one more than the latest it requires |
| `requires` | node ids |
| `importance` | `core` or `optional` |
| `needed_by` | for an optional block: `block` (node id) and `when` (a sentence per language) |
| `provides` | skill ids |
| `url` | per language: the page, relative to the root of the site, or an `https:` address when the site has no page |

`kind` says what a learner who finished the block does about a change: `fix` nothing, `added` have a look, `changed`
repeat that part. A block of another course may have a raised `version` and no entry for it.

## Progress

The answer log that a learner exports (`course-progress/2`) names a question `<progress>#<question id>` and a finished
block by `progress`. So a host joins a log with this file through `progress` and `was`.

An event that marks a block done may hold `version`, the `version` of the block at that moment (a whole number, 1 and
up). It is optional: a log without it is as good, and a reader that does not know it ignores it, as any unknown key.
The site compares it with `changes` to say "updated since you finished it"; without it the day of the event decides,
against the `date` of each change. A higher version never undoes a done mark: a host must not either. "I have seen
this" writes one more done event with the current version.

## Serving the pages

- `tree.<lang>.html#block-<id>` opens the tree at a block and shows the way to it. `news.<lang>.html` lists every
  change; it exists only when some block names one.
- Every script and style is a file of the site: no page has an inline script, an event attribute or a `style`
  attribute, so a policy such as `default-src 'self'` breaks nothing. Every page reads whole without a script.
- Link to a page; do not frame it. There is no switch that hides the header of the site.
- Several courses may share one origin. What the browser keeps for one course (the chosen path, the questions a day)
  is stored under `<course>/…`. The answer log is one key for all of them, `course-progress/2`, and names the course
  in each entry, so a shared block counts in every course. The language and the theme are also common to them.
