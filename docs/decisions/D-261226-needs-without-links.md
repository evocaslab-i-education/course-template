---
id: D-261226-needs-without-links
status: proposed
date: 2026-12-26
reopen_when: a private course has to show the texts of another private course on its own site
---

# A block of a course that is not public is named without a link

## Context

A public course could not name a private one in `uses`, so authors left the requirement out and a learner met something
that nothing had taught. In a private course the box linked to a page that a learner without access could not open.

## Drivers

- A course says all that it builds on.
- No reader gets a link that does not open.
- Nothing of a closed course becomes public by being named, except what names it.
- The same commit gives the same site: no build asks the network.
- A learning system and the sites can be updated in either order.

## Decision

- **One place.** A used course is public when its own `course.yaml` says `visibility: public` at the pin. The lock
  carries it. Without it the course is closed, whoever uses it.
- A closed block shows its title and "not public yet" («ще не публічний»), without a link: in the box, on the site, in
  the packs. Its page, its pack, its files and the address of its repository are not on the site, also when the machine
  that builds can read them.
- The lock keeps of a closed course only the blocks that are reached, with what the order, the names of learners' marks
  and the tree need. `licence` and `authors` are not asked of it, because none of its text is shown.
- `url` of such a node in `tree.json` is `{}`. No new key: a reader that takes the languages it finds has nothing to
  link to. "Start here" names the first block that opens.
- `check` believes the declaration in the lock. `course.py public`, a part of `just check`, compares it with the pin in
  the local cache, and the site build refuses to copy a text when they differ. What is not in the cache is "not proven",
  never "right".
- Whether a course really opens is asked online only: `course.py public --online`, before the build in the Pages
  workflow, and `course.py links`. There a `404`, no answer and an unreadable pin all fail.
- `roadmap site` follows the same rule: it builds only courses declared public, and names the others.

The repository name and the commit of a closed course stay readable in `uses` and the lock, and so do the titles.
Whoever may not say even that a course exists must not name it.

## What each order of updates does

| What is new | What happens |
| --- | --- |
| the site only | a learning system that reads `url` as a map with any languages shows the title without a link |
| the learning system only | an older `tree.json` has an address in every node, as before |
| the used course becomes public | nothing changes until the pin moves; then the links and texts come |

## Consequences

- A private course that showed texts of another private course no longer does.
- A learner can mark a closed block done only by hand in the tree. A learning system without such a mark counts it as
  open, so a course with one may never reach 100 % there.
- A block may require more in the closed course than its reader sees; the tree shows those blocks too, by title.

## Confirmation

`tests/test_course_closed.py`: the box, the lock, the site with and without `--strict`, `tree.json`, the packs, the move
to a public pin, and the online check that `check` does not run. `tests/test_course_public.py`: the declaration against
the pin, and what counts as proven. `tests/test_course_roadmap.py`: a roadmap over a course that is not public.
