---
name: course-template
description: Create or edit a course made from this copier template (format course/1) - render it, add atomic blocks in two languages, run its gate, keep solutions out. Use when asked to start a course or change one that has a course.yaml.
license: MIT OR Apache-2.0
compatibility: Needs uv, just, git and Node.js; cargo for Rust courses.
---

# Course author helper

This skill runs no scripts of its own and downloads nothing.

1. A new course: follow "New course" in the template's README (`copier copy`). Later template changes come with
   `uvx copier update`; review the diff.
2. Read the course's `AGENTS.md` first: its content rules are binding.
3. A block is `blocks/<id>/` with `uk.md`, `en.md`, examples, exercises with tests, self-check and hints; list it in
   `course.yaml` (`blocks` and a path).
4. `just course` checks the structure and names what is missing; `just check` is the full gate; `just site` builds the
   pages. To read the findings as data: `uv run --script tools/course.py check --json` (an object with
   `schema_version` and `findings`: level, code, file, line, message; exit 1 on errors).
   `tools/course.py agent-help` lists every command, exit code and field.
5. Never write an exercise's solution into the course, and never add student data.
