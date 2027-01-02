(() => {
  /* BACK */
  const H = document.documentElement, $ = (s, e = document) => [...e.querySelectorAll(s)]
  const steps = $('main section'), [back, next] = $('nav button'), url = new URLSearchParams(location.search)
  let at = Math.min(Math.max((parseInt(location.hash.slice(1)) || 1) - 1, 0), steps.length - 1)
  for (const s of steps) {
    for (const li of $('.os li', s)) {
      const b = document.createElement('button')
      b.type = 'button'
      b.className = li.className
      li.className = ''
      b.append(...li.childNodes)
      li.append(b)
    }
    const late = s.querySelector('svg.late')
    if (late) s.querySelector('.q').before(late)
  }
  const word = (k) => [...document.querySelector('template').content.querySelector(`[data-k=${k}]`).cloneNode(true).childNodes]
  const open = () => steps[at].querySelector('.os') && !steps[at].classList.contains('done')
  const draw = () => {
    steps.forEach((s, i) => s.classList.toggle('on', i === at))
    document.getElementById('at').textContent = `${at + 1} / ${steps.length}`
    back.disabled = at === 0
    next.disabled = at === steps.length - 1 && !open()
    $('span[data-k]', next).forEach((s) => { s.hidden = (s.dataset.k === 'show') !== !!open() })
  }
  const go = (to) => {
    if (to < 0 || to >= steps.length) return
    at = to
    history.replaceState(null, '', `#${at + 1}`)
    draw()
    scrollTo(0, 0)
    steps[at].querySelector('h2').focus({ preventScroll: true })
  }
  const answer = (button) => {
    const s = steps[at]
    if (!open()) return
    s.classList.add('done')
    if (button) button.setAttribute('aria-pressed', 'true')
    const a = s.querySelector('.a'), v = a.querySelector('.v')
    v.hidden = !button
    if (button) v.replaceChildren(...word(button.classList.contains('ok') ? 'yes' : 'no'))
    const n = $('.os button', s).indexOf(button) + 1
    $('.w li', a).forEach((li) => li.classList.toggle('on', li.value === n))
    a.open = true
    let again = a.querySelector('.again')
    if (!again) {
      again = document.createElement('button')
      again.type = 'button'
      again.className = 'again'
      again.append(...word('again'))
      again.addEventListener('click', () => {
        s.classList.remove('done')
        a.open = false
        $('.os button', s).forEach((b) => b.removeAttribute('aria-pressed'))
        draw()
        s.querySelector('.os button').focus()
      })
      a.append(again)
    }
    draw()
    a.focus({ preventScroll: true })
    a.scrollIntoView({ block: 'nearest' })
  }
  const forward = () => (open() ? answer() : go(at + 1))
  const speak = (l) => {
    if (!['en', 'uk', 'ru'].includes(l)) l = 'en'
    H.lang = l
    document.title = document.querySelector(`h1 [lang=${l}]`).textContent
    $('.langs input').forEach((b) => { b.checked = b.value === l })
    $('.home').forEach((a) => { a.href = homeHref(a, l) })
  }
  let kept = null
  try { kept = localStorage.getItem('lang') } catch { /* private window */ }
  if (url.get('theme')) H.dataset.theme = url.get('theme')
  $('.langs input').forEach((b) => b.addEventListener('change', () => {
    speak(b.value)
    try { localStorage.setItem('lang', b.value) } catch { /* private window */ }
  }))
  $('.os button').forEach((b) => b.addEventListener('click', () => answer(b)))
  back.addEventListener('click', () => go(at - 1))
  next.addEventListener('click', forward)
  addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.target.matches('input') || H.scrollWidth > innerWidth) return
    if (e.key === 'ArrowRight') forward()
    else if (e.key === 'ArrowLeft') go(at - 1)
    else if (open() && /^[1-4]$/.test(e.key)) answer($('.os button', steps[at])[e.key - 1])
  })
  addEventListener('hashchange', () => go((parseInt(location.hash.slice(1)) || 1) - 1))
  addEventListener('load', () => scrollTo(0, 0))
  addEventListener('beforeprint', () => $('details').forEach((d) => { d.open = true }))
  addEventListener('afterprint', () => $('details').forEach((d) => { d.open = d.parentElement.classList.contains('done') }))
  H.classList.add('js')
  speak(url.get('lang') || kept || navigator.language.slice(0, 2))
  draw()
})()
