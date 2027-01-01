# Why course-template

A technical course kept in git changes often: examples break, a second language falls behind, a lesson is wanted in a
second course, and a better check written for one course has to reach the others. `course-template` is for that. A
course is small blocks in Markdown with declared prerequisites, several paths over the same blocks, texts in more than
one language, examples with tests, blocks taken from another course at a pinned commit, and template changes that
arrive as a diff with `copier update`.

## When not to use it

- Your course is one linear text in one language. A book tool is simpler.
- You need graded homework, exams or per-student variants.
- An LMS has to import the course, record grades or enforce the order.
- You want learners to run code in the browser.
- Your examples are neither Python nor Rust.

## Compared with

Checked on 2026-12-31.

| Alternative | Best at | Pick it instead when |
| --- | --- | --- |
| [Exercism track format](https://exercism.org/docs/building/tracks/config-json) | Exercises in git that name the concepts they need and unlock in that order, each [with a test suite and a reference solution](https://github.com/exercism/docs/blob/main/building/tracks/concept-exercises.md) | You build a programming language track for the Exercism site |
| [Open edX](https://github.com/openedx/openedx-platform) | A full LMS: [library content that courses update after comparing old and new](https://github.com/openedx/docs.openedx.org/blob/main/source/educators/how-tos/course_development/sync_a_library_update_to_your_course.rst), and [subsections locked until a minimum score](https://github.com/openedx/docs.openedx.org/blob/main/source/educators/how-tos/configure_prerequisite_content.rst) | You run a platform with accounts and grades |
| [PrairieLearn](https://github.com/PrairieLearn/PrairieLearn) | Randomized, autograded homework and exams from a git repository; [questions can be shared between courses](https://github.com/PrairieLearn/PrairieLearn/blob/master/docs/contentSharing.md) (beta) | Grades matter and every student needs a variant |
| [mdBook](https://github.com/rust-lang/mdBook/blob/main/guide/src/cli/test.md) with [mdbook-i18n-helpers](https://github.com/google/mdbook-i18n-helpers/blob/main/i18n-helpers/USAGE.md) | A book whose Rust examples are tested, with translations that are marked fuzzy when the source paragraph changes | Your Rust course is one book and stale translations are your main problem |
| [Quarto](https://quarto.org/docs/books/) | Books and sites in several formats, with [code run when the document is rendered](https://quarto.org/docs/computations/python.html); [babelquarto](https://github.com/ropensci-review-tools/babelquarto) renders several languages | You want one linear text with plots, also as PDF |
| [Jupyter Book](https://jupyterbook.org/stable/) | Books on MyST that can [embed content of other MyST sites](https://mystmd.org/guide/embed) and [run notebooks](https://mystmd.org/guide/execute-notebooks) (execution is in beta) | Your lessons are notebooks |
| [LiaScript](https://github.com/LiaScript/LiaScript) | Interactive Markdown courses read in the browser, with an [exporter to SCORM, IMS and xAPI](https://liascript.github.io/exporter/) | You want no build step, or one file for an LMS |
| [The Carpentries Workbench](https://carpentries.github.io/sandpaper-docs/) | Lessons where content and tools are kept apart, so the tools are updated without editing the lesson | You write linear workshop lessons |
| [Antora](https://docs.antora.org/antora/latest/playbook/content-source-url/) | One site built from several git repositories, at chosen [branches](https://docs.antora.org/antora/latest/playbook/content-branches/) or [tags](https://docs.antora.org/antora/latest/playbook/content-tags/) | You publish versioned documentation, not a course |
| [SCORM](https://scorm.com/scorm-explained/technical-scorm/sequencing/) and [Common Cartridge](https://www.1edtech.org/standards/cc) packages | Courses that move between LMSs; SCORM 2004 can set the order in which parts are delivered | The institution asks for an LMS package |

Where others are better: PrairieLearn and Open edX grade learners, this template does not. mdbook-i18n-helpers notices
a changed paragraph; the check here does not. It fails on a missing language text of a block on a path, and on a quiz or
self-check that differs in shape between languages, but a text changed in one language only passes. The Workbench keeps
its tools out of the lesson; a course made here holds a copy of the course tool that `copier update` refreshes.

What this template has together, in plain files in one repository: `requires` and `provides` on each block with a check
for cycles and for the order of every path, several paths, languages checked side by side, `pytest` or `cargo test` in
the course's gate, `uses` pinned to a commit with a lock file, and template updates. Each part exists somewhere above.
None of the pages opened describes one system with all of them; that is not proof that none exists. For one course by
one author, a book tool and a CI job that runs the examples are enough.

## What stays out

Grading, student accounts and data, LMS packages and running code in the browser. A platform or an LMS does those.

## Sources

Opened on 2026-12-31: every page linked in the table, with the READMEs of the linked GitHub repositories where the link
is a repository, and the [PrairieLearn documentation index](https://github.com/PrairieLearn/PrairieLearn/blob/master/docs/index.md).
The GitHub documentation files were read as their source text. Moodle's page on restricted activities refused the
request, so Moodle is not listed. The list is not complete; other tools may exist.
