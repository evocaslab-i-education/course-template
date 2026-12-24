#!/usr/bin/env bash
# Set up this course on Linux or macOS: uv, just (with shell completion), `uv sync`, the VS Code extensions.
#
# Usage: setup/setup.sh [--apply] [--yes] [--doctor]
#   (no flag)  dry run: print every change that --apply would make, change nothing
#   --apply    make the changes; asks before it runs the uv installer, a pinned release checked by
#              sha256 (git must already be installed, and curl when uv is missing)
#   --yes      with --apply: do not ask, run the uv installer
#   --doctor   print each tool with its version or the exact fix line (and the paste-able report); changes nothing;
#              exit 1 when git, uv or just is missing
set -euo pipefail

EXTENSIONS=(
  ms-python.python
  ms-python.debugpy
  charliermarsh.ruff
  detachhead.basedpyright
  davidanson.vscode-markdownlint
  eamodio.gitlens
)
# The uv installer of one release, checked against its sha256 before it runs. To move the pin, change both lines.
UV_VERSION="0.13.16"
UV_INSTALLER_SHA256="dfc0f16c69c46a5c94a153d6f77c36705a272dbb98b0ec6ce5dcfc0d6bf3742a"
UV_INSTALLER_URL="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-installer.sh"
BUNDLED_NOTE="note: the Python extension also installs Pylance (ms-python.vscode-pylance) and Python Environments
      (ms-python.vscode-python-envs) by itself; the course settings keep Pylance's language server off."

mode="dry"
assume_yes=0
for arg in "$@"; do
  case "$arg" in
    --apply) mode="apply" ;;
    --doctor) mode="doctor" ;;
    --yes) assume_yes=1 ;;
    *) echo "usage: $0 [--apply] [--yes] [--doctor]" >&2; exit 2 ;;
  esac
done

cd "$(dirname "$0")/.."

have() { command -v "$1" >/dev/null 2>&1; }

# uv puts its tools (and `just`) here; a fresh uv install is not on PATH until the shell restarts.
uv_bin_dirs() { printf '%s\n' "${XDG_BIN_HOME:-$HOME/.local/bin}" "$HOME/.cargo/bin"; }
for dir in $(uv_bin_dirs); do
  case ":$PATH:" in *":$dir:"*) ;; *) [ -d "$dir" ] && PATH="$dir:$PATH" ;; esac
done

fix_line() {
  case "$1" in
    git) echo "Linux: sudo apt install git   macOS: brew install git (or xcode-select --install)" ;;
    uv) echo "run setup/setup.sh --apply, or see https://docs.astral.sh/uv/getting-started/installation/" ;;
    curl) echo "Linux: sudo apt install curl (macOS has it)" ;;
    just) echo "uv tool install rust-just" ;;
    code) echo "install VS Code from https://code.visualstudio.com, then run 'Shell Command: Install code command in PATH'" ;;
    node) echo "install Node LTS from https://nodejs.org (only for the Markdown check)" ;;
  esac
}

if [ "$mode" = "doctor" ]; then
  echo "== doctor =="
  echo "os: $(uname -srm)"
  red=0
  for tool in git uv just code node; do
    if have "$tool"; then
      echo "ok      $tool: $(command -v "$tool") ($("$tool" --version 2>&1 | head -n 1))"
    else
      case "$tool" in
        git | uv | just) level="MISSING"; red=1 ;;
        *) level="optional" ;;
      esac
      echo "$level $tool: not found. Fix: $(fix_line "$tool")"
    fi
  done
  if [ -x .venv/bin/python ]; then
    echo "venv python: $(.venv/bin/python --version 2>&1)"
  else
    echo "venv python: no .venv yet. Fix: uv sync --locked"
  fi
  if have code; then
    echo "installed extensions:"
    code --list-extensions 2>/dev/null | grep -Fix -f <(printf '%s\n' "${EXTENSIONS[@]}") || echo "  none of the course ones"
  fi
  if [ "$red" -eq 0 ]; then echo "doctor: all required tools found"; else echo "doctor: a required tool is missing"; fi
  exit "$red"
fi

run() {
  if [ "$mode" = "apply" ]; then
    echo "+ $*"
    "$@"
  else
    echo "would run: $*"
  fi
}

