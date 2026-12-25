# Architecture

![copier makes a course from template/ and the answers to copier.yml; the course has a copy of the course tool, which
checks the course and builds its site and study packs; pyproject.toml builds the same files of the tool as the command
course.](docs/architecture/parts.svg)

Atlas draws the picture from [pictures.yaml](docs/architecture/pictures.yaml), in the same format as the pictures of a
lesson: change the model, then run `just architecture`. `just check` refuses an old picture.

| Part | What |
| --- | --- |
| `template/` | what a course gets; course-owned files are in `_skip_if_exists` of `copier.yml` |
| `template/tools/` | the course tool; `pyproject.toml` ships the same files as the `course` command |
| `scripts/render-check.sh` | renders both toolchains and runs each rendered course's gate |
| `scripts/update_ui.py`, `scripts/update_atlas.py` | pin the UI kit files and the Atlas release by hash |
| `scripts/architecture.py` | draws the picture above |
| `tests/` | tests of the course tool |

Nothing runs as a service and no learner data is stored. The content format is `course/1`; its rules are in
[AGENTS.md](AGENTS.md) and [README.md](README.md).

Reviewed against the code on 2026-12-25.
