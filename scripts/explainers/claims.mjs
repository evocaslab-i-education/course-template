// usage: node claims.mjs [folder of the built pages]: claims that the truth test of 26 Dec 2026 found wrong must not return to the built pages.
// runs/claims.sh shows the behaviour behind the Git and SQLite ones; the Docker ones rest on that test's run.
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
const here = new URL('.', import.meta.url).pathname
const dir = resolve(process.argv[2] ?? here + '../../build/explainers') + '/'
const page = (name) => readFileSync(`${dir}${name}.html`, 'utf8')
let bad = 0
const say = (ok, what) => { if (!ok) { bad++; console.log('BAD', what) } }
/** The "Lose work?" cell of the row with this command. */
const risk = (name, command) => {
  const row = page(name).split(/<tr[ >]/).find((r) => r.includes(`<code>${command}</code>`))
  say(row, `${name}: no row ${command}`)
  return row ? row.split(/<td/).pop() : ''
}
const must = (name, command, words) => say(risk(name, command).includes(words), `${name}: ${command} must warn "${words}"`)
const never = (name, words) => say(!page(name).includes(words), `${name}: "${words}" is back`)

// W1, W2, W3 and the other rows that lose something
must('sheet-git', 'git reset --hard &lt;id>', 'sometimes new files too')
for (const c of ['git switch &lt;name>', 'git merge &lt;name>', 'git pull']) must('sheet-git', c, '(.env) can be overwritten')
must('sheet-git', 'git restore --staged &lt;file>', 'did not edit after git add')
must('sheet-git', 'git stash -u<br>git stash pop', 'staged version that differs')
must('sheet-docker', 'docker compose down', 'all outside named volumes')
must('sheet-docker', 'docker stop web', '<code>--rm</code>')
never('sheet-git', 'Yes: all not committed')
// W4
never('sheet-sql', 'uses it, <code>SCAN</code> reads all')
// W5
never('git-moves', 'Only <code>--hard</code> writes over your files')
// W6
never('sheet-git', 'refuses if not merged')
// W7
never('name-to-page', 'rfc8446')
// every page leads back to the contents
for (const name of ['git-moves', 'sql-join', 'name-to-page', 'sheet-git', 'sheet-sql', 'sheet-docker']) say(/class="?home\b/.test(page(name)), `${name}: no way back`)

try { execFileSync('bash', [`${here}runs/claims.sh`], { stdio: 'inherit' }) } catch { say(false, 'runs/claims.sh') }
console.log('claims bad:', bad)
process.exitCode = bad ? 1 : 0
