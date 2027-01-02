#!/usr/bin/env bash
# Every output shown in git-moves.html and sheet-git.html comes from this script.
set -u
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null LC_ALL=C TZ=UTC
export GIT_AUTHOR_NAME=Olena GIT_AUTHOR_EMAIL=olena@example.com GIT_COMMITTER_NAME=Olena GIT_COMMITTER_EMAIL=olena@example.com
export GIT_AUTHOR_DATE='2026-01-05T10:00:00Z' GIT_COMMITTER_DATE='2026-01-05T10:00:00Z'
w=$(mktemp -d "$1/repo.XXXX"); cd "$w"
r(){ echo "\$ $*"; "$@" 2>&1; echo "[exit $?]"; }
r git init -b main
echo tea > menu.txt; r git add menu.txt; r git commit -m "Add tea"
echo coffee >> menu.txt; r git add menu.txt; r git commit -m "Add coffee"
r git log --oneline
r git switch -c cocoa
r git log --oneline
r git branch -v
echo cocoa >> menu.txt; r git add menu.txt; r git commit -m "Add cocoa"
r git log --oneline --graph --all
r git switch main; r cat menu.txt
r git switch cocoa
r git reset --hard HEAD~1; r cat menu.txt; r git log --oneline; r git reflog
r git reset --hard 'HEAD@{1}'; r cat menu.txt; r git log --oneline --graph --all
echo "== soft and mixed"
r git reset --soft HEAD~1; r git status --short; r git reset --hard 'HEAD@{1}'
r git reset HEAD~1; r git status --short; r cat menu.txt; r git reset --hard 'HEAD@{1}'
echo "== unsaved edits die"
echo milk >> menu.txt; r git status --short; r git reset --hard HEAD; r git status --short
echo milk >> menu.txt; r git restore menu.txt; r cat menu.txt
echo milk >> menu.txt; r git add menu.txt; r git restore --staged menu.txt; r git status --short; r git restore menu.txt
echo note > new.txt; r git reset --hard HEAD; r git status --short; rm new.txt
echo "== switch with edits"
echo milk >> menu.txt; r git switch main; r git restore menu.txt
echo "== delete branch"
r git switch main; r git branch -d cocoa; r git branch -D cocoa; r git reflog; r git switch -c rescued 'HEAD@{1}'; r git log --oneline
echo "== revert, amend, abort"
r git revert --no-edit HEAD; r git log --oneline; r git commit --amend -m "Take cocoa off"
r git switch main; echo latte >> menu.txt; r git commit -am "Add latte"
r git switch -c x 'rescued~1'; r git merge main; r git status --short; r git merge --abort; r git status --short
echo "== the way git-moves.html tells it, by number"
cd "$(mktemp -d "$1/repo.XXXX")"; git init -q -b main
echo tea > menu.txt; git add .; git commit -qm "Add tea"; echo coffee >> menu.txt; git commit -qam "Add coffee"
git switch -qc cocoa; echo cocoa >> menu.txt; git commit -qam "Add cocoa"
r git reset --hard HEAD~1; r git reset --hard 67a10cb
echo milk >> menu.txt; r git status --short; r git reset --hard HEAD; r cat menu.txt
echo "== rescue"
echo milk >> menu.txt; echo new > n.txt; r git stash -u; r git status --short; r git stash pop; rm n.txt; git restore .
r git restore --source=1052e16 menu.txt; r git status --short; r cat menu.txt; git restore menu.txt
r git branch rescued 67a10cb; r git branch -v
r git show --stat 67a10cb
echo "== remote"
git init -q --bare ./../remote.git; r git remote add origin ../remote.git; r git push -u origin cocoa; r git fetch; r git pull --no-rebase; r git merge --ff-only rescued; r git rm --cached menu.txt; r git status --short
