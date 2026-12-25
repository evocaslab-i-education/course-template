# Spiral learning: use a topic first, understand it later

Status: option B is built (`deepens`); the Python order below is a proposal. Date: 2026-12-24.

## The idea

A learner starts with the little that a first program needs, and the topic comes back later with more. A topic has up
to three rounds, each an ordinary block:

| Round | The learner can | Typical tasks |
| --- | --- | --- |
| 1. use it | run it, change it, fill in a small part | predict the output, change a value, write one body |
| 2. understand it | say why it works, write it alone, read its errors | find the mistake, write it from nothing |
| 3. master it | choose between forms, know the edges | rewrite, compare, use it in a larger program |

The rounds are a guide for authors, not a key in the format.

## What exists today

- `requires` gives the order, `paths` the reading list, and `check` refuses a path that breaks the order.
- `importance: optional` with `needed_by` says when an extra block becomes useful. It is about need, not about a topic
  that everybody meets again.
- A quiz question comes back after 1, 3, 7, 21 and 60 days.
- The Rust course already works in rounds: `web-first` before `backend`, `ownership` before `ownership-deep`, `errors`
  before `errors-deep`. The link between the rounds is only prose ("a topic of 'Errors, deeper'"), so nothing checks it.

## What research says

All pages were read on 2026-12-24. For most papers that was the abstract, not the full text.

