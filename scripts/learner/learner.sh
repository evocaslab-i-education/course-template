#!/usr/bin/env bash
# Do on macOS or Ubuntu what a learner does: unpack the course, install uv, open a new terminal, solve an exercise.
#
# Usage: learner.sh ZIP HOME_DIR pipe|file
#   HOME_DIR  a folder to use as the learner's home: made new, so no uv, cache or shell settings are in it
#   pipe|file run the uv installer from the pipe, or download it, then run it
# Writes messages.txt (what the exercise printed) to the current folder and a table to $GITHUB_STEP_SUMMARY.
# Bash 3.2: this runs on macOS as it comes.
set -uo pipefail

zip="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
home="$2"
way="$3"
messages="$PWD/messages.txt"
summary="${GITHUB_STEP_SUMMARY:-/dev/null}"
system="$(uname -s)"
course="$home/Downloads/sample-course-main"
exercise="blocks/intro/ex_tickets_exercise.py"
test="uv run pytest --runxfail blocks/intro/test_ex_tickets_exercise.py"
bad=0

row() { echo "RESULT $1: $2"; echo "| $1 | ${2//|//} |" >>"$summary"; }
# expect NAME TEXT OUTPUT: the output must hold the text.
expect() {
  case "$3" in
    *"$2"*) row "$1" "ok: $2" ;;
    *) row "$1" "FAILED: no '$2'"; printf '%s\n' "$3"; bad=1 ;;
  esac
}
# Run a command as in a new terminal window: nothing of this process's environment, only what the shell reads itself.
# Terminal on macOS opens a login shell; a terminal on Ubuntu does not. The runner has a Python that a learner has
# not, so uv is told to download one.
terminal() {
  if [ "$system" = Darwin ]; then
    env -i HOME="$home" USER="$USER" LOGNAME="$USER" TERM=xterm-256color UV_PYTHON_PREFERENCE=only-managed LANG=uk_UA.UTF-8 /bin/zsh -lic "$1" 2>&1
  else
    env -i HOME="$home" USER="$USER" LOGNAME="$USER" TERM=xterm-256color UV_PYTHON_PREFERENCE=only-managed LANG=C.UTF-8 \
      PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin bash -ic "$1" 2>&1
  fi
}
received_kb() {
  if [ "$system" = Darwin ]; then
    netstat -ibn | awk '$3 ~ /^<Link/ && $1 !~ /^lo/ { sum += $(NF-4) } END { printf "%d\n", sum / 1024 }'
  else
    # Only the interface of the default route: a cloud machine shows the same traffic on two.
    awk '$2 == "00000000" { print $1; exit }' /proc/net/route |
      xargs -I{} cat /sys/class/net/{}/statistics/rx_bytes | awk '{ printf "%d\n", $1 / 1024 }'
  fi
}
free_kb() { df -Pk "$home" | awk 'NR == 2 { print $4 }'; }
mb() { echo "$((($1 + 512) / 1024)) MB"; }

mkdir -p "$home/Downloads"
[ "$system" = Linux ] && cp /etc/skel/.[a-z]* "$home/"
{ echo "### $system, home \`$home\`, installer: $way"; echo; echo "| Step | Result |"; echo "| --- | --- |"; } >>"$summary"
row "uv before" "$(terminal 'command -v uv || echo none' | tail -1)"

cd "$home/Downloads" || exit 1
if [ "$system" = Darwin ]; then ditto -x -k "$zip" .; else unzip -q "$zip"; fi
expect "unpacked" "course.yaml" "$(ls "$course")"

down0=$(received_kb); free0=$(free_kb)
if [ "$system" = Darwin ]; then
  fetch_pipe='curl -LsSf https://astral.sh/uv/install.sh | sh'
  fetch_file='curl -LsSf https://astral.sh/uv/install.sh -o uv-install.sh && sh uv-install.sh'
else
  fetch_pipe='wget -qO- https://astral.sh/uv/install.sh | sh'
  fetch_file='wget -q https://astral.sh/uv/install.sh -O uv-install.sh && sh uv-install.sh'
fi
if [ "$way" = pipe ]; then installed="$(terminal "$fetch_pipe")"; else installed="$(terminal "cd; $fetch_file")"; fi
printf '%s\n' "$installed"
expect "installer" "everything's installed!" "$installed"
down1=$(received_kb); free1=$(free_kb)

expect "new terminal: uv --version" "uv 0." "$(terminal 'uv --version')"
expect "wrong folder" "No such file or directory" "$(terminal "uv run python $exercise")"
expect "wrong folder: uv sync" 'No `pyproject.toml` found' "$(terminal 'uv sync')"

inside() { terminal "cd \"$course\" && $1"; }
first="$(inside "uv run python $exercise")"
printf '%s\n' "$first"
expect "program, wrong answer" "44444444 coins" "$first"
down2=$(received_kb); free2=$(free_kb)

wrong="$(inside "$test")"
printf '%s\n' "$wrong"
expect "test, wrong answer" "2 failed" "$wrong"
expect "test explains in Ukrainian" "Чому: спершу" "$wrong"

fixed="$(sed 's/typed \* 8/int(typed) * 8/' "$course/$exercise")"
printf '%s\n' "$fixed" >"$course/$exercise"
expect "program, right answer" "32 coins" "$(inside "uv run python $exercise")"
right="$(inside "$test")"
expect "test, right answer" "2 passed" "$right"

row "download: uv" "$(mb $((down1 - down0)))"
row "download: Python and packages" "$(mb $((down2 - down1)))"
row "disk: uv" "$(mb $((free0 - free1)))"
row "disk: Python and packages" "$(mb $((free1 - free2)))"
row "disk: the whole home folder" "$(mb "$(du -sk "$home" | awk '{ print $1 }')")"
printf '%s\n--- solved ---\n%s\n' "$wrong" "$right" >"$messages"
exit "$bad"
