// usage: PLAYWRIGHT_CORE=<folder of playwright-core> node look.mjs [--dir=<folder>] [git-moves sql-join ...]: one Chromium, one page after another. Checks every step and takes pictures.
import { createRequire } from 'node:module'
import { existsSync, mkdirSync, readdirSync } from 'node:fs'
import { homedir } from 'node:os'
import { resolve } from 'node:path'
const { chromium } = createRequire(resolve(process.env.PLAYWRIGHT_CORE ?? 'node_modules/playwright-core') + '/')('playwright-core')
const args = process.argv.slice(2), given = args.find((a) => a.startsWith('--dir='))?.slice(6)
const dir = resolve(given ?? new URL('../../build/explainers', import.meta.url).pathname) + '/', out = resolve(dir, '../shots') + '/'
mkdirSync(out, { recursive: true })
const root = homedir() + '/.cache/ms-playwright/'
const shell = readdirSync(root).filter((d) => d.startsWith('chromium_headless_shell')).sort().pop()
const bin = ['chrome-headless-shell-linux64/chrome-headless-shell', 'chrome-linux/headless_shell'].map((p) => `${root}${shell}/${p}`).find(existsSync)
const browser = await chromium.launch({ executablePath: bin })
const all = ['git-moves', 'sql-join', 'name-to-page', 'sheet-git', 'sheet-sql', 'sheet-docker', 'index']
const asked = args.filter((a) => !a.startsWith('--'))
const names = asked.length ? asked : all
let bad = 0
const say = (ok, what) => { if (!ok) { bad++; console.log('BAD', what) } }
for (const name of names) {
  const file = `file://${dir}${name}.html`
  for (const [theme, lang] of [['light', 'en'], ['dark', 'uk'], ['light', 'ru']]) {
    const page = await browser.newPage({ viewport: { width: 375, height: 740 }, reducedMotion: theme === 'dark' ? 'reduce' : 'no-preference', colorScheme: theme })
    page.on('pageerror', (e) => say(false, `${name}: ${e}`))
    page.on('request', (r) => say(r.url().startsWith('file:'), `${name} asks ${r.url()}`))
    await page.goto(`${file}?lang=${lang}`)
    const wide = async (at) => say(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${name} ${lang} ${at}: scrolls sideways`)
    // Contrast of every shown text against the nearest painted background, small targets.
    const audit = (at) => page.evaluate((at) => {
      const c = document.createElement('canvas').getContext('2d', { willReadFrequently: true })
      const rgb = (v) => { c.clearRect(0, 0, 1, 1); c.fillStyle = v; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data] }
      const lum = ([r, g, b]) => [r, g, b].map((v) => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0)
      const found = []
      for (const e of document.querySelectorAll('h1,h2,p,button,code,pre,td,th,a,li,div')) {
        if (!e.offsetParent || !e.innerText?.trim() || e.disabled) continue
        let b = e
        while (b && rgb(getComputedStyle(b).backgroundColor)[3] < 255) b = b.parentElement
        const [x, y] = [lum(rgb(getComputedStyle(e).color)), lum(rgb(getComputedStyle(b ?? document.body).backgroundColor))]
        const ratio = (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
        if (ratio < 4.5) found.push(`${at}: contrast ${ratio.toFixed(1)} ${e.tagName} ${e.innerText.slice(0, 30)}`)
      }
      for (const e of document.querySelectorAll('button,.langs span,summary')) {
        const r = e.getBoundingClientRect()
        if (r.width && (r.height < 43.5 || r.width < 43.5)) found.push(`${at}: small button ${e.innerText}`)
      }
      for (const e of document.querySelectorAll('svg:not(.defs) text')) {
        const r = e.getBoundingClientRect(), s = e.closest('svg').getBoundingClientRect()
        if (r.width && (r.left < s.left - 1 || r.right > s.right + 1 || r.bottom > s.bottom + 1)) found.push(`${at}: text leaves the picture: ${e.textContent.slice(0, 40)}`)
      }
      return found
    }, `${name} ${lang} ${at}`)
    if (name.startsWith('sheet') || name === 'index') {
      await wide('sheet')
      for (const f of await audit('sheet')) say(false, f)
      await page.screenshot({ path: `${out}${name}-${lang}-${theme}.png`, fullPage: true })
    } else {
      const steps = await page.locator('main section').count()
      for (let i = 1; i <= steps; i++) {
        const asks = await page.locator('section.on .os').count()
        if (asks) {
          if (lang === 'en') await page.screenshot({ path: `${out}${name}-${i}a-${theme}.png`, fullPage: true })
          say(await page.locator('section.on .a').isHidden(), `${name} ${i}: the answer shows before the question`)
          if (i % 2) await page.keyboard.press('1')
          else await page.keyboard.press('ArrowRight')
          say(await page.locator('section.on .a').isVisible(), `${name} ${i}: no answer`)
        }
        await page.waitForTimeout(lang === 'en' ? 900 : 30)
        await wide(i)
        for (const f of await audit(i)) say(false, f)
        await page.screenshot({ path: `${out}${name}-${i}b-${lang}-${theme}.png`, fullPage: true })
        const before = await page.locator('#at').innerText()
        await page.keyboard.press('ArrowRight')
        if (i < steps) say(before !== await page.locator('#at').innerText(), `${name} ${i}: the key does not go on`)
      }
    }
    await page.emulateMedia({ media: 'print' })
    const pdf = await page.pdf({ path: `${out}${name}-${lang}.pdf`, preferCSSPageSize: true, printBackground: true })
    const pages = (pdf.toString('latin1').match(/\/Type\s*\/Page[^s]/g) ?? []).length
    console.log(name, lang, 'pdf pages', pages)
    if (name.startsWith('sheet')) say(pages === 1, `${name} ${lang}: ${pages} pages`)
    await page.close()
  }
  const plain = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 375, height: 740 } })
  const still = await plain.newPage()
  await still.goto(file)
  await still.screenshot({ path: `${out}${name}-noscript.png`, fullPage: true })
  await plain.close()
}
await browser.close()
console.log('bad:', bad)
