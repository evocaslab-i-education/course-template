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
| `author` | the `authors` of `course.yaml`, one line of at most 100 characters; left out when it names none |
| `version` | the `version` of `course.yaml`, else the first 12 characters of `commit`; left out when both are unknown |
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
| `was` | earlier `progress` names (renames, and moves from another course): a done mark or an answer under one of them still counts |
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

## Live progress (`course-live/1`)

A host that knows the learner can get the log without a file. The site does this only when it is opened with a marker;
otherwise it makes no request. The way is that of PKCE (RFC 7636): the page asks for the access, so a link that somebody
sends cannot connect a learner to another account.

1. The host links to any page of the site with `#lms-connect` (`&lms-connect` after another fragment). It is no secret.
2. The page takes it out of the address, makes a random secret (`verifier`), keeps it in the `sessionStorage` of its tab,
   and goes to the host's connect page with `#challenge=<SHA-256 of the verifier, 64 hex characters>&page=<its address>`.
3. The connect page signs the learner in if need be, and sends the browser back to `page` with `#lms-code=<code>`. It
   **must** go only to the site's own origin and to a path inside a course that the learner takes part in. The code
   should be random, work once and live about a minute.
4. The page takes the code out of the address and changes it, with the verifier, for a token. A code that comes to a tab
   without a verifier is ignored.

Without `crypto.subtle` (plain `http` on another computer) the page stays unconnected and says so.

The host provides:

- `/-/live.json` on the site's own origin: `{"format": "course-live/1", "url": "https://host.example/live", "connect":
  "https://host.example/connect"}`. The site takes both addresses from here only, never from a link. The policy of the
  pages must allow `connect-src` to `url` and `url` + `/token`, and both must answer CORS for the site's origin, with
  `Authorization` and `Content-Type`. No cookie is sent.
- `POST <url>/token` with `{"code": "…", "verifier": "…"}` answers `{"token": "…", "expires_in": 3600, "log": "…",
  "session": "…"}`: the token (`A-Z a-z 0-9 _ -`, up to 200 characters) for one learner in one course, the seconds it
  works, a name for this learner's log in this course and one for their sign-in, the same for every tab of it (same
  characters; no personal data, and neither may open anything). It **must** refuse a code whose challenge is not
  the SHA-256 of the verifier. An optional `home`, the address of this course at the host (of the origin of `connect`,
  else the site ignores it), becomes the link "Back to the course" under the done mark; a site made before it ignores it.
- `GET <url>` with `Authorization: Bearer <token>` answers the learner's log in this course, `course-progress/2`.
- `POST <url>` with the same header and a `course-progress/2` log of new events, up to 200 kB. The same event may come
  again: count it once, by `id`. An empty list only asks whether the token still works.

Answers that the site knows: `401` before `expires_in` is over means that the learner signed out: the site deletes their
log from the browser, or asks first when it holds unsent answers. `429` (with `Retry-After`) and `5xx` mean later; any
other refusal stops the sending. Events are what the learner's browser says: treat them as untrusted, and not as a grade.

What the browser keeps: a log per learner and course beside the common one. Answers of a live session do not get into the
common log, and it is never sent unasked: it may be another person's. When it holds answers of this course (given after a
sign-out, or before the first sign-in), a connected page asks whether they are the learner's. On a yes they move to the
learner's log and are sent as any others; on a no they stay, and only new ones are asked about again. A sign-out is seen only by an open page of the course, or when the learner comes back to
one; else the copy stays. When another learner connects, the logs of others stay apart, are not shown, and the page asks
whether to keep or delete them.

The token is never in `localStorage`, which all courses of an origin share, and never in an address. It is in the page
and the state of its history entry. A click on a link to another page of the course puts it into the `sessionStorage` of
the tab, and the next page takes it out before anything else. A new tab gets `#lms-connect` and asks for its own access.
A page opened in another way (a typed address, "open in a new tab" of the menu) works as without a learning system.

## A course hosted elsewhere

A site on a host that is not the learning system has no `/-/live.json` (it answers `404`). The learning system then
links to a page with `#lms-connect&lms=<its origin>`: an `https` origin, or `http` on this computer. The page asks the
learner before the first use of an origin and remembers the yes. It uses `<origin>/connect` and
`<origin>/-/api/v1/progress/live` as `connect` and `url` above, and the same exchange. A site that has `/-/live.json`
ignores `lms`.

The token of such an instance goes to no storage: a click to another page of the course adds the marker to the link, and
that page asks for its own token. A learning system reads `tree.json` of the site for the blocks, `author` and
`version`.

## Serving the pages

- `tree.<lang>.html#block-<id>` opens the tree at a block and shows the way to it. `news.<lang>.html` lists every
  change; it exists only when some block names one.
- Every script and style is a file of the site: no page has an inline script, an event attribute or a `style`
  attribute, so a policy such as `default-src 'self'` breaks nothing. Every page reads whole without a script.
- Link to a page; do not frame it. There is no switch that hides the header of the site.
- Several courses may share one origin. What the browser keeps for one course (the chosen path, the questions a day)
  is stored under `<course>/…`. The answer log is one key for all of them, `course-progress/2`, and names the course
  in each entry, so a shared block counts in every course. The language and the theme are also common to them.
