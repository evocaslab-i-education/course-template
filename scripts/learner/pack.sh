#!/usr/bin/env bash
# Make the archive that a learner gets: a sample course from the template, with one invented exercise and its pages.
#
# Usage: scripts/learner/pack.sh OUT_DIR   (writes OUT_DIR/sample-course-main.zip and the two learner scripts)
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
mkdir -p "$1"
out="$(cd "$1" && pwd)"
work="$(mktemp -d "${TMPDIR:-/tmp}/learner-pack.XXXXXX")"
trap 'rm -rf -- "$work"' EXIT

course="$work/sample-course-main"
uvx copier@9.19.1 copy --quiet --defaults --vcs-ref=HEAD -d name=sample-course -d "title=Sample course" \
  -d toolchain=python "$root" "$course"
cp "$here/ex_tickets_exercise.py" "$here/test_ex_tickets_exercise.py" "$course/blocks/intro/"
cd "$course"
uv lock --quiet
uv run --script tools/course.py site
cd "$work"
uv run --no-project python -m zipfile -c "$out/sample-course-main.zip" sample-course-main
cp "$here/learner.sh" "$here/learner.ps1" "$out/"
ls -l "$out"
