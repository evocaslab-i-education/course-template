// Builds index.html: the contents page, in the same three languages as the pages it links to.
import { head, langs, save, src, switcher, t } from './lib.mjs'
const title = ['Course explainers and cheat sheets', 'Пояснення та шпаргалки до курсів', 'Объяснения и шпаргалки к курсам']
const list = (heading, pages) => `<h2>${t(heading)}</h2>\n<ul>\n` +
  pages.map(([file, name]) => `<li><a href="${file}.html">${t(name)}</a></li>`).join('\n') + '\n</ul>\n'
const css = src('base.css') + 'i{font-style:normal}body{max-width:38rem;margin:auto;padding:1.5rem 1rem}header{display:flex;flex-wrap:wrap;gap:.5rem 1rem;justify-content:space-between;align-items:center}' +
  'h1{font-size:1.5rem;line-height:1.2;margin:0}h2{font-size:1.1rem;margin-top:2rem}ul{list-style:none;padding:0}li{border-top:1px solid var(--line)}li a{display:block;padding:.75rem 0;color:var(--accent)}'
const html = head(title, css).replace('</title>', '</title>\n<meta name="claude:search" content="Contents page for three interactive explainers and three printable one-page cheat sheets on Git, SQL and Docker, plus how a web request travels. English, Ukrainian and Russian drafts.">') +
  `<body><header><h1>${t(title)}</h1>${langs}</header>\n` +
  `<p>${t(['Drafts. The language you choose here is kept on each page.', 'Чернетки. Обрана тут мова зберігається на кожній сторінці.', 'Черновики. Выбранный здесь язык сохраняется на каждой странице.'])}</p>\n` +
  list(['Step by step: predict, then see', 'Крок за кроком: спершу вгадайте, потім подивіться', 'Шаг за шагом: сначала угадайте, потом посмотрите'], [
    ['git-moves', ['Git: what a commit, a branch and a reset really move', 'Git: що насправді рухають коміт, гілка та reset', 'Git: что на самом деле двигают коммит, ветка и reset']],
    ['sql-join', ['SQL: how a join makes its rows', 'SQL: як JOIN утворює рядки', 'SQL: как JOIN создаёт строки']],
    ['name-to-page', ['How a request travels from a name to a page', 'Шлях запиту: від доменного імені до сторінки', 'Путь запроса: от доменного имени до страницы']],
  ]) +
  list(['Cheat sheets: one A4 page each', 'Шпаргалки: кожна на одному аркуші A4', 'Шпаргалки: каждая на одном листе A4'], [
    ['sheet-git', ['Git: what I want to do', 'Git: що я хочу зробити', 'Git: что я хочу сделать']],
    ['sheet-sql', ['SQL: what I want to do', 'SQL: що я хочу зробити', 'SQL: что я хочу сделать']],
    ['sheet-docker', ['Docker: what I want to do', 'Docker: що я хочу зробити', 'Docker: что я хочу сделать']],
  ]) +
  ''
console.log('index.html', save('index.html', html, switcher))
