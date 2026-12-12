/**
 * ADR-0023, vague 4a : calendrier du projet, heure d'exécution demandée, rappels et récurrences.
 * Alice demande qu'une demande ne démarre pas avant une heure donnée (avec l'accompagnement, Simulé),
 * puis calcule l'impact d'un gel sans pouvoir l'enregistrer (droit approbateur). Bruno ajoute une fenêtre
 * après lecture de l'impact, la voit dans la semaine, puis la retire. Alice prépare une récurrence de
 * correctifs : chaque échéance ouvrira un brouillon à approuver, rien ne s'exécute seul.
 */
import { api, expect, expectAccessible, login, logout, need, press, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

function localInput(d: Date) {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

test.beforeAll(async () => setAssistant('fake', 'nominal'))

test('Heure demandée, calendrier du projet et impact d’une fenêtre', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  const change = (await api(page, 'POST', '/projects/vitrine/changes', { title: 'Agenda du soir' })).body
  const v = await api(page, 'POST', `/changes/${change.id}/versions`, {
    need: need({ environment: 'dev' }), base_version_no: 0, source: 'webui',
  })
  expect(v.status, JSON.stringify(v.body)).toBe(200)

  // Pas avant une heure donnée, visible de l'approbateur.
  await page.goto(`/demandes/${change.id}`)
  await expect(page.getByTestId('schedule-panel')).toBeVisible()
  await expect(page.getByTestId('schedule-not-before')).toContainText('dès que possible')
  await press(page.getByTestId('schedule-edit'))
  await page.getByTestId('schedule-at').fill(localInput(new Date(Date.now() + 3 * 3600_000)))
  await page.getByTestId('schedule-reason').fill('Trafic faible le soir, utilisateurs prévenus')
  await press(page.getByTestId('coach-ask-heure'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await press(page.getByTestId('schedule-save'))
  await expect(page.getByTestId('schedule-not-before')).toContainText('pas avant')
  await expect(page.getByTestId('schedule-effective')).not.toContainText('—')
  await page.getByTestId('schedule-panel').scrollIntoViewIfNeeded()
  if (SHOTS) await page.getByTestId('schedule-panel').screenshot({ path: `${SHOTS}/01-heure-demandee.png` })
  await expectAccessible(page, 'heure demandée')

  // Calendrier : la demande planifiée apparaît ; l'impact d'un gel se calcule sans droit d'écriture.
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-calendar'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/calendrier/)
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))
  await expect(page.getByTestId('cal-week')).toBeVisible()
  await expect(page.getByTestId('cal-row-dev')).toBeVisible()
  await expect(page.getByTestId('cal-waiting-dev')).toContainText('pas encore approuvée')
  await page.getByTestId('cal-environment').selectOption('dev')
  await press(page.getByTestId('cal-kind-freeze'), 'Space')
  await press(page.getByTestId('cal-next'))
  await page.getByTestId('cal-from').fill(localInput(new Date(Date.now() + 3600_000)))
  await page.getByTestId('cal-to').fill(localInput(new Date(Date.now() + 26 * 3600_000)))
  await page.getByTestId('cal-reason').fill('Gel de fin d’année')
  await press(page.getByTestId('cal-next'))
  await expect(page.getByTestId('cal-impact-lines')).toContainText('Aucune écriture ne démarrera')
  await expect(page.getByTestId('cal-impact-affected')).toContainText('Agenda du soir')
  await expect(page.getByTestId('cal-save')).toBeDisabled()
  await shot(page, '02-calendrier-impact')
  await expectAccessible(page, 'calendrier, impact')
  await logout(page)

  // Bruno, approbateur : une fenêtre de soirée, impact lu, enregistrée, puis retirée.
  await login(page, 'bruno')
  await page.goto('/projets/vitrine/calendrier')
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))
  await page.getByTestId('cal-environment').selectOption('dev')
  await press(page.getByTestId('cal-kind-window'), 'Space')
  await press(page.getByTestId('coach-ask-type'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await press(page.getByTestId('cal-next'))
  await page.getByTestId('cal-start').fill('20:00')
  await page.getByTestId('cal-end').fill('23:00')
  await page.getByTestId('cal-label').fill('Soirées de maintenance')
  await press(page.getByTestId('cal-next'))
  await expect(page.getByTestId('cal-impact-lines')).toContainText('mardi, jeudi de 20:00 à 23:00')
  await expect(page.getByTestId('cal-save')).toBeEnabled()
  await press(page.getByTestId('cal-save'))
  await expect(page.getByTestId('cal-notice')).toContainText('Fenêtre enregistrée')
  await expect(page.getByTestId('cal-row-dev')).toContainText('20:00–23:00')
  await shot(page, '03-calendrier-semaine')
  const env = page.getByTestId('cal-env-dev')
  await press(env.getByRole('button', { name: 'Retirer' }).last())
  await expect(page.getByTestId('cal-notice')).toContainText('Fenêtre retirée')

  await page.setViewportSize({ width: 390, height: 844 })
  await page.reload()
  await page.waitForLoadState('networkidle')
  await expect(page.getByTestId('cal-week')).toBeVisible()
  await shot(page, '05-mobile-calendrier')
})

test('Récurrence de correctifs : échéances, brouillon à approuver', async ({ page }) => {
  test.setTimeout(120_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine/recurrences')
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))
  await expect(page.getByTestId('rec-wizard')).toBeVisible()
  await press(page.getByTestId('coach-ask-cible'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  const options = page.getByTestId('rec-deployment').locator('option:not([disabled])')
  if (await options.count()) {
    await page.getByTestId('rec-deployment').selectOption({ index: 1 })
    await press(page.getByTestId('rec-next-step'))
    await page.getByTestId('rec-title').fill('Correctifs mensuels')
    await page.getByTestId('rec-reason').fill('Correctifs de sécurité du mois')
    await press(page.getByTestId('rec-next-step'))
    await expect(page.getByTestId('rec-step-verifier')).toBeVisible()
    await expect(page.getByTestId('rec-next')).toContainText('/')
    await shot(page, '04-recurrence-verifier')
    await expectAccessible(page, 'récurrence, vérification')
    if (await page.getByTestId('rec-create').isEnabled()) {
      await press(page.getByTestId('rec-create'))
      await expect(page.getByTestId('rec-notice')).toContainText('prochaine échéance')
      const row = page.getByTestId('rec-list').locator('tr', { hasText: 'Correctifs mensuels' }).first()
      await expect(row).toContainText('Active')
      await press(row.getByRole('button', { name: 'Arrêter' }))
      await expect(row).toContainText('Arrêtée')
    }
  } else {
    await expect(page.getByTestId('rec-step-cible')).toContainText('Aucun déploiement actif')
  }
})
