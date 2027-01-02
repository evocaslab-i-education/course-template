---
id: D-261226-moved-blocks
status: proposed
date: 2026-12-26
reopen_when: a move has to split one block into several, or a course hosted elsewhere has to receive marks of a shared block
---

# A moved block keeps its learners' marks by a mapping that is applied on reading

## Context

A learner's marks are kept under `<course>/<slot>`. `aliases` covers a rename inside one course. When a block goes to a
shared course, its name begins with another course, so a finished block looked unfinished. The marks are in browsers,
in files that learners exported, and in learning systems: none of these can be updated together.

## Drivers

- A finished block stays finished, whichever of the course site and the learning system is updated first.
- A progress file that was exported before the move still counts.
- Going back to the version before the move loses nothing that was done before it.
- A course cannot take over the marks of a course that has nothing to do with it.

## Considered options

| Option | Fits the drivers | Cost | Hard to undo | Evidence |
| --- | --- | --- | --- | --- |
| 1. `moved` in the course that had the block, added to `was` on reading | all four | one optional key; no change of a stored format | no: remove the entry | readers already take `was` with any course name |
| 2. rewrite the stored marks | an old file or a system that is not updated brings the old name back | a migration in the site and in each learning system | yes: the old name is gone | not tried |
| 3. the shared course lists the old names in its `aliases` | the first three | the shared course must know every course that gave it a block | no | `aliases` is a slug without a course |
| 4. the learner marks the block again | none | none | no | what happens without this |

## Decision

In the context of blocks that go to a shared course, facing marks that are spread over places we cannot update together,
we choose a mapping in `course.yaml` that is applied on reading over rewriting the marks, to achieve that every old mark
counts wherever it is, accepting that the entry stays in `course.yaml` for good.

```yaml
moved:
  first-commit: git:first-commit   # <block> of this course -> <alias>:<block> of a course in `uses`
  git-course/intro: start          # <course>/<block> of another course -> a block of this one
```

- `was_keys` of the tool adds the old names to the earlier names of the block, on every page and as `was` in
  `tree.json`. Old names of the course (`aliases`) are added too. No stored mark or file is rewritten.
- The newest mark under any of the names wins, as for a rename.
- `course.lock.json` keeps `moved` of a used course, so a course or roadmap further on knows the move. A used course may
  give away only names of its own; its entries of the form `<course>/<block>` are ignored there.
- `check` refuses: a target that the pinned course does not have; a target that moved on, with its last known place; a
  loop, also across courses; a name that is still in use; a name both moved and retired; a published entry that is gone.

## What each order of updates does

| What is new | What happens |
| --- | --- |
| the learning system only; a page from before is still open | the page sends the old name, which is in `was`: it counts |
| the site only | old marks count on the site. The system skips a mark under the new name, and the site does not send it again |
| both, then an old progress file is imported | the old name is in `was`: it counts |
| both, then back to the version before | old marks count. Marks made under the new name stay stored and count again after the next update |

The second row cannot happen to a site that a learning system serves itself, when it switches the pages and the names
together. For a course hosted elsewhere, connect it again right after publishing. A skipped mark is still in the
learner's browser: importing the exported file brings it in.

## Consequences

- An entry is never cleaned up: a learner may come back with a file from years ago.
- The old and the new block have their own `version` numbers, so "updated since you finished it" can be wrong once
  after a move; the done mark is not affected.
- Answers count for a question that has the same id in the new block. Keep the ids of the questions when moving a block.
- The site of the shared course itself does not know the move. The marks count in the course that names it.
- A learning system that does not take names of other courses from a course hosted elsewhere shows the old marks of a
  moved block, and no new ones.

## Confirmation

`tests/test_course_moved.py`: the names in `tree.json` and on the pages, and every refusal above.
`tests/progress.test.js`: an old file, a later mark under either name, and an export that keeps the names as they were.
