# Instructions for AI agents

The copier template of course repos (format `course/1`).

- This repo is meant to be public: no student data, no client or private names, no solutions to exercises.
- A file under `template/` reaches every course on `copier update`. Course-owned files are listed in `copier.yml`
  (`_skip_if_exists`).
- A new optional key in `course.yaml` keeps `course/1`; removing or re-meaning a key is `course/2`.
- Never edit on `main`; `just check` passes before a landing.
- Never weaken a generated course's gate without a `Gate-change:` line in the commit message.
