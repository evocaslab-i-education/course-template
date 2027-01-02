#!/usr/bin/env bash
# Usage: scripts/release/tag.sh <version>
# Tags v<version> locally when the version matches pyproject.toml, main is clean and the gate passes. Pushing the tag is
# a separate step.
set -euo pipefail
version="${1:?usage: scripts/release/tag.sh <version>}"
tag="v${version}"
declared="$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml)"
[[ "${version}" == "${declared}" ]] || { echo "release: pyproject.toml says ${declared}, not ${version}" >&2; exit 1; }
[[ "$(git rev-parse --abbrev-ref HEAD)" == main ]] || { echo "release: not on main" >&2; exit 1; }
[[ -z "$(git status --porcelain)" ]] || { echo "release: the tree is not clean" >&2; exit 1; }
just q-check
[[ -z "$(git status --porcelain)" ]] || { echo "release: the gate changed files" >&2; exit 1; }
git tag -a "${tag}" -m "Release ${tag}"
echo "release: created ${tag}"
