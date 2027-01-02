import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
export const here = new URL('.', import.meta.url).pathname
const option = (name) => process.argv.find((a) => a.startsWith(`--${name}=`))?.slice(name.length + 3)
/** Where the pages are written: `--out=<folder>`, or `build/explainers/` of this repo. */
export const out = resolve(option('out') ?? here + '../../build/explainers') + '/'
/** `--course=en,uk`: the pages stand beside a lesson that has these languages. Each script goes to its own file (the
 * LMS runs no inline script) and the way back leads to the lesson. Without it, a page is one file. */
const course = option('course')?.split(',')
mkdirSync(out, { recursive: true })
/** Write a page; `script` is the code that runs after its body. */
export const save = (file, body, script) => {
  if (option('only') && option('only') !== file.replace(/\.html$/, '')) return 0
  const name = file.replace(/\.html$/, '.js')
  if (course) writeFileSync(out + name, script.trimEnd() + '\n')
  const html = `${body}${course ? `<script src="${name}"></script>` : `<script>${script}</script>`}</body></html>\n`
  writeFileSync(out + file, html)
  return Buffer.byteLength(html) + (course ? Buffer.byteLength(script) : 0)
}
/** The address of a link to the lesson or the contents, in the language `l` (also used inside the page scripts). */
const BACK = "const homeHref=(a,l)=>{const k=a.dataset.back;if(!k)return a.getAttribute('href').split('?')[0]+'?lang='+l;const s=k.split(' ');return(s.includes(l)?l:s[0])+'.html'}"
export { BACK }
export const src = (f) => readFileSync(here + f, 'utf8')
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;')
const rich = (s) => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*([^*]+)\*/g, '<b>$1</b>')
/** The languages of the pages, as the course tool names them: `tools/course_words/<code>.yaml`, one word per line. */
export const codes = ['en', 'uk', 'ru']
const files = codes.map((l) => readFileSync(`${here}../../template/tools/course_words/${l}.yaml`, 'utf8'))
/** One word of a part of the word files, in every language. */
const word = (part, key) => files.map((text, i) => {
  const found = text.match(new RegExp(`^${part}:\\n(?:  .*\\n)*?  ${key}: (\\S.*)$`, 'm'))
  if (!found) throw Error(`${codes[i]}: no word ${part}.${key}`)
  return found[1].replace(/^'(.*)'$/, '$1')
})
/** A text in three languages, or one text that is the same in all. */
export const t = (x, tag = 'i', fmt = rich) => {
  if (typeof x === 'string') return fmt(x)
  if (x.length !== 3) throw Error('3 languages: ' + x)
  return codes.map((l, i) => `<${tag} lang="${l}">${fmt(x[i])}</${tag}>`).join('')
}
export const s = (x) => t(x, 'tspan', esc)
export const pre = (x) => `<pre>${esc(x)}</pre>`
export const min = (css) => css.replace(/\/\*.*?\*\//gs, '').replace(/\s*\n\s*/g, '').replace(/;}/g, '}')
const langs = '<div class="langs" role="radiogroup" aria-label="Language">' +
  codes.map((v, i) => [v, word('language', 'label')[i], word('language', 'name')[i]]).map(([v, n, a]) => `<label><input type="radio" name="l" id="${v}" value="${v}" aria-label="${a}"${v === 'en' ? ' checked' : ''}><span>${n}</span></label>`).join('') + '</div>'
/** The way back to the contents page; the script adds the chosen language to it. */
export const home = course
  ? `<a class="home" href="${course[0]}.html" data-back="${course.join(' ')}">← ${t(['Back to the lesson', 'Назад до уроку', 'Назад к уроку'])}</a>`
  : `<a class="home" href="index.html">← ${t(['All materials', 'Усі матеріали', 'Все материалы'])}</a>`
/** Language buttons of a page without steps; the title and the way back follow the language. */
export const switcher = `(()=>{${BACK}
const H=document.documentElement,B=[...document.querySelectorAll('.langs input')],U=new URLSearchParams(location.search)
const speak=l=>{if(!['en','uk','ru'].includes(l))l='en';H.lang=l;document.title=document.querySelector('h1 [lang='+l+']').textContent;B.forEach(b=>b.checked=b.value===l);document.querySelectorAll('a[href*=".html"]').forEach(a=>a.href=homeHref(a,l))}
let k=null;try{k=localStorage.getItem('lang')}catch{}
if(U.get('theme'))H.dataset.theme=U.get('theme')
B.forEach(b=>b.onchange=()=>{speak(b.value);try{localStorage.setItem('lang',b.value)}catch{}})
H.classList.add('js');speak(U.get('lang')||k||navigator.language.slice(0,2))})()`
export const head = (title, css) => `<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title[0])}</title>
<style>${min(css)}</style></head>
`
export { langs, esc }
/** Texts the script puts in after an answer; kept once per page. */
const words = `<template>${Object.entries({
  yes: ['Yes.', 'Так.', 'Да.'], no: ['Not this time.', 'Цього разу ні.', 'В этот раз нет.'], none: ['', '', ''], again: ['Try again', 'Спробувати ще раз', 'Попробовать ещё раз'],
}).map(([k, v]) => `<b data-k="${k}">${t(v)}</b>`).join('')}</template>`
/** step: {h, p, pic, q, o:[...], ok, w, after, a, out}; `pic` before the answer, `after` with it; `w`: one reply per option, null for the right one.
 * Without a script the options are a plain list and the answer is a closed <details>; the script makes the options buttons. */
const step = (x, n) => {
  const mark = (svg, c) => svg.replace('<svg', `<svg class="${c}"`)
  const top = `<section id="${n + 1}"><h2 tabindex="-1">${t(x.h)}</h2><p>${t(x.p)}</p>` + (x.pic ? (x.after ? mark(x.pic, 'early') : x.pic) : '')
  if (!x.q) return top + (x.after || '') + (x.out || '') + '</section>\n'
  if (x.w.length !== x.o.length || x.w.some((w, i) => !w !== (i === x.ok))) throw Error('one reply per wrong option: ' + x.h[0])
  return top + `<p class="q">${t(x.q)}</p><ol class="os">` + x.o.map((o, i) => `<li${i === x.ok ? ' class="ok"' : ''}>${t(o)}</li>`).join('') +
    `</ol><details class="a" tabindex="-1"><summary>${t(['Show the answer', 'Показати відповідь', 'Показать ответ'])}</summary><p class="v" hidden></p>` +
    `<p><b>${t(['Right answer:', 'Правильна відповідь:', 'Правильный ответ:'])}</b> ${t(x.o[x.ok])}</p>` + `<ol class="w">${x.w.map((w, i) => w ? `<li value="${i + 1}">${t(w)}</li>` : '').join('')}</ol>` + (x.after ? mark(x.after, 'late') : '') + `<p>${t(x.a)}</p>` +
    `${x.out || ''}</details></section>\n`
}
/** Smaller markup, the same document: shared classes and no needless quotes. */
export const squeeze = (html) => html.replace(/<(\w+)((?: [\w:-]+(?:="[^"]*")?)+)(\/?)>/g, (_, tag, attrs, end) => {
  if (attrs.includes(' text-anchor="middle"')) {
    attrs = attrs.replace(' text-anchor="middle"', '')
    attrs = attrs.includes(' class="') ? attrs.replace(' class="', ' class="c ') : ' class="c"' + attrs
  }
  attrs = attrs.replace(' class=""', '').replace(/="([\w.#-]+)"(?= |$)/g, '=$1')
  return `<${tag}${attrs}${end ? (attrs.endsWith('"') ? '/' : ' /') : ''}>`
})
export const explainer = (file, title, steps, sources, defs = '') => {
  const html = head(title, src('base.css') + src('explainer.css')) +
    `<body><header>${home}<h1>${t(title)}</h1>${langs}</header>\n${squeeze(defs)}<main>${squeeze(steps.map(step).join('') + words)}</main>\n` +
    `<nav aria-label="Steps"><button>← ${t(word('steps', 'back'))}</button><span id="at"></span><button id="next"><span data-k="next">${t(word('steps', 'next'))} →</span><span data-k="show" hidden>${t(['Show', 'Показати', 'Показать'])}</span></button></nav>\n` +
    `<footer><p>${t(['Keys: ← → steps, 1–4 answers. Checked 2026-12-27 against:', 'Клавіші: ← → кроки, 1–4 відповіді. Звірено 27.12.2026 з:', 'Клавиши: ← → шаги, 1–4 ответы. Сверено 27.12.2026 с:'])} ${sources}</p></footer>\n`
  const script = src('explainer.js').replace('/* BACK */', BACK).replace(/ \/\* .*? \*\/ /g, '').replace(/\n\s*/g, '\n')
  const bytes = save(file, html, script)
  console.log(file, bytes, bytes < 50000 ? 'ok' : 'TOO BIG')
}
export const link = (name, url) => `<a href="${url}">${name}</a>`