# Download the pinned installer, run it only when its checksum matches.
install_uv() (
  file="$(mktemp)"
  trap 'rm -f "$file"' EXIT
  curl --proto '=https' --tlsv1.2 -LsSf -o "$file" "$UV_INSTALLER_URL" || exit 1
  if have sha256sum; then
    sum="$(sha256sum "$file")"
  else
    sum="$(shasum -a 256 "$file")"
  fi
  if [ "${sum%% *}" != "$UV_INSTALLER_SHA256" ]; then
    echo "The uv installer does not match its pinned sha256: not run." >&2
    exit 1
  fi
  sh "$file"
)

# Add the uv bin dir to PATH and load the just completion in the shell's rc file, once.
add_completion() {
  local shell_name rc marker block
  shell_name="$(basename "${SHELL:-bash}")"
  case "$shell_name" in
    bash) rc="$HOME/.bashrc" ;;
    zsh) rc="${ZDOTDIR:-$HOME}/.zshrc" ;;
    *) echo "No completion set up for $shell_name; see: just --completions --help"; return 0 ;;
  esac
  marker="# just: uv tool bin dir on PATH, then completion (added by setup/setup.sh)"
  if grep -qsxF "$marker" "$rc"; then
    echo "ok: completion ($shell_name) already in $rc"
    return 0
  fi
  if [ "$mode" != "apply" ]; then
    echo "would add to $rc: PATH for the uv tools and the just completion ($shell_name)"
    return 0
  fi
  # One literal line per shell: nothing that eval reads is built from a variable.
  local line
  case "$shell_name" in
    bash) line='command -v just >/dev/null 2>&1 && eval "$(just --completions bash)"' ;;
    zsh) line='command -v just >/dev/null 2>&1 && eval "$(just --completions zsh)"' ;;
  esac
  block="$marker
export PATH=\"\$HOME/.local/bin:\$PATH\"
$line"
  printf '\n%s\n' "$block" >>"$rc"
  echo "Completion ($shell_name) added to $rc (open a new terminal)."
}

if have git; then
  echo "ok: git found"
else
  echo "MISSING: git. Fix: $(fix_line git)"
  if [ "$mode" = "apply" ]; then
    echo "Install git, then run this script again." >&2
    exit 1
  fi
fi

if have uv; then
  echo "ok: uv found"
else
  echo "MISSING: uv. It installs Python and the packages. Official installer, release $UV_VERSION:"
  echo "      $UV_INSTALLER_URL"
  echo "      The installer puts uv in ~/.local/bin and adds that folder to PATH in your shell profile."
  have curl || echo "MISSING: curl, which the installer needs. Fix: $(fix_line curl)"
  if [ "$mode" = "apply" ]; then
    have curl || exit 1
    answer="n"
    if [ "$assume_yes" -eq 1 ]; then
      answer="y"
    elif [ -t 0 ]; then
      read -r -p "Run this installer now? [y/N] " answer
    fi
    case "$answer" in
      y | Y | yes) install_uv ;;
      *) echo "Not installed. Pass --yes, or install uv yourself, then run this script again." >&2; exit 1 ;;
    esac
    PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$PATH"
    have uv || { echo "uv was installed but is not on PATH: open a new terminal and run this script again." >&2; exit 1; }
  else
    echo "would download, check the sha256 and run (after asking): $UV_INSTALLER_URL"
  fi
fi

if have just; then
  echo "ok: just found"
elif have uv; then
  run uv tool install --upgrade rust-just
else
  echo "would run: uv tool install --upgrade rust-just"
fi
add_completion

echo "uv sync creates .venv here with the course packages, and downloads Python 3.14 if the machine has none."
if have uv; then
  run uv sync --locked
else
  echo "would run: uv sync --locked"
fi

if have code; then
  for ext in "${EXTENSIONS[@]}"; do
    run code --install-extension "$ext"
  done
else
  echo "MISSING: the 'code' command; open VS Code and run 'Shell Command: Install code command in PATH', or install"
  echo "the extensions from the Extensions panel (the workspace recommends them)."
  for ext in "${EXTENSIONS[@]}"; do
    echo "not installed by this run: $ext"
  done
fi
echo "$BUNDLED_NOTE"

if [ "$mode" = "dry" ]; then
  echo "Dry run: nothing was changed. Run '$0 --apply' to make these changes."
else
  echo "Done. Check the result: $0 --doctor"
fi
