# Changelog

Changes to the template and the course tool, newest first. No version is tagged yet; a course pins the template by
commit (`_commit` in its `.copier-answers.yml`). A course made from the template keeps its own changelog.

## 0.1.0 (not released yet)

### Changed

- A learner can save a share file: "My progress" shows it whole (blocks, right or wrong, tries, week; no name, typed
  text or time), and the site still sends nothing by itself. `course.py stops <folder>` reads such files and lists the
  blocks, weakest first; under 5 learners it gives counts only ([how](template/docs/stops.md),
  `B-270102-courses-show-where-learners-stop`).
  **To do in an existing course:** `copier update`. A course with a word file of its own adds the part `share`.
- `check` warns about five rules of a block that teaches, `course.py teaching` lists the blocks by score, and a
  `ready` lesson or practice needs a trial by a person in `blocks/<id>/trials.yaml`
  ([how](template/docs/teaching.md), `B-261227-courses-fable-review`).
  **To do in an existing course:** `copier update`; for each block that is `ready` and untried, set `draft` or name
  it in `course.yaml` under `teaching: {ready_without_trial: [<id>]}`. A course with a word file of its own adds
  the part `teaching`.
- `check` shows per language how often the right quiz choice is strictly the longest and strictly the shortest, and
  warns at 50 % or more with 20 questions or more, naming the worst ones. A course can make it an error with
  `quiz_length: {fail: true}`. The authoring rule is in `docs/quiz.md`: the choices of one question have similar length
  and detail; never pad the right answer (`B-270102-quiz-answer-length-gives-nothing-away`).
  **To do in an existing course:** `copier update`; rewrite wrong choices where `check` warns, then turn `fail` on.
- A new course's agent rules say it is public by default and that a client's course stays private.
  **To do in an existing course:** nothing; its `AGENTS.md` is its own.
- `next` follows the blocks of every path, not only the first; the pool of an `order` question never shows the answer
  order; `check --json` gives a path order error the code `order`. **To do in an existing course:** `copier update`.
- The list of code exercises on a block page shows each exercise's own number, the one `check <block>/<n>` takes. A
  block with a task on the page only no longer counts over it (`B-270101-desk-exercise-numbers`).
  **To do in an existing course:** `copier update`.
- A course can use the course tool as a pinned package in place of its copy in `tools/`:
  `scripts/switch_engine.py <course> --commit <commit>` ([how](template/docs/engine.md),
  `B-261227-fewer-copied-scripts`). After the first run it needs no network.
  **To do in an existing course:** nothing; switching is a choice.
- A learner who does not program is no longer told "no exercise there" for a typing slip: `check`, `next` and `hint`
  name the line of a file that Python cannot read and what to change (a decimal comma, a unit after a number, curly
  quotes, `x` for multiply), and `check` names a decimal comma that Python reads as two numbers. A new quiz type
  `number` (`answer`, `why`, optional `unit`, `traps`) accepts a decimal comma, spaces and the unit, and shows no
  words about code (`B-261227-course-answers-from-beginners`).
  **To do in an existing course:** `copier update`; change a question that asks for a calculated number from `output`
  to `number` (keep its id) and move the data of its `code` into the prompt. A course with words of its own for
  another language adds `quiz.amount`, `quiz.solution`, `quiz.numberunit`, `run.unreadable`, `run.slip_*` and
  `run.save`.
- A `number` question also takes `tolerance` and a list of spellings as its `unit`, and reads `1,500` both as one
  and a half and as fifteen hundred. A task line with `number` compares a typed number as a number
  ([docs/tasks.md](template/docs/tasks.md)).
  **To do in an existing course:** `copier update`.
- `course.py check` stops a test of an exercise after 10 seconds, or after a million printed characters, and says in plain
  words what happened and at which line; so also for `input()` and Ctrl+C. It ends what the tests started. The words of
  `pytest.fail(..., pytrace=False)` are shown, no longer "the test failed".
  **To do in an existing course:** `copier update`; a block whose tests need longer gets `check_seconds: <n>` in
  `course.yaml` ([docs/exercises.md](template/docs/exercises.md)).
- `course.py readable` makes a course readable on GitHub: a picture link leads to `pictures-<lang>.md`, the picture in
  words, and `README.md` says that the course is free, how long it takes and that a class may use it. `check` asks a
  public course to run it, and refuses a page of words that no longer matches its picture.
  **To do in an existing course:** `copier update`; for a public course run `uv run --script tools/course.py readable`.
