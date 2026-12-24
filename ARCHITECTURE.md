# Architecture

```mermaid
flowchart LR
  questions[copier.yml questions] --> copier[copier copy / update]
  template[template/] --> copier
  copier --> course[a course repo]
  course --> tool[tools/course.py and its parts]
  tool --> check[structure check, changelog, study pack]
  tool --> site[build/site: static pages]
  template -.same files.-> package[course command built by pyproject.toml]
```

| Part | What |
| --- | --- |
| `template/` | what a course gets; course-owned files are in `_skip_if_exists` of `copier.yml` |
| `template/tools/` | the course tool; `pyproject.toml` ships the same files as the `course` command |
| `scripts/render-check.sh` | renders both toolchains and runs each rendered course's gate |
| `scripts/update_ui.py`, `scripts/update_atlas.py` | pin the UI kit files and the Atlas release by hash |
| `tests/` | tests of the course tool |

Nothing runs as a service and no learner data is stored. The content format is `course/1`; its rules are in
[AGENTS.md](AGENTS.md) and [README.md](README.md).

Reviewed against the code on 2026-12-24.
