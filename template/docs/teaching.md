# Blocks that teach

A course can be consistent and its exercises fair, and still teach by telling. These five rules change the order, not
the amount of text. `course.py check` warns about each rule that it can see, in the language of the course.

## The five rules

| Rule | What to write | What `check` sees (name of the warning) |
| --- | --- | --- |
| Do and predict first | In the first minutes the learner runs one thing and guesses the result before it is explained. | `**Guess first**` or `**Your turn**` before the second new `##` part (`early-task`) |
| One idea per step, with a task that cannot be copied | The task changes something that the text did not show: a worked example, then one with gaps, then alone. | The same mark; no more than 5 new words in code before the first task (`terms`) |
| Every answer says why, and a wrong one names the mistake | Record the mistakes that people make. | Every Python exercise has an entry in `mistakes.yaml` (`wrong-answers`) |
| Old ideas come back | Open with two or three questions on earlier blocks, answered from memory. | The first `##` part is `From memory` and asks a question (`recall`); not for a first block |
| The last task has no recipe | Name the goal in the learner's words, not the commands; mix in older ideas. | `**No recipe**` somewhere in the text (`open-task`) |

The marks in the other languages are in `tools/course_words/<code>.yaml` under `teaching`, for Ukrainian
`З пам'яті`, `Ваша черга`, `Спершу вгадайте` and `Без підказок`. A mark is a heading, or the bold start of a
paragraph. Only the text in the course's own `language` is read, and only lessons and practices that are not stubs.

A mark shows that a task is there, not that it is a good one. The word count is rough: it counts code spans that no
required block of this course has.

Sources: Richland, Kornell and Kao 2009 and Kapur 2008 (guess first); Renkl and Atkinson 2003 (worked examples that
fade); Shute 2008 and Hattie and Timperley 2007 (feedback); Roediger and Karpicke 2006, Cepeda et al. 2006 and
Dunlosky et al. 2013 (recall, spread over time); Parsons and Haden 2006 (putting ready lines in order). The limit of 5
words, and the marks, are our own choices.

## Which block next

```bash
uv run --script tools/course.py teaching
```

The blocks of the course by the share of rules they follow, lowest first. Name more course folders after the command
to get one list over several courses.

## Trials by a person

A lesson or practice is `ready` only after one person has finished it. A model that reads the block can point at
unclear places; it is never the trial.

Watch or ask, then write `blocks/<id>/trials.yaml`:

```yaml
format: trial/1
trials:
  - date: 2027-01-31
    finished: true
    minutes: 40
    stopped_at: 3
    first_wrong: exercise-1
    later: {date: 2027-02-07, right: true}
```

- `finished`, `minutes` and `date` are always there. Only a trial with `finished: true` counts for `ready`.
- `stopped_at`: the number of the `##` part where the person stopped or was stuck longest.
- `first_wrong`: the first wrong answer: `exercise-<n>`, `task-<n>` or the id of a quiz question.
- `later`: one question asked again about a week after, and whether the answer was right.

The file holds nothing about the person, and `check` refuses any other key, a comment or an anchor. Keep who tried it,
and their words, outside of git.

A block that was `ready` before this rule may wait: name it in `course.yaml`, and `check` only warns.

```yaml
teaching: {ready_without_trial: [intro]}
```
