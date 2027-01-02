// usage: node outputs.mjs [folder of the built pages]: every line shown in a <pre> must stand in runs/*.out (spaces and a closing `;` apart); prints those that do not
import { readFileSync, readdirSync } from 'node:fs'
import { resolve } from 'node:path'
const here = new URL('.', import.meta.url).pathname, dir = resolve(process.argv[2] ?? here + '../../build/explainers') + '/', flat = (s) => s.replace(/\s+/g, ' ').trim()
const real = flat(readdirSync(here + 'runs').filter((f) => /\.(out|sh|py)$/.test(f)).map((f) => readFileSync(`${here}runs/${f}`, 'utf8')).join('\n'))
let n = 0
for (const f of ['git-moves', 'sql-join', 'name-to-page'])
  for (const [, p] of readFileSync(`${dir}${f}.html`, 'utf8').matchAll(/<pre>(.*?)<\/pre>/gs))
    for (const l of p.replace(/&lt;/g, '<').replace(/&amp;/g, '&').split('\n')) {
      const x = flat(l.replace(/^(\$|DNS|TCP|TLS) +/, '').replace(/;$/, ''))
      n++
      if (x && x !== '…' && !real.includes(x)) console.log(f, '|', l)
    }
console.log('lines', n)
