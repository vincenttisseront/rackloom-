// Un tableau plus large que son cadre défile dans `.table-scroll` (de même un bloc `pre`) : ce cadre
// devient alors atteignable au clavier (flèches) et nommé pour les lecteurs d'écran. Un cadre qui ne
// défile pas n'ajoute aucun arrêt de tabulation.
export default defineNuxtPlugin(() => {
  let pending = 0

  const sync = () => {
    pending = 0
    for (const el of document.querySelectorAll<HTMLElement>('.table-scroll, pre')) {
      const scrolls = el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1
      if (scrolls && el.getAttribute('tabindex') !== '0') {
        el.setAttribute('tabindex', '0')
        el.setAttribute('role', 'group')
        el.setAttribute('aria-label', el.tagName === 'PRE' ? 'Texte défilant' : 'Tableau défilant')
      } else if (!scrolls && el.dataset.scrollAuto !== undefined) {
        el.removeAttribute('tabindex')
        el.removeAttribute('role')
        el.removeAttribute('aria-label')
      }
      if (scrolls) el.dataset.scrollAuto = ''
      else delete el.dataset.scrollAuto
    }
  }
  const schedule = () => {
    if (!pending) pending = requestAnimationFrame(sync)
  }

  new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true })
  window.addEventListener('resize', schedule, { passive: true })
  schedule()
})