| Claim | Evidence | Strength |
| --- | --- | --- |
| A spiral order helps in a first programming course | [Lionelle et al. 2022](https://par.nsf.gov/biblio/10352318): the same topics in a spiral order, compared with a traditional section: 9% higher on the final exam, 9.2% more students went on to the next course. The [thesis](https://mountainscholar.org/items/64706ed1-f172-4f24-bc4f-6a2e651d4e48) reports d = 0.69 on a review exam five weeks later | Promising, not settled: one university, the authors' own design. The spiral section also got practical projects, so the order is not the only difference |
| A spiral curriculum as a whole helps | [Johnston 2012](https://eric.ed.gov/?id=ED538282): "no clear empirical evidence of the overall effects"; single features have support. [Gibbs 2014](https://kappanonline.org/?p=121908): returns that are years apart and not coordinated fail (opinion, no data) | Weak. Keep the rounds close and linked |
| Spaced practice beats massed practice | [Murray et al. 2025](https://eric.ed.gov/?id=EJ1478558), mathematics, 27 studies: g = 0.28; inside real courses g = 0.24 | Good, a small effect |
| Mixed practice beats blocks of one kind | [Rohrer et al. 2015](https://ies.ed.gov/ncee/wwc/Study/89950), a randomized trial in nine classes, positive after 30 days; meets the review's standards without reservations | Good, but mathematics and one school |
| Recall by questions beats reading again | The same review by Murray et al.: g = 0.18 in mathematics, and the interval crosses zero | Mixed for mathematics |
| Worked examples help | [Barbieri et al. 2023](https://oaks.kent.edu/hcri/meta-analysis-worked-examples-effect-mathematics-performance), 55 studies: g = 0.48 | Good, mathematics |
| Beginners need much help, advanced learners less (cognitive load, "expertise reversal") | [Tetzlaff et al. 2025](https://doi.org/10.1016/j.learninstruc.2025.102142), 60 studies: more help is better for low prior knowledge (d = 0.505), less help for high (d = 0.428) | Good |
| Read and change code before writing it (use, modify, create; PRIMM) | [Sentance et al. 2019](https://eprints.gla.ac.uk/229013), 493 pupils in 13 schools with a control group: better on the post-test | Fair: school pupils, the authors' own method |

We found no controlled study of "functions early" against "functions late". So the Python order below is a judgment that
follows from the rows above, not a result.

What we take from it: short rounds with other topics between them, a worked example first, less help in later rounds,
and questions that bring the topic back. A spiral that only repeats, or returns with no link, has no support.

## Options

**A. Only a habit.** Name blocks "X" and "X, deeper" and write the links by hand. No code. Nothing checks the links, the
page cannot say what was left out, and the AI tutor of a study pack "corrects" the simple version.

**B. One optional key on the later block (recommended, built).**

```yaml
- id: functions
  requires: [control-flow-and-exceptions]
  deepens:
    block: intro
    adds:
      uk: "Значення за замовчуванням, іменовані аргументи, різниця між return і print."
      en: "Default values, named arguments, the difference between return and print."
```

`adds` is written once and is used twice: it is what the later round adds and what the earlier one left out. A block
deepens one block; a chain of blocks gives the rounds.

**C. A `topics` list with levels.** Topics get ids, and each block says `topic: functions, round: 2`. It allows a page per
topic, but it is a second catalogue beside `provides` and `requires` that authors must keep in step. Later, if courses
ask for a topic page; it can be made from the chains of B.

B is the smallest change that a tool can check. It is optional, so `course/1` stays and existing courses do not change.

## What a student sees

- On the earlier page, after the text: **Enough for now.** "You can go on with what you have. Left out on purpose, it
  comes later:" and the later block with its `adds`.
- On the later page, under the title: "You used this topic in *Intro*. New here: ..."
- The study pack says the same to an AI tutor: name what was left out, do not teach it here.
- "Go deeper (optional)" stays what it is: extra blocks that nobody has to read.

## How a simple explanation stays honest

1. Leave out, never bend. "A function can take values and give one back" is fine. "A function always prints something" is
   not: round 2 would have to take it back.
2. Say that something is left out, and where it comes. The page does this from `adds`.
3. Code that the learner sees but does not yet understand gets one sentence: "Keep this line as it is; *Modules* explains
   it."
4. When the later text would need "actually, that was wrong", correct the earlier text.

A tool cannot check rule 1; a reviewer reads the two texts side by side.

## What the tool checks

| Check | State |
| --- | --- |
| `deepens` names a block of this course, with `adds` in every language | built, error |
| The later block requires the earlier one, directly or not, so every path keeps the order | built, error |
| Nothing stands between the two rounds in a path | built, warning |
| The earlier block has no quiz, so nothing brings the topic back in between | built, warning |
| An exercise uses nothing that was not shown | not built, see below |

The page of the later block also warms up: the build puts questions of the earlier block's quiz at its top, up to three,
chosen by the repetition schedule in the browser and otherwise the first ones. Authors write nothing for it.

The last one is possible for Python: collect the kinds of syntax (a loop, `lambda`, a default value) in an exercise and
its tests, and compare them with the examples of the block and of all it requires. It would only show that something
appeared, not that it was explained, and would report harmless helper code in tests. Try it as a warning on one course
first.

## Python: a concrete order

Two facts from the course today:

- Every exercise is a function whose body the learner writes, so functions are used from the first exercise anyway.
- `intro` holds rounds 1, 2 and 3 at once. `ex_functions.py` explains the shared default list, and the first exercise,
  `ask_entry(ask: Callable[[str], str] = input)`, passes a function as a value, a topic of `functional-programming`.

The `standard` path, with functions in bold:

| Step | Block | What changes |
| --- | --- | --- |
| 1 | **`intro`** (use) | Write a short example: call `greeting("Olena")`, change its text, write its body with one parameter and `return`. Move `ex_functions.py` and the quiz question `shared-default` out. Change the first exercise to plain values: `entry_line(title, pages)`; `input()` stays an example |
| 2 | `control-flow-and-exceptions` | No move. Its exercises use simple functions; one of them passes `ask`, so keep that line explained in one sentence |
| 3 | **`functions`** (understand) | **New block**, `deepens: intro`. From `ex_functions.py`: several parameters, named arguments, default values and why not `[]`. To write: `return` against `print`, names inside a function, `None`, splitting a long function; an exercise, hints, a quiz with recall questions on step 1 |
| 4 | `datetime-time-random` | No move. `ex_timing.py` uses `lambda`: add one sentence, or use a named function |
| 5 | `regex-and-strings` | No change |
| 6 | `files-and-exceptions` | `deepens: control-flow-and-exceptions` (exceptions with real files, `with`) |
| 7 | `modules-and-venv` | `deepens: intro` (what `if __name__ == "__main__":` in every example means) |
| 8 | `built-in-modules` | No change |
| 9 | **`functional-programming`** (master) | `requires: [functions, control-flow-and-exceptions]`, `deepens: functions`: functions as values, `lambda`, functions that remember, generators. All of it exists |
| 10 | `oop` | `requires: [functions]`; a method is a function with `self` |
| 11 to 13 | `special-methods`, `serialization`, `serialization-order-and-copying` | No change. They continue the block before them, they do not return to a topic, so no `deepens` |

Decorators and `*args` are not in the course. They fit an optional block that deepens `functional-programming`; write it
only when a project needs it.

The new work is one block and a smaller `intro`; the rest is keys and single sentences. The path gets 13 blocks, so its
title "12 topics" changes too. In `build-first`, `functions` goes after `control-flow-and-exceptions` as well.

## Open choices

1. A 13th topic in the standard Python path. Default: yes, and drop the number from the title.
2. Apply `deepens` to the Rust pairs. Default: yes, with the next template update of that course. `ownership-deep` and
   `errors-deep` fit as they are; `backend` with `web-first` first needs `web-first` among its requirements.
3. The check of syntax not yet shown. Default: later, as a warning.
