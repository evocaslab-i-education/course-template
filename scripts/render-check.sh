#!/usr/bin/env bash
# Render the template for each toolchain into a new temporary folder and run the course's own gate there.
#
# Usage: scripts/render-check.sh [python] [rust]   (default: both)
# Each folder is deleted when its toolchain is done, also after a failure or a stop.
# KEEP=1 keeps the folders for debugging and prints their paths.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
unset VIRTUAL_ENV
toolchains=("$@")
[ ${#toolchains[@]} -gt 0 ] || toolchains=(python rust)

work=""
cleanup() {
  [ -n "$work" ] || return 0
  if [ "${KEEP:-}" = 1 ]; then
    echo "kept: $work"
  else
    rm -rf -- "$work"
  fi
  work=""
}
# The output of a failing step is printed before the folder goes.
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

for toolchain in "${toolchains[@]}"; do
  work="$(mktemp -d "${TMPDIR:-/tmp}/course-render.XXXXXX")"
  echo "== $toolchain: $work"
  uvx copier@9.19.1 copy --quiet --defaults --vcs-ref=HEAD -d "name=demo-$toolchain" -d "title=Demo course" \
    -d "toolchain=$toolchain" "$root" "$work"
  (
    cd "$work"
    git init --quiet
    case "$toolchain" in
      python) uv lock --quiet ;;
      rust) cargo generate-lockfile --quiet ;;
    esac
    git add -A
    just check
    # The commit hook lints every Markdown file of the config's globs, so what the gate wrote must be ignored.
    npx --yes markdownlint-cli2@0.24.2
    # A gate that rewrites files would leave the course dirty.
    git diff --exit-code --stat
  )
  cleanup
done
