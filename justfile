# Course template: one gate, the same locally and in CI.
set quiet := true
set positional-arguments := true

# List the recipes.
default:
    just --list

# Test the course tool.
test:
    uv run --no-project --with pytest --with pyyaml --with markdown-it-py --with pygments --with typer pytest tests -q -p no:cacheprovider

# Build the tool as the installable command and start it.
install-check:
    uvx --refresh-package evocaslab-course-tool --from . course --help >/dev/null

# Copy the static files of the UI kit at a tag into the template, checked with the kit's manifest.
ui-update tag:
    uv run --script scripts/update_ui.py "$@"

# Pin a release of Atlas, which draws the technology tree, by the hashes of its archives.
atlas-update version:
    uv run --script scripts/update_atlas.py "$@"

# Print the tool's version and the commit of this checkout: the commit is what a course pins.
version:
    echo "course tool $(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml), commit $(git rev-parse HEAD) ($(git describe --always --tags --dirty))"

# Render both toolchains and run each course's own gate.
render *toolchains:
    scripts/render-check.sh "$@"

# Parse the Python files with the oldest Python that pyproject.toml declares.
parse:
    scripts/parse_check.py

# Draw the picture of ARCHITECTURE.md again; `--check` only says whether it is old.
architecture *flags:
    uv run --script scripts/architecture.py "$@"

# Lint and type-check the course tool itself, with the rules of a course.
engine-check:
    uvx ruff@0.15.0 check --config engine/ruff.toml template/tools engine/course engine/course_alias.py scripts/switch_engine.py
    uvx ruff@0.15.0 format --config engine/ruff.toml --check template/tools engine/course engine/course_alias.py scripts/switch_engine.py
    uv run --no-project --with basedpyright==1.37.4 --with markdown-it-py --with pygments --with pytest \
        --with pyyaml --with types-pygments --with types-pyyaml basedpyright --project engine/pyrightconfig.json

# The full gate: what CI runs.
check: parse (architecture "--check") engine-check test install-check render

# Scan for risks before publishing (needs `ommascan` on PATH and OMMASCAN_RULES, its rules folder).
scan:
    ommascan scan static . --rules "${OMMASCAN_RULES:?set OMMASCAN_RULES to the ommascan rules folder}" --preset public --format result

# A second name of the full gate, the same in all our repos.
q-check: check

# Tag v<version> locally after the gate; pushing the tag is separate.
release-tag version:
    scripts/release/tag.sh "$1"

# Check this repo with needs
[group('quality')]
[metadata('manual')]
q-needs-check:
    uvx --from evocaslab-needs==0.2.0 needs lint
