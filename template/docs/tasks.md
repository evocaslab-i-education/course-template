# Exercises answered on the page

For a learner who does not write code: the exercise is done in the block page, with nothing to install.

**For practice, not for grading.** The page holds the right answers and the reasons, so a curious learner can read
them. Use these exercises to learn; do not give marks for them.

## One file per exercise

`blocks/<id>/task-<n>.yaml`, format `task/1`. Each text is `{uk: ..., en: ...}`, one per language of the course.
The reasons come from a person who knows the subject: `check` refuses a line without a `hint` and a `why`.

```yaml
format: task/1
kind: sort
title: {uk: "Факти й здогади", en: "Facts and guesses"}
prompt: {uk: "Що це?", en: "What is it?"}
options:
  - {id: fact, text: {uk: "Факт", en: "Fact"}}
  - {id: guess, text: {uk: "Здогад", en: "Guess"}}
lines:
  - id: "1"
    text: {uk: "...", en: "..."}
    answer: fact
    hint: {uk: "...", en: "..."}
    why: {uk: "...", en: "..."}
```

| `kind` | A line is | `answer` |
| --- | --- | --- |
| `choose` | a question with radio buttons, or check boxes with `many: true` | one option id; a list with `many` |
| `sort` | a list to pick a group from | the group id |
| `order` | a list to pick a place from (`options`: `1`, `2`, ...) | the place |
| `table` | a row of a small table, described in its `text` | the id of the value of its last column |
| `text` | a short text field | a list of accepted texts |
| `examples` | rows of two numbers that the learner makes up | a `rule` and what the examples must `catch` |

A line may have `options` of its own, `also` (options that may be named too, with `many`) and `wrong`: a reason of its
own for one wrong option. `examples` takes `rows`, `step`, `columns`, `messages` (`number`, `value`), `rule` (steps
`{upto, value}` or `{upto, per}`, the last without `upto`) and `catch` (`{from, to, hint, why}`: at least one example
must lie in the range).

## What is accepted

Capitals, spaces at the ends or doubled, curly apostrophes and Cyrillic letters that look like Latin ones make no
difference. In `examples`, `1 000` is 1000.

## What the learner is told

Each line says `Right` or `Not yet`. A wrong line gives its hint; the reason follows when the same line is checked
wrong a second time. The right answer itself is never printed. The answers are kept in the learner's browser only.

## The command line

The page and the tool judge the same data:

```bash
uv run --script tools/course.py task <block>/<n> --answers answers.yaml --lang en
```

`answers.yaml` maps line ids to answers (`1: fact`; for `examples`, `rows: [[1000, 0]]`). Add `--why` for the reasons.

## Changing data

Values may differ at each try, so that the learner has to know the method, not the answer. One start number gives one
task, in the page and on the command line.

```yaml
data:
  times: {count: 5, from: 15, to: 35}   # also {pick: [..]}, {from, to, step}, {one_of: a list of data}
calc:
  middle: {op: median, of: times}
keep:
  - {value: middle, min: 15, max: 35}   # what every task must keep
lines:
  - {id: median, answer: ["{middle}"], ...}
```

`{name}` in a text or an answer is replaced by the value. The operations are a fixed set: `value`, `binary`, `ones`,
`sum`, `median`, `halving` (`find`: comparisons of a binary search of a sorted list) and `match` (`table` of
`{when: {name: {is|min|max}}, then}`: exactly one row must fit). Nothing of a data file is run as code.

`check` walks 1000 start numbers and refuses a task with no single answer (two rows of `match` fit, a median between two
numbers), an answer that is no option, two options that read the same, a typed answer that still holds a `{name}`, a
value outside `keep` and data that hardly changes. Put what makes a task easy or ugly into `keep`: the check cannot
guess it. `keep` is only checked, it never draws again: choose `data` so that it always holds.

Start numbers are 1 to 1000; a larger one counts from the beginning again. A page shows the start number and the
values; `?start=<number>` in the address repeats that task. On the command line:
`course.py task <block>/<n> --start <number> --answers answers.yaml`; a failed try prints this command with its
number.

When new values do not help: [exercises.md](exercises.md#when-changing-data-does-not-help).

## Code and tables in a task

`prompt` and a line's `text` may hold code between ``` lines, a small table of `|` lines (the first row names the
columns, `\|` is a bar in a cell) and empty lines between paragraphs. Write such a text as a YAML block (`en: |`).
The first paragraph of a line names its field, so say there what is asked.

## More than one right order

In an `order` task, `before: [[a, b], [a, c]]` says which line stands before which. Any order that keeps the pairs and
uses each place once is right. The `answer` of each line stays one such order.

## Reasons

A reason under `wrong: {<option>: ...}` is for one choice and is shown at once. `why` of a line is shown after a second
miss, because it may give the answer away.

The heading on a page is "Task <n>", so it does not repeat the number of a code exercise.

## A typed number

In a `text` task a line with `number` is compared as a number, not as text: `300`, ` 300 `, `300,0` and `300 Wh` are one
answer.

```yaml
- id: energy
  answer: "300"
  number: {unit: ["Вт·год", "Wh"], tolerance: 0, wrong_unit: {uk: ..., en: ...}}
```

Name every spelling of the unit. Another unit is wrong and gets `wrong_unit` at once.

The same stands in a quiz: a question of `type: number` has `answer: 300`, `why`, and may have `unit`, `tolerance` and
`traps` (`answer`, `why`). `unit` is one spelling, a list of accepted spellings (the first is shown) or the unit of each
language (`{uk: "Вт·год", en: "Wh"}`, all accepted). In a quiz the case of a unit counts (`mW` is not `MW`), in a task it
does not. Keep `type: output` for what code prints: it is compared exactly.
