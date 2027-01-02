# Play and motivation in the courses

What a course takes from games, and what it refuses. The evidence is thin: a meta-analysis of programming courses found
that levels explain part of the gain and points, badges and leaderboards do not (Costa et al. 2023, seen as an abstract
only). That recall with feedback does the work in programming games is an inference. Claim nothing before measuring.

## Taken

| Element | What it is | State |
| --- | --- | --- |
| A next small goal | "Continue: <block>" on the first page; each open block says how many blocks it opens | built |
| Levels per idea | A question or a puzzle starts easy and adds one difficulty at a time; a miss repeats it on new data | per game |
| Missed things come back | Quiz questions: after 1, 3, 7, 21, 60 days (`due.html`). Exercises with a failed last check: from the next day | built |
| A map of what can be done now | The technology tree, and on the first page up to three open blocks, the chosen path first | built |
| A finished thing to show | A small program, query or diagram that a block leaves behind, in the learner's own repository | not built |
| A game per hard idea | Only where the rule of the game is the concept; link a good one before building | A game of our own for joins |

A passed exercise does not come back: its solution stays in the file, so there is nothing to do again.

## Refused

- Streaks that a pause breaks: they punish illness and holidays, and people start to protect the count, not to learn.
- Public rankings: the evidence shows no gain, the learners behind are discouraged, and it needs accounts and names.
- Timers and lives: speed is not the goal of a lesson, and they shut out slower readers and users of assistive tools.
- Points and badges: no measured gain in programming courses.

## Data

Everything is computed from the answer log in the browser (`course-progress/2`). No account, nothing sent. Exercise
results arrive there from `course.py serve` or by importing the file that `course.py check` writes.

## How to tell whether it helps

Compare how often learners open a next block, and how many failed exercises later pass, before and after. Without a
learning system this can only be asked, or read from a progress file that a learner chooses to share.

## Games by hard idea

Outside pages opened on 2026-12-27 (Kyiv).

| Course | Hard idea | Our game | Outside game |
| --- | --- | --- | --- |
| SQL | joins make a row per pair; NULL | our join game | [SQL Murder Mystery](https://github.com/NUKnightLab/sql-mysteries) |
| Git | branches move, commits stay | none | [Learn Git Branching](https://learngitbranching.js.org/) |
| Web | flexbox axes | none | [Flexbox Froggy](https://flexboxfroggy.com/) |
| Linux | shell tools on files | none | [Bandit](https://overthewire.org/wargames/bandit/) |
| Rust | ownership and borrowing | none | [Rustlings](https://github.com/rust-lang/rustlings) (exercises, not a game) |
| Python | two names for one object | none | none |
| Networks | routing and subnets | none | none |
| Docker | layer order and the build cache | none | none |
| Observability | percentiles do not average | none | none |
