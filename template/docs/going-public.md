# Making a course public

One line decides it: `visibility: public` on the first level of the course's own `course.yaml`. `check` then also asks
for `site`, `title`, `description`, `licence` and a repository ([why](feedback.md)). Any other value, or no line, means
"not public yet".

## The front door

A stranger arrives at the README and the first page of the site. `check` warns a public course when
`tools/course_front.py` cannot find these:

- in `README.md`, under "Start here", the steps to a first passing `course.py check`, before any `just check`;
- in the first lesson, the address of the repository or `git clone`: how to get the course folder;
- `feedback_email` in `course.yaml`, so a mistake can be reported without a GitHub account.

The pages of a public course end with the source, the licence and the report link.

## Courses that use each other

A course reads the word of a used course **at its pin**, not today's. So a course that became public shows its blocks
elsewhere only after the pins there move.

| The used course at the pin | What the other course shows of its blocks |
| --- | --- |
| public | link, text and page, also in the study packs |
| not public | title and "not public yet": no link, no text, no address |
| public, but builds on a third one that is not | its own blocks fully, the blocks of the third one by title |

So linked courses need not become public together. Each one opens its own blocks, and nothing of the others leaks. The
name, the pin and the block titles of a closed course can be read in `course.yaml` and the lock.

## The order

Start with the courses that use no other one, then those that use them. For each course:

1. Move its pins to public commits of the courses it uses: `just pin <alias> <commit>`. It writes the lock and the boxes.
2. Add `visibility: public` and the keys above; run `uv run --script tools/course.py readable` (pictures and the README
   then read well on GitHub); `just check`, answer the front door's warnings; land it.
3. Make the repository public. Before that, look through its whole history, not only the last commit.
4. `uv run --script tools/course.py public --online`: every course declared public must open for a visitor who is not
   signed in. The Pages workflow runs it before the build, so a site is not published between steps 2 and 3.
