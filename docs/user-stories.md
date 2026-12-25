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
