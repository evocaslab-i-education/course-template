# User stories: course-template

Reviewed against the code on 2026-12-24.

One entry per goal a person reaches with the template.

## Index

| Id | Goal | Actor | Status |
| --- | --- | --- | --- |
| US-1 | start a course that checks itself | course author | planned |
| US-2 | take later template fixes as a reviewed diff | course author | planned |
| US-3 | study a block with an AI tutor without being handed the answers | learner | planned |
| US-4 | step through a program to see what each line changes | learner | planned |
| US-5 | pass over a block that is already known | learner | planned |
| US-6 | see which blocks to study again | learner | planned |
| US-7 | go on where the last visit ended | learner | planned |
| US-8 | see the way to a block and what it opens | learner | planned |
| US-9 | hear what changed in a finished block | learner | planned |
| US-11 | follow one path to a goal over several courses | learner | planned |

## US-1: start a course that checks itself

```yaml
schema: 1
id: US-1
actor: course author
goal: start a course that checks itself
why: so that a broken block is found before a learner meets it
status: planned
accept:
  - gwt: Given a new folder, when the template is copied into it and `just check` runs, then the gate passes.
```

## US-2: take later template fixes as a reviewed diff

```yaml
schema: 1
id: US-2
actor: course author
goal: take later template fixes as a reviewed diff
why: so that a course keeps its own text while its tools improve
status: planned
accept:
  - gwt: Given a course made earlier, when `copier update` runs, then its blocks and `course.yaml` are not overwritten.
```

## US-3: study a block with an AI tutor without being handed the answers

```yaml
schema: 1
id: US-3
actor: learner
goal: study a block with an AI tutor without being handed the answers
why: so that the exercise is still the learner's own work
status: planned
accept:
  - gwt: Given a block with an unsolved exercise, when `just pack` writes the study file, then no solution is in it.
```

## US-4: step through a program to see what each line changes

```yaml
schema: 1
id: US-4
actor: learner
goal: step through a program to see what each line changes
why: so that the same line can be seen to be right or wrong because of the lines before it
status: planned
accept:
  - gwt: Given a block with an explainer, when its page is read without scripts, then every step is there with its sentence.
  - gwt: Given the same page with scripts, when only the keyboard is used, then every step and case can be reached.
```

## US-5: pass over a block that is already known

```yaml
schema: 1
id: US-5
actor: learner
goal: pass over a block that is already known
why: so that time goes to what is new
status: planned
accept:
  - gwt: Given a block with a quiz, when the learner takes the quiz first and every first answer is right, then the block is marked done.
  - gwt: Given the same page, when one first answer is wrong, then nothing is marked.
```

## US-6: see which blocks to study again

```yaml
schema: 1
id: US-6
actor: learner
goal: see which blocks to study again
why: so that the next hour goes to the weakest ones
status: planned
accept:
  - gwt: Given answers to 3 or more questions of a block with one not right, when "My progress" opens, then the block is named.
  - gwt: Given fewer answers, when "My progress" opens, then no list of weak blocks is shown.
```

## US-7: go on where the last visit ended

```yaml
schema: 1
id: US-7
actor: learner
goal: go on where the last visit ended
why: so that no time goes to finding the place again
status: planned
accept:
  - gwt: Given a path with its first block done, when the first page opens, then its button leads to the next block of that path.
  - gwt: Given a browser without scripts, when the first page opens, then every path and block can be read and opened.
```

## US-8: see the way to a block and what it opens

```yaml
schema: 1
id: US-8
actor: learner
goal: see the way to a block and what it opens
why: so that the learner knows what to do first to reach a topic
status: planned
accept:
  - gwt: Given the tree with one block done, when a block is chosen by keyboard, touch or mouse, then its missing blocks are listed in order.
  - gwt: Given a block page without scripts, when it is read, then it names what the block needs and what it opens.
```

## US-10: see how the parts fit together

```yaml
schema: 1
id: US-10
actor: learner
goal: see in a picture how the parts of a topic fit together
why: so that places and ways are clear faster than from sentences
status: planned
accept:
  - gwt: Given a lesson with a picture, when it opens on a phone, light or dark, in any language of the course, then its names can be read without scrolling sideways.
  - gwt: Given a screen reader or a build without Atlas, when the lesson is read, then the same thing is said in words.
```

## US-9: hear what changed in a finished block

```yaml
schema: 1
id: US-9
actor: learner
goal: hear what changed in a finished block
why: so that only the changed part is studied again
status: planned
accept:
  - gwt: Given a block finished at version 1, when version 2 is published, then its page says what changed and the block stays done.
  - gwt: Given a raised version without an entry in `changes`, when `check` runs, then it fails.
```

## US-11: follow one path to a goal over several courses

```yaml
schema: 1
id: US-11
actor: learner
goal: follow one path to a goal over several courses
why: so that it is clear what to learn, in what order, to be able to do one thing
status: planned
accept:
  - gwt: Given a roadmap file, when `course roadmap site` builds it, then its page lists the stages in order and each block leads to its page, its place in the tree and its quiz.
  - gwt: Given a roadmap with an unknown block, a loop or a block before one that it requires, when `course roadmap check` runs, then it fails.
```
