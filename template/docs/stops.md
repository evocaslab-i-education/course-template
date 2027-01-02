# Where learners stop

The course site keeps each learner's answers in their browser and sends nothing by itself. To find the weak blocks,
ask learners for a **share file**, then read the files together.

## What a learner does

At the end of any page: "My progress", then "Show what I can share". The page shows the whole file; "Save this
file" saves exactly that text as `course-share-<course>.json`. The learner hands it over in the way you agree on.
Saving it sends nothing.

| The file holds (`course-share/1`) | It never holds |
| --- | --- |
| the course and its blocks: version, finished or not | a name, an id of the learner or of the browser |
| per question and exercise: number of tries, right or wrong at the first try, the week of it | typed text, an exact day or time |
| the ids of the choices in a wrong first answer; right or wrong a week or more later | another course of the same web address |

The file has no name inside, but the way it reaches you (an e-mail, an account) can name the sender. Keep the files
together and name them so that the names do not matter.

## What you do

Put the files into one folder, then:

```bash
uv run --script tools/course.py stops <folder>
```

With the packaged tool it is `course stops <folder>`. For each block, the weakest first:

- **started**: files that have the block; **finished**: of these, the ones that marked it done or passed its quiz
- **right at the first try**: first answers to its questions and exercises
- **most common wrong answer**: the question and the choices that most learners took at first
- **right again after a week**: questions answered again seven days or more later

The weakest block has the lowest share of right first answers; a block without answers is ranked by how many
finished it. `--json` prints the same counts for another program.

- Fewer than 5 learners behind a number give a count only, no percentage. In a small group a count can still point
  at one person: do not use it to judge anyone.
- A damaged file, a file of another course or any other file is refused and the rest are counted. The report names it
  by its place in the folder, sorted by name, and never by its name.
- Ask each learner for one file: the files have no id, so two files of one person count as two.
- Volunteers are not all learners. Someone who gave up early rarely sends a file.
