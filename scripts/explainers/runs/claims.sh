#!/usr/bin/env bash
# Usage: claims.sh: runs the Git and SQLite cases behind the sheets' warnings in temporary folders.
# Prints one "ok <claim>" or "FAIL <claim>" line per claim; exit 1 on any FAIL. No network, no containers.
set -uo pipefail
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_AUTHOR_NAME=a GIT_AUTHOR_EMAIL=a@example.com
export GIT_COMMITTER_NAME=a GIT_COMMITTER_EMAIL=a@example.com LC_ALL=C
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
bad=0
check() { # check <claim> <command...>
  local claim=$1
  shift
  if "$@" >/dev/null 2>&1; then echo "ok $claim"; else
    echo "FAIL $claim"
    bad=1
  fi
}
new() { # a fresh repository with one commit
  cd "$work" && rm -rf -- "$1" && git init -qb main "$1" && cd "$1" && echo tea >menu.txt && git add . && git commit -qm one
}
is() { [ "$(cat "$1")" = "$2" ]; }
index_is() { [ "$(git show ":$1")" = "$2" ]; }
fails() { ! "$@"; }

new w1 && echo old >plan.txt && git add . && git commit -qm plan && git rm -q --cached plan.txt && git commit -qm drop
echo mine >plan.txt && echo new >staged && git add staged && echo u >untracked
git reset -q --hard HEAD~1
check "reset --hard overwrites a new file that the target commit has" is plan.txt old
check "reset --hard removes a staged new file" test ! -e staged
check "reset --hard keeps other new files" test -e untracked

for how in switch merge pull; do
  new "w2-$how" && echo .env >.gitignore && git add . && git commit -qm ignore && git branch other
  git switch -q other && echo theirs >.env && git add -f .env && git commit -qm env && git switch -q main
  echo secret >.env
  case $how in
    switch) git switch -q other ;;
    merge) git merge -q other ;;
    pull) git pull -q . other ;;
  esac >/dev/null 2>&1
  check "$how overwrites an ignored file without a word" is .env theirs
done

new w5 && echo coffee >>menu.txt && git commit -qam two && git reset -q --keep HEAD~1
check "reset --keep writes files too" is menu.txt tea

new w6 && git init -q --bare "$work/w6.git" && git remote add origin "$work/w6.git" && git push -q origin main
git switch -qc pushed && echo a >a && git add a && git commit -qm a && git push -qu origin pushed && git switch -q main
check "branch -d deletes a pushed branch that is not merged" git branch -d pushed
git switch -qc ahead && git push -qu origin ahead && echo b >b && git add b && git commit -qm b && git switch -q main
git merge -q ahead
check "branch -d refuses a merged branch with a server copy that lacks commits" fails git branch -d ahead

new m1 && echo good >menu.txt && git add menu.txt && echo spoiled >menu.txt && git reset -q HEAD
check "reset --mixed loses a staged version that differs from the file" index_is menu.txt tea
check "reset --mixed keeps the file" is menu.txt spoiled

new m2 && echo good >menu.txt && git add menu.txt && echo bad >menu.txt && git restore --staged menu.txt
check "restore --staged loses a staged version that differs from the file" index_is menu.txt tea

new m3 && echo good >menu.txt && git add menu.txt && echo later >menu.txt && echo n >new && git stash push -qu && git stash pop -q
check "stash pop returns the file and new files" is new n
check "stash pop returns the edited file" is menu.txt later
check "stash pop loses a staged version that differs from the file" index_is menu.txt tea

new m4 && git branch side && echo a >a && git add a && git commit -qm a && git switch -q side && echo b >b && git add b && git commit -qm b
check "a plain pull joins nothing when both sides have commits" fails git pull -q . main
check "pull --no-rebase joins them" git pull -q --no-rebase --no-edit . main

new m5 && echo x >new.txt
check "diff does not show a new file" test -z "$(git diff)$(git diff --staged)"

new s2 && echo staged-text >menu.txt && git add menu.txt && git reset -q --hard
check "a staged text can still be found with fsck" grep -rq staged-text <(git fsck --lost-found >/dev/null 2>&1; cat .git/lost-found/other/*)

cd "$work" || exit 1
cat >sql.py <<'EOF'
import sqlite3, sys

db = sqlite3.connect(":memory:", isolation_level=None)
run = lambda q: db.execute(q).fetchall()
run("CREATE TABLE authors (id INTEGER PRIMARY KEY, name TEXT)")
run("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT, price INTEGER, author_id INTEGER REFERENCES authors (id))")
run("INSERT INTO books (title, price) VALUES ('a', 100), ('b', 200)")
run("CREATE INDEX books_price ON books (price)")
plan = lambda q: run("EXPLAIN QUERY PLAN " + q)[0][-1]
failed = 0


def check(claim, ok):
    global failed
    failed += not ok
    print("ok" if ok else "FAIL", claim)


check("SCAN can use the index", plan("SELECT price FROM books").startswith("SCAN") and "books_price" in plan("SELECT price FROM books"))
check("SEARCH can use another key", "PRIMARY KEY" in plan("SELECT * FROM books WHERE id = 1"))
run("BEGIN")
run("PRAGMA foreign_keys = ON")
check("PRAGMA foreign_keys does nothing inside BEGIN", run("PRAGMA foreign_keys") == [(0,)])
run("ROLLBACK")
run("CREATE TABLE books_copy AS SELECT * FROM books")
run("UPDATE books SET price = 0 WHERE id = 1")
run("DELETE FROM books WHERE id = 2")
back = "INSERT INTO books SELECT * FROM books_copy WHERE id NOT IN (SELECT id FROM books)"
run(back)
check("copying back returns deleted rows, not changed ones", run("SELECT price FROM books ORDER BY id") == [(0,), (200,)])
sys.exit(1 if failed else 0)
EOF
uv run --no-project --quiet python -I sql.py || bad=1
exit "$bad"
