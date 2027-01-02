# Roadmaps (`roadmap/1`)

A roadmap answers "what do I learn, in what order, to be able to do X". It is one YAML file that names blocks of
several courses by their ids, so no lesson text is copied. Keep it in any repository; a roadmap that names private
courses belongs in a private one.

```bash
course roadmap lock roadmaps/demo.yaml
course roadmap check roadmaps/demo.yaml
course roadmap site roadmaps/demo.yaml --out build/roadmap
```

`course` is the course tool; in a course repo it is `uv run --script tools/course.py`.

## The file

```yaml
format: roadmap/1
roadmap: demo-road                 # id, lower-case slug
version: 1
language: en
languages: [en, uk]                # every course must have them
title: {en: "Demo", uk: "Приклад"}
goal: {en: "Be able to do it.", uk: "Уміти це."}   # one sentence
uses:                              # as in course.yaml: alias, repo, full commit
  base: {repo: <owner>/<repo>, commit: <40 characters>}
stages:                            # in the order of study
  - id: start
    title: {en: "Start", uk: "Початок"}
    needs: [base:shell]            # blocks as <alias>:<block>, in the order of study
    optional: [base:extra]         # the learner may skip these
    choice:                        # optional: the learner takes one way
      - {id: one, title: {en: "One", uk: "Перший"}, needs: [base:one]}
      - {id: two, title: {en: "Two", uk: "Другий"}, needs: [base:two]}
    project: {en: "Make one thing.", uk: "Зробіть щось одне."}   # shows the stage is done
```

| Key | Where | Meaning |
| --- | --- | --- |
| `version`, `changes` | roadmap | as of a block: above 1, `changes` has an entry per version (`version`, `date`, `kind`: `fix`, `added` or `changed`, `text` per language) |
| `needs` | stage, choice | what the stage takes, often a part of a course |
| `optional` | stage | useful, not needed; no block may require it, not even another optional one |
| `choice` | stage | two ways or more; after the stage a learner has what every way has, and comes after `needs` of the stage |
| `project` | stage | one small result that shows the stage is done |

A file beside it, `<name>.lock.json`, holds the maps of the courses at their pins (no texts), as
`course.lock.json` does. A course that a roadmap names needs no `licence` in its `course.yaml`.

## What the check refuses

It reads only the file and its lock. `course roadmap lock <file> --check` compares the lock with the courses.

- another `format`, an unknown key, a missing text in a language, one block listed twice (also a needed block that
  an earlier stage had as optional);
- an unknown course alias or block;
- a loop of `requires`, also across courses;
- a wrong order: every block that a block requires stands before it, in `needs` of an earlier place. A block of a
  later stage, one that is only optional, one that only some ways of a choice have and one that no stage has do not
  count;
- a `version` above 1 without its `changes`.

## The pages

`site` writes `index.<language>.html` (the roadmap) and, under `courses/<course>/`, the site of each course that it
names and that is public, built from the course at its pin. So the three levels have one look: the roadmap, the technology tree of a
course and the block. It needs read access to the courses. Of a course only `course.yaml`, its lock and `blocks/`
are used; a file in a block that a browser could run (a page, a script, an SVG) is left out with a warning.

Before anything is written, each course is checked as it stands at its pin: `site` is a plain `https://` address,
`language` is one of `languages`, and its `course.lock.json` shows blocks only of repositories that `uses` of the
roadmap names (at any commit). Else nothing is built: name the repository in `uses` after you have read it.

The quizzes of a stage are its check for a learner who knows the topic already: the page links to each. Without an
account every course keeps its own progress in the browser; the roadmap page shows none.

The folder can go to any web server, so a course is built only when its own `course.yaml` says `visibility: public` at
the pin. The blocks of any other course stand on the page by title with "not public yet", without a link, and the
command names the course in a warning. The lock beside the roadmap still holds its whole map (no texts): keep a
roadmap that names private courses in a private repository.

## Rules for a reader

A program that hosts courses (a learning management system) may read the roadmap file itself.

- Refuse a `format` that is not `roadmap/1`, and ignore keys that you do not know.
- Resolve `<alias>:<block>` through `uses`. Progress attaches to `<course>/<slot>` of the block, as in
  [tree.json](tree-format.md), so one block counts once in every roadmap and course that holds it.
- A stage is done, as far as its blocks go, when every block of its `needs` and of one way of its `choice` is done.
  The project is checked by a person.
