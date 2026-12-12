/**
 * ADR-0023, vague 5b : qualité de l'IA et rapport hebdomadaire.
 * Alice ouvre le rapport depuis son projet, s'abonne dans Rackloom (l'e-mail est « non disponible »), lit
 * l'aperçu de la semaine en cours et demande l'accompagnement (Simulé), puis se désabonne. L'auteure de
 * suites lit la qualité de l'IA : comptes seulement, par étape ; Alice (opératrice) n'y a pas accès.
 */
import { expect, expectAccessible, login, logout, press, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test.beforeAll(async () => setAssistant('fake', 'nominal'))

test('Rapport hebdomadaire et qualité de l’IA', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-reports'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/rapports/)
  await expect(page.getByTestId('report-email')).toHaveText('non disponible')
  await expect(page.getByTestId('report-body')).toBeVisible()

  const subscribe = page.getByTestId('report-subscribe')
  await expect(subscribe).not.toBeChecked()
  await subscribe.check()
  await expect(page.getByTestId('report-notice')).toContainText('Abonnement enregistré')

  await press(page.getByTestId('report-preview'))
  await expect(page.getByTestId('report-body')).toContainText('aperçu')
  await expect(page.getByTestId('report-highlights')).toBeVisible()
  await press(page.getByTestId('coach-ask-lecture'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '01-rapport-apercu')
  await expectAccessible(page, 'rapport hebdomadaire')

  const weeks = page.getByTestId('report-weeks').getByRole('link')
  if (await weeks.count()) {
    await press(weeks.first())
    await expect(page).toHaveURL(/\/rapports\/\d{4}-\d{2}-\d{2}$/)
    await expect(page.getByTestId('report-body')).not.toContainText('aperçu')
    await shot(page, '02-rapport-semaine')
  }

  await subscribe.uncheck()
  await expect(page.getByTestId('report-notice')).toContainText('Abonnement retiré')

  await page.goto('/admin/qualite-ia')
  await expect(page.getByTestId('aiq-error')).toBeVisible()
  await logout(page)

  await login(page, 'ines')
  await page.goto('/')
  await press(page.getByRole('link', { name: 'Qualité de l’IA' }).first())
  await expect(page).toHaveURL(/\/admin\/qualite-ia/)
  await expect(page.getByTestId('aiq-summary')).toBeVisible()
  await expect(page.getByTestId('aiq-steps')).toBeVisible()
  await page.getByTestId('aiq-days-90').check({ force: true })
  await expect(page).toHaveURL(/jours=90/)
  await press(page.getByTestId('coach-ask-lecture'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '03-qualite-ia')
  await expectAccessible(page, 'qualité de l’IA')
})

test('Rapport hebdomadaire sur mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'alice')
  await page.goto('/projets/vitrine/rapports')
  await expect(page.getByTestId('report-body')).toBeVisible()
  await shot(page, '04-mobile-rapport')
  await expectAccessible(page, 'rapport, mobile')
})