- A front door for strangers: a new course's README starts with the steps to a first checked exercise, the pages of a
  public course end with the source, the licence and the report link, and `check` warns a public course that lacks
  this ([docs/going-public.md](template/docs/going-public.md)). `check <exercise>`, `next` and `hint` answer in the
  language of the system when the course has it (`COURSE_LANG` or `--lang` to choose).
  **To do in an existing course:** `copier update`. `README.md` and `course.yaml` stay yours: compare them by hand.
- `check` warns about a translation that is older than the text it was made from. `course.py translated <lang>
  <block>...` records in `translations.yaml` which text a translation follows; a language without a record is not looked
  at. **To do in an existing course:** `copier update`; nothing else, or record a language that was just compared.
- Russian is a language of the tool: `tools/course_words/ru.yaml`, the reading time, and code under a heading such as
  "Решение" is refused. A course's `terms` take phrases of any language with a word file (`avoid_ru`). "Report or
  suggest" stands in the languages of the course, no longer always in English and Ukrainian. The search finds «ё» as «е».
  **To do in an existing course:** `copier update`; nothing changes for a course in `uk` and `en`. To add Russian: `ru` in
  `languages`, then what `just course` names. A course with a `ru.yaml` of its own takes the one of the template.
- A learner's setup of a Python course is about 90 MB smaller: `basedpyright`, `ruff` and `prek` are in the group
  `authors` of `pyproject.toml`, which `just lint`, `types`, `hooks` and `check` install by themselves.
  **To do in an existing course:** `copier update`, move the packages if `pyproject.toml` shows a conflict, `uv lock`,
  and write `uv run --group authors <tool>` in recipes of your own.
- `course.py check` says when a Python function returns nothing although its header promises a value. A course with
  words of its own for another language adds `no_result` under `run`.
  **To do in an existing course:** `copier update`.
- [docs/going-public.md](template/docs/going-public.md): the one line that makes a course public, what is shown when only
  some of the linked courses are public, and the order of the steps.
  **To do in an existing course:** `copier update`.
- The first page of the site shows, once something is begun, up to three blocks that can be opened now (with how many
  each one opens) and the exercises whose last check failed on an earlier day. No account; all from the learner's log
  on the device ([design](docs/design/play-and-motivation.md)). A course with words of its own for another language
  adds `now`, `opens`, `map`, `again`, `again_rule` and `exercise` under `home`.
  **To do in an existing course:** `copier update`.
- `course.py check` prints the whole reason a test gives (`B-261227-course-test-messages-cut`): it was cut at 200
  characters and at the first line. Of a message written as `UA: … EN: …` only the half of the chosen language is
  shown; the limit is now 1000 characters, cut at a word and marked with `…`. The commands the tool and the block
  pages name keep `--lang`.
  **To do in an existing course:** `copier update`.
