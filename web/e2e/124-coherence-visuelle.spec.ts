import { appendFileSync, mkdirSync } from 'node:fs'
import type { Page } from '@playwright/test'
import { expect, login, test } from './helpers'

// Passe de cohérence visuelle : chaque écran, sur grand écran et sur téléphone, garde le même cadre
// (un seul titre de page, un seul fil d'Ariane, aucun défilement horizontal de la page entière).

const SHOTS = process.env.RACKLOOM_SHOTS
const REPORT = process.env.RACKLOOM_TOUR_REPORT


// Certains écrans gardent un flux d'événements ouvert : on attend le calme réseau, sans en dépendre.
async function settle(page: Page): Promise<void> {
  await page.waitForLoadState('networkidle', { timeout: 4_000 }).catch(() => undefined)
  await page.waitForTimeout(150)
}

async function firstHref(page: Page, from: string, prefix: string): Promise<string | null> {
  await page.goto(from)
  await page.locator('main h1').first().waitFor()
  await settle(page)
  return page.evaluate((p) => {
    const a = [...document.querySelectorAll<HTMLAnchorElement>('main a[href]')]
      .map(x => x.getAttribute('href') || '')
      .find(h => h.startsWith(p) && h.length > p.length)
    return a ?? null
  }, prefix)
}

async function inspect(page: Page, who: string, route: string, width: number): Promise<string[]> {
  await page.goto(route)
  await page.locator('main h1').first().waitFor({ timeout: 15_000 })
  await settle(page)
  const issues = await page.evaluate(() => {
    const out: string[] = []
    const vw = document.documentElement.clientWidth
    if (document.documentElement.scrollWidth > vw + 1) {
      const wide = [...document.querySelectorAll<HTMLElement>('main *')]
        .filter((el) => {
          const r = el.getBoundingClientRect()
          if (r.right <= vw + 1 || r.width === 0) return false
          // Un contenu dans une zone qui défile elle-même ne fait pas défiler la page.
          for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
            const s = getComputedStyle(p)
            if (s.overflowX === 'auto' || s.overflowX === 'scroll' || s.overflowX === 'hidden') return false
          }
          return true
        })
        .slice(0, 3)
        .map(el => `${el.tagName.toLowerCase()}${el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).join('.') : ''}`)
      out.push(`défilement horizontal (${document.documentElement.scrollWidth}px > ${vw}px) : ${wide.join(', ')}`)
    }
    const h1 = document.querySelectorAll('main h1').length
    if (h1 !== 1) out.push(`${h1} titres h1`)
    const crumbs = document.querySelectorAll('main .crumbs, main .trail').length
    if (crumbs > 1) out.push(`${crumbs} fils d'Ariane`)
    return out
  })
  if (SHOTS) {
    mkdirSync(SHOTS, { recursive: true })
    const name = `${who}${route.replace(/[^a-z0-9]+/gi, '-')}-${width}`.replace(/-+$/, '')
    await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
  }
  if (REPORT) appendFileSync(REPORT, `${JSON.stringify({ who, route, width, issues })}\n`)
  return issues
}

const PROJECT_PAGES = [
  '', '/nouvelle', '/parcours', '/cadrage', '/assemblage', '/depot', '/depots', '/applications', '/acces', '/ci',
  '/etat', '/calendrier', '/recurrences', '/retour-arriere', '/modeles', '/dupliquer', '/adoption',
  '/notifications', '/secrets', '/rapports',
]

const ADMIN_PAGES = [
  '', '/premiers-pas', '/projets', '/vcenter', '/inventaire', '/assistant', '/connecteurs', '/adaptateurs', '/environnements', '/templates',
  '/images', '/bundles', '/gouvernance', '/exposition', '/identites', '/utilisateurs', '/source-utilisateurs',
  '/sso', '/ci', '/import-awx', '/notifications', '/secrets', '/suites', '/qualite-ia', '/telemetry',
  '/mise-a-jour',
]

for (const width of [1440, 390]) {
  test.describe(`écrans à ${width} px`, () => {
    test.use({ viewport: { width, height: width > 800 ? 900 : 844 } })

    test(`opératrice : accueil, projet et objets (${width})`, async ({ page }) => {
      test.setTimeout(240_000)
      await login(page, 'alice')
      const routes = ['/', '/tableau-de-bord', '/delais', '/capacite', '/mes-notifications', '/dependances', '/deployer']
      for (const p of PROJECT_PAGES) routes.push(`/projets/vitrine${p}`)
      for (const [from, prefix] of [
        ['/projets/vitrine', '/demandes/'],
        ['/projets/vitrine', '/deployments/'],
        ['/projets/vitrine/etat', '/machines/'],
        ['/projets/vitrine/applications', '/projets/vitrine/applications/'],
      ] as const) {
        const href = await firstHref(page, from, prefix)
        if (href) routes.push(href)
      }
      const bad: string[] = []
      for (const r of routes) {
        const issues = await inspect(page, 'alice', r, width)
        if (issues.length) bad.push(`${r} : ${issues.join(' ; ')}`)
      }
      expect(bad).toEqual([])
    })

    test(`administration et atelier (${width})`, async ({ page }) => {
      test.setTimeout(240_000)
      await login(page, 'admin')
      const routes = ADMIN_PAGES.map(p => `/admin${p}`)
      const bad: string[] = []
      for (const r of routes) {
        const issues = await inspect(page, 'admin', r, width)
        if (issues.length) bad.push(`${r} : ${issues.join(' ; ')}`)
      }
      expect(bad).toEqual([])
    })

    test(`conception et audit (${width})`, async ({ page }) => {
      test.setTimeout(120_000)
      await login(page, 'ines')
      const routes = ['/atelier']
      const draft = await firstHref(page, '/atelier', '/atelier/')
      if (draft) routes.push(draft)
      const bad: string[] = []
      for (const r of routes) {
        const issues = await inspect(page, 'ines', r, width)
        if (issues.length) bad.push(`${r} : ${issues.join(' ; ')}`)
      }
      await page.context().clearCookies()
      await login(page, 'david')
      for (const r of ['/audit', '/admin/secrets', '/admin/qualite-ia']) {
        const issues = await inspect(page, 'david', r, width)
        if (issues.length) bad.push(`${r} : ${issues.join(' ; ')}`)
      }
      expect(bad).toEqual([])
    })
  })
}
