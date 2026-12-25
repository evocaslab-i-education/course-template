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
| `level` | 1 and up |
| `status` | `stub`, `draft` or `ready` |
| `step` | 1 for a block without requirements, else one more than the latest it requires |
| `requires` | node ids |
| `importance` | `core` or `optional` |
| `needed_by` | for an optional block: `block` (node id) and `when` (a sentence per language) |
| `provides` | skill ids |
| `url` | per language: the page, relative to the root of the site, or an `https:` address when the site has no page |

## Progress

The answer log that a learner exports (`course-progress/2`) names a question `<progress>#<question id>` and a finished
block by `progress`. So a host joins a log with this file through `progress` and `was`.

## Live progress (`course-live/1`)

A host that knows the learner can get the log without a file. The site does this only when it is opened with a code;
otherwise it makes no request. The host provides:

- `/-/live.json` on the site's own origin: `{"format": "course-live/1", "url": "https://host.example/live"}`. The site
  takes the address from here only, never from a link. The policy of the pages must allow `connect-src` to `url` and
  `url` + `/token`, and both must answer CORS for the site's origin, with `Authorization` and `Content-Type`. No cookie
  is sent.
- A link to any page of the site with `#lms-code=<code>` (`&lms-code=<code>` after another fragment). The code should be
  random, work once and live about a minute. Open it in a new tab without an opener.
- `POST <url>/token` with `{"code": "…"}` answers `{"token": "…", "expires_in": 3600, "log": "…"}`: the token
  (`A-Z a-z 0-9 _ -`, up to 200 characters) for one learner in one course, the seconds it works, and a name for this
  learner's log in this course (same characters; no personal data).
- `GET <url>` with `Authorization: Bearer <token>` answers the learner's log in this course, `course-progress/2`.
- `POST <url>` with the same header and a `course-progress/2` log of new events, up to 200 kB. The same event may come
  again: count it once, by `id`. An empty list only asks whether the token still works.

Answers that the site knows: `401` before `expires_in` is over means that the learner signed out, and the site deletes
their log from the browser, unsent answers included; `429` (with `Retry-After`) and `5xx` mean later; any other refusal
stops the sending. Events are what the learner's browser says: treat them as untrusted, and not as a grade.

What the browser keeps: a log per learner and course beside the common one. The common log is not sent, and answers of a
live session do not get into it. Opening the course for another learner deletes the log of the one before, unsent answers
included. The token is not in the storage, which all courses of an origin share: it is in the page and the state of its
history entry, and passes to the next page of the course in the fragment of a clicked link, which that page removes. A
page opened in another way (a typed address, "open in a new tab" of the menu) has no access and works as without a code.

## Serving the pages

- Every script and style is a file of the site: no page has an inline script, an event attribute or a `style`
  attribute, so a policy such as `default-src 'self'` breaks nothing. Every page reads whole without a script.
- Link to a page; do not frame it. There is no switch that hides the header of the site.
- Several courses may share one origin. What the browser keeps for one course (the chosen path, the questions a day)
  is stored under `<course>/…`. The answer log is one key for all of them, `course-progress/2`, and names the course
  in each entry, so a shared block counts in every course. The language and the theme are also common to them.