- Faults of the built pages, found by opening every page of 27 courses at the width of a phone: a link from a lesson to
  its hints or self-check leads to them (it led to a page that the site does not have); an answer that a lesson folds with
  `<details>` and `<summary>` is closed until asked (its tags were shown as text, with the answer); a long title wraps in
  the bar and in the links to the next block, so it is neither cut off nor wider than the screen; words in backticks show
  as code also in the reasons of materials and optional blocks, in "New here" and in the way to check an exercise.
  The language switch shows every language beside a long title. A `text` block is called "Output" only as the next block
  after something to run, under the same heading; else its label is "Text", and ```` ```output ```` always means output.
  The practice time says that it is an estimate. Every other HTML in a text stays text.
  **To do in an existing course:** `copier update`. A course with words of its own for another language adds
  `plain_text` to their `site` part.
- A course may use blocks of a course that is not public yet, also when it is public itself. The box, the site and the
  packs show the title and "not public yet" («ще не публічний») without a link, and nothing else of the other course;
  the lock keeps only the blocks that are used. Only `visibility: public` in the used course's `course.yaml` at the pin
  makes it public. In `tree.json` the `url` of such a block is `{}`; the format stays `course-tree/1`.
  `course.py public` in `just check` compares the declaration with the pin, offline; with `--online`, before the build
  in the Pages workflow, it opens every course declared public and fails when one does not open or cannot be read.
  `course.py links` opens them too; `check` and the build do not ask the network
  ([decision](docs/decisions/D-261226-needs-without-links.md)). A roadmap site builds only courses declared public and
  names the others.
  **To do in an existing course:** `copier update`. With `uses`: a used course that is public says
  `visibility: public`; move the pin to that commit (`just pin`), else its texts and links leave the site. Then run
  `just lock`. A copy of `pages.yml` in `.github/workflows/` gets the step `course.py public --online` by hand. A course with words of its own for another language adds `not_yet` to their `access` part.
- `check` warns about four things that second readers found in course after course: the task of an exercise is not on
  the page of a language; an exercise that is not solved, or solved wrong, ends as a yellow `xfailed`; a link to
  another repository of the course's owner does not say whether everybody can open it; the code of a block uses a skill that
  neither it nor its `requires` teach (the optional `skill_signs` adds words). The format stays `course/1`.
  **To do in an existing course:** `copier update`, then read the warnings; nothing is refused. A course with words of
  its own for another language adds the `access` part to them.
- `answers`: puts every code that a lesson or quiz of a block shows in the place of its Python exercises and runs their
  tests; what passes is an answer that the learner can copy, and a warning. `just check` of a Python course runs it.
  **To do in an existing course:** `copier update`, then `just answers`: change the sample or the exercise.
- A test of an exercise says why it fails in every language, by the mark `why(uk=..., en=...)`: the course's `conftest.py`
  loads it from `tools/course_why.py`, so a block copied to another course keeps its reasons. `course.py check` shows the
  reason in the learner's language. `mistakes.yaml` (`mistakes/1`) of a block records wrong answers, and the new
  `mistakes` warns when an exercise has fewer than two, or one passes or is refused without a reason; `just check` of a
  Python course runs it.
  **To do in an existing course:** `copier update`; a `conftest.py` of your own keeps its lines, gets
  `pytest_plugins = ["course_why"]` and loses its own mark `why`. Then `just mistakes`. A course with words of its own for
  another language adds `run.why`.
- Words in backticks show as code in what a version changed.
- A block that moves to a course in `uses` keeps its learners' marks: `moved: {<old block>: '<alias>:<block>'}` in
  `course.yaml`, or `<course>/<block>` for one that comes from there. The old name is added to `was`; no stored mark is
  rewritten. The format stays `course/1` ([decision](docs/decisions/D-261226-moved-blocks.md)).
  **To do in an existing course:** `copier update`; an entry in `moved` for each block that goes to another course. A
  course that uses one with `moved` runs `just lock` once.
- `check` refuses a block or course name that `origin/main` has and `course.yaml` lost, because learners' marks are kept
  under it. A renamed one goes to `aliases`; a removed one to the new optional `retired: [<name>]` of the course, whose
  names are never used again. The format stays `course/1`.
  **To do in an existing course:** `copier update`; a branch that removes a block names it in `retired`.
- Every lesson page of a public course ends with "Report or suggest · Повідомити або запропонувати", which opens the
  issue form `.github/ISSUE_TEMPLATE/lesson.yml` with the lesson, version and page filled in
  (`B-261226-course-catalogue-and-feedback`, [for authors](template/docs/feedback.md)). `feedback_email` adds an e-mail
  link. `check` now asks a public course for `site`, `title`, `description`, `licence` and a repository; a private course
  is not asked.
  **To do in an existing course:** `copier update`; in a public one set `visibility: public` and the four keys.
- A block can list up to five extra materials, each with a reason and a time, and give the author's estimate for its
  exercises; its page then shows reading, practice and optional time apart, as ranges
  (`B-261226-course-extra-materials-and-honest-times`, [for authors](template/docs/materials.md)). `just materials`
  counts the linked pages (numbers only, in `materials.lock.json`) and reports dead and changed links. `minutes` keeps
  its meaning and the format stays `course/1`.
  **To do in an existing course:** `copier update`; nothing else until a block gets `materials` or `time`. A course
  with words of its own for another language adds the `materials` part to them.
- A course hosted elsewhere can be connected to a learning system (`B-261225-course-tool-for-external-hosting`):
  `tree.json` names `author` and `version`, and a link with `#lms-connect&lms=<origin>` sends progress to that
  instance after the learner agrees. **To do in an existing course:** `copier update`.
