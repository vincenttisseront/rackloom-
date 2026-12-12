/**
 * ADR-0023, vague 5a : tableau de bord, délais de bout en bout, capacité et coût (lecture seule).
 * Alice ouvre le tableau de bord depuis le menu : ses projets seulement, regroupements des demandes,
 * points à regarder et accompagnement (Simulé). Elle consulte les délais par étape (période, projet) puis la
 * capacité de ses projets ; le coût n'apparaît que si un tarif est déclaré. L'administrateur voit la marge
 * de la plateforme (inventaire simulé) mais aucune donnée de projet sans rôle.
 */
import { expect, expectAccessible, login, logout, press, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test.beforeAll(async () => setAssistant('fake', 'nominal'))

test('Tableau de bord, délais et capacité', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/')
  await press(page.getByRole('link', { name: 'Tableau de bord' }).first())
  await expect(page).toHaveURL(/\/tableau-de-bord/)
  await expect(page.getByTestId('db-summary')).toBeVisible()
  await expect(page.getByTestId('db-project-vitrine')).toBeVisible()
  await expect(page.getByTestId('db-project-compta')).toHaveCount(0)
  await press(page.getByTestId('coach-ask-lecture'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '01-tableau-de-bord')
  await expectAccessible(page, 'tableau de bord')

  await press(page.getByTestId('db-lead-time'))
  await expect(page).toHaveURL(/\/delais/)
  await expect(page.getByTestId('lt-summary')).toBeVisible()
  await page.getByTestId('lt-days-90').check({ force: true })
  await expect(page).toHaveURL(/jours=90/)
  await page.getByTestId('lt-project').selectOption('vitrine')
  await expect(page).toHaveURL(/projet=vitrine/)
  await shot(page, '02-delais')
  await expectAccessible(page, 'délais')

  await page.goto('/capacite')
  await expect(page.getByTestId('cap-summary')).toBeVisible()
  await expect(page.getByTestId('cap-project-vitrine')).toBeVisible()
  await expect(page.getByTestId('cap-platform')).toHaveCount(0)
  await shot(page, '03-capacite')
  await expectAccessible(page, 'capacité et coût')

  await logout(page)
  await login(page, 'admin')
  await page.goto('/capacite')
  await expect(page.getByTestId('cap-platform')).toContainText('Processeur')
  await expect(page.getByTestId('cap-summary')).toHaveCount(0)
  await expect(page.getByTestId('cap-project-vitrine')).toHaveCount(0)
  await shot(page, '04-capacite-plateforme')
})

test('Tableau de bord sur mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'alice')
  await page.goto('/tableau-de-bord')
  await expect(page.getByTestId('db-summary')).toBeVisible()
  await shot(page, '05-mobile-tableau')
  await expectAccessible(page, 'tableau de bord, mobile')
})