- `samples`: runs the samples of the lessons that show their output and refuses one that prints something else, in every
  language. `just check` of a course runs it. A line `...` stands for any lines; a sample that cannot run says why on
  its fence (```` ```text not-run: <why> ````).
  **To do in an existing course:** `copier update`, then `just samples`: correct the outputs, name the reasons.
- `architecture`: Atlas draws `docs/architecture/<id>.svg` from `docs/architecture/pictures.yaml`, for a page that
  GitHub shows; `check` refuses an old picture (`B-261225-course-lesson-diagrams-by-atlas`).
  **To do in an existing course:** nothing; a course without that file is not touched.
- A block page lists its exercises with their files and last results (`B-261225-courses-in-the-editor`). Under
  `course.py serve` a result shows by itself after `course.py check`, without an import, with links that open the file
  in VS Code or Zed. A published site shows it after an import.
  **To do in an existing course:** nothing.
- Exercises work from the editor (`B-261225-courses-in-the-editor`, first part). `course.py check <exercise>` runs the
  tests of one exercise, names the file and line where it stopped and shows a hint; `next` and `hint` go with it, and
  results are kept in `build/course-progress.json`. Every course gets run buttons for VS Code, Zed and JetBrains IDEs
  (`docs/editors.md`; a Rust course had none), and a new course has a first exercise in `intro`.
  **To do in an existing course:** nothing; `copier update` adds the files.
- `roadmap check|lock|site <file>`: one goal over several courses in one file (`roadmap/1`), built as a page that
  links to the blocks, the technology tree and the quizzes of each course.
- `check` warns about a word that texts for learners avoid, with the better one (`tools/course_terms.yaml`). A course
  adds words of its own or allows one with a reason under `terms` in `course.yaml`. The list also covers common
  Ukrainian slang and transliterations of professional terms.
- The site has a new design. The first page shows the course, one button (start, or go on at the next block), what is
  due today and one path at a time as cards with their state; a block page has a list of contents, the place in the
  path, the blocks before and after, framed code with colours and a copy button, and its own look for the parts and
  notes it knows by their first words (`kinds` and `notes` in `tools/course_words/`). The tool now needs `pygments`:
  a Python course gets it in its dev group through `copier update`; run `uv lock` after it.
- A quiz run ends even when every answer is wrong: a wrong question comes back once in the run, then tomorrow.
- A course's workflows pin the `just` version and call `check.yml` with the self-repository form `$/`, and
  `needs.yaml` no longer tells anyone to pipe a download into a shell.
- `tree.json` (`course-tree/1`) also holds the paths, a `version` per block, the course's `commit` and the version of
  the tool, and is a documented contract (`docs/tree-format.md` of the template). Older readers keep working.
- The course tool parses on Python 3.12 again, as it declares (three files needed 3.14). A Python course formats
  `tools/` for 3.12, and `just parse` of the template checks it.
- The words of the tool are one file per language (`tools/course_words/`), and no other file holds text for learners.
- `check` refuses a path that puts a block before one it requires, and warns when a path leaves a required one out.
- The course tool is several files (`tools/course_*.py`, with `course.py` as the command). No command changed.
- `check` warns what a `draft` lesson or practice lacks for study without AI, and refuses a `ready` one that lacks it.
- Course texts are under CC BY 4.0 (before: CC BY-SA 4.0). The code licence stays MIT OR Apache-2.0.
- `course.lock.json` has version 2 with a digest; run `just lock` once after `copier update`.
- `just check` of a course also compares the lock with the sources it can read.
- The site turns only `https`, `http`, `mailto` and relative addresses into links, and copies only code, data and raster
  images of a shared block.

### Added

- Tasks on a page (`task-<n>.yaml`): code and small tables in `prompt` and `text`, and `before` for an `order` task with
  more than one right order ([docs/tasks.md](template/docs/tasks.md)). A reason written for one wrong choice is shown at
  the first miss, and the heading is "Task <n>".
  **To do in an existing course:** `copier update`; existing task files stay valid.
- An exercise on a page may draw new values at each try (`data`, `calc` and `keep` in `task-<n>.yaml`, a fixed set of
  operations). `check` walks 1000 start numbers, the only ones ever drawn, and refuses a task with no single answer,
  two options that read the same or an unfilled `{name}` in an answer; `?start=<number>` and
  `course.py task ... --start <number>` repeat one, and a failed try on the command line prints that command
  ([docs/tasks.md](template/docs/tasks.md)).
  **To do in an existing course:** `copier update`; exercises with fixed values stay as they are.
- `tools/judge.py` judges a test that the learner writes: it must pass on a correct program and fail on wrong ones.
  `also_right` names programs that keep the promise in another way, so a test that is too strict is refused with the
  reason (`docs/exercises.md`).
  **To do in an existing course:** `copier update`; a course with its own `tools/judge.py` takes this one.
- A closed part "In the simplest words" beside a hard idea, and a warning for blocks with nothing to try on the
  page. To do in an existing course: `copier update`, then read `docs/simple-words.md`.
- Exercises answered on the block page (`blocks/<id>/task-<n>.yaml`, `task/1`): choose, sort, order, a small
  table, a short text and made-up examples, with a hint before the reason. `course.py task` judges the same
  data. `check` now names the line of a typing slip instead of "no exercise there"
  ([docs/tasks.md](template/docs/tasks.md)).
- A block can carry its own HTML pages, such as an explainer or a cheat sheet: `pages: [join.html, join.js]` in
  `course.yaml`, plain files of the block folder. `check` and the site build refuse inline scripts, files of another
  host and scripts that call the network. The builder of the trilingual explainers and cheat sheets is in
  `scripts/explainers/` ([how](docs/explainers.md)).
- The site no longer copies a `.html`, `.htm`, `.js` or `.mjs` file of a block folder that `pages` does not name;
  `check` warns about each. **To do in an existing course:** `copier update`, then name the ones that must stay.
- A block page has a small map (what it needs, itself, what it opens) and ends with the blocks it opened. On the tree
  page choosing a block lights up its path and shows the missing blocks in order; on a phone the tree is a list.
- `changes` of a block in `course.yaml`: what each version changed (`version`, `date`, `kind` fix, added or changed, and
  a sentence per language). The site says "updated since you finished it", keeps the mark, and has a page "What is new".
  **To do in an existing course:** `check` now refuses a block with `version` 2 or more that has no entry for it.
- Live progress: a learning system that hosts the site can link to it with `#lms-connect`; the page then asks it for an
  access and sends the learner's marks and answers there by itself, also those made offline. Without that nothing is
  sent, as before. The contract (`course-live/1`) is in `docs/tree-format.md` of the template.
- Pictures in a lesson: `blocks/<id>/pictures.yaml` (format `pictures/1`) keeps small models, and Atlas draws them where
  the text says `[caption](pictures.yaml#id)`, with the names in the language of the page, in light and dark, and with
  the same thing in words below. Without Atlas the page shows the words. `check` refuses a broken model, a missing
  language, a picture that no text shows and one that is too wide for a phone.
- Optional keys in `course.yaml` for the first page: `title` and `description` of the course (a line per language) and
  `minutes` of a block. An existing course adds them by hand; without a title the page shows the course's name.
  A new course starts with its English title only, and `check` reminds of a missing language.
- A block page offers its quiz first ("Know this already?"; all right at the first try marks the block done), "My progress"
  names the learner's weakest blocks, authors have a rule for how help goes down per round, and `check` warns about
  a block with code whose quiz has no `output` or `line` question.
- A program to step through: `blocks/<id>/explainer.yaml` (format `explainer/1`) draws the stack and the heap line by
  line, asks "what happens now?" first, and stands on the page as figures one under another without a script.
- The site has a search over the blocks on its first page, and a zip of the whole site (`offline.zip`, linked
  there) that reads from a disk without a network.
- `just host` in a course serves the site to the network from a pinned nginx container, for a school's own host.
- A third form of exercise, `Exercise <n> (fix).`: given code that is wrong, to be corrected. `just check` runs its
  tests (`course.py fixes`) and fails when none of them fails. A course made before adds that line to its `justfile`
  through `copier update`.
- A second form of exercise, `Exercise <n> (complete).`: a part of the body is given and the learner fills the gaps. The
  check, the tests and the study pack treat it like the first form; it is solved when no gap is left.
- Warm-up: a block that `deepens` another starts with up to three quiz questions of the earlier block: those the
  repetition schedule names, else the first ones. Answers count for those questions; `open` questions are left out.
- A topic that comes back: `deepens` in a later block names the earlier one and what it `adds`. The earlier page says
  "Enough for now" and what was left out, the later page says where the topic was used. `check` refuses a later round
  that does not require the first, and warns when nothing stands between them or the first has no quiz.
- A quiz per block: `blocks/<id>/quiz.yaml` (format `quiz/1`), every choice with an explanation in
  each language. The page asks one question at a time in a shuffled order and explains the chosen answer first;
  without a script it is a list with closed answers. `check` refuses a broken quiz. A new course has a sample one.
  Not yet: variants of a question (`group`), and a CI comparison that asks for a higher `rev`.
- Quiz types `output` (type what the code prints), `line` (pick a line), `order` (put lines in order, with move
  buttons) and `open` (rate your own answer against a model answer and points; what is typed is never stored).
- `course.py quiz --draft <block>` starts a `quiz.yaml` from the self-check of a block and leaves marked gaps
  that `check` refuses. A block with a `quiz.yaml` needs no self-check file to be `ready`.
- `just mcp` (`course.py mcp`): the course as tools of an AI client, MCP over stdio (2026-07-28 and the
  `initialize` revisions). No tool shows an answer before a try is written to `build/course-progress.json`;
  an open answer is never counted.
- `just serve` (`course.py serve`): the course on 127.0.0.1 with feedback on open answers from a model on the same
  machine, marked as a draft. For each point of a good answer it says said, missing or unclear and shows the
  learner's own words; no grade, nothing saved, no other address accepted. The page names that address, a Cancel
  button or leaving the question ends the model call, and a quote needs three words or 12 characters.
- The study pack of a block holds the questions, answers and explanations of its quiz.
- Repetition: a page "Due today" brings answered questions back after 1, 3, 7, 21 and 60 days, at most 10, 20 or
  40 a day, and the learner can go on; a wrong answer returns in the same run after three other questions, or
  once at the end when fewer are left; a block shows when it is learned.
- An answer log in the browser (`course-progress/2`): every page can export it to a file and import one; two logs
  merge without loss. It warns when the browser does not keep it. Earlier block marks still count.
- Atlas (evocaslab/atlas) 0.2.0 draws the technology tree: a release pinned by hash in `tools/course_atlas.json`,
  downloaded once by the site build; no Rust needed. Without a network, or on Windows, the tool draws a simpler picture.
  `COURSE_ATLAS` names another binary.
- The site uses the tokens, theme switch, language switch, cards and badges of the shared UI kit, evocaslab/ui, copied at
  a release tag and checked by hash (`tools/course_ui/`). A theme switch: light, dark, system.
- Names for skills: `skills` in `course.yaml` gives each skill of `provides` a title per language; the tree and the study
  packs show it instead of the id. `check` names a missing one, and warns when a course has no `skills` yet.
- A language switch on every page ("EN", "UA") that keeps the page. The choice is remembered: the start page opens in it,
  else in the language of the browser. `hreflang` links, complete ones when `course.yaml` has `site`.
- A new course language needs its texts, its titles, one entry in `languages` and one word file,
  `tools/course_words/<code>.yaml`; `check` names every missing or unknown word.
- The tree page says where to start and has a legend of the done, available and locked marks. A cut download of Atlas
  is a warning (an error for a deploy), no longer a traceback.
- Optional blocks: `importance: optional` and `needed_by` (which blocks make it useful, and when). The tree, the pages
  and the study packs show them; without the keys the tree page has no new text. A box of
  another course now has square corners instead of a dashed edge, which means optional.
- `course.py pack`: a study pack per block for any AI tutor, with rules for the tutor before the material and the main
  ones again after it, for small models; per path or course one file per block and an index. The site offers it for
  copy and download.
- One form for exercises and their tests, which `check` enforces; a pack is refused when the tool finds a solution.
- Optional `self-check.<lang>.md` and `hints.<lang>.md` in a block, shown on its page.
- The technology tree: `tree.json` and a page made from `requires` and `provides`, linked courses included. Progress
  stays in the browser.
- Courses use blocks of other courses at a pinned commit: `uses`, `course.lock.json`, `just lock`, `just pin`.
- One reference form for blocks, practices, explainers and skills; `see` links of a block; `aliases` for old names.
- `licence` and `authors` per course and block; the check refuses a text whose licence does not fit the course.
- The course tool is also a command, `course`, started with `uvx` from a commit of this repository.
- `autofix.yml`: on a pull request, CI commits what the fixers change.
- The first version of the template: content format `course/1`, Python and Rust courses, one gate, hosted CI, a static
  site and a changelog from commit messages.

### Fixed

- A commit after `just check` no longer fails on Markdown that the build wrote: markdownlint ignores `build/` and
  `target/`.
- The Pages workflow draft pinned a commit of `actions/deploy-pages` that does not exist.
- A pin to a commit that the source repository does not have is an error, not "no access".
- Two versions of one block in a path, and cycles across repositories, are also found after a rename.
