/**
 * ADR-0023, vague 3 : simulation à blanc, retour arrière en un clic, ordre déduit des dépendances.
 * Alice simule une demande avant de la soumettre (résolution, contrôles du moment, étapes, durée), avec
 * l'accompagnement (Simulé) qui explique le résultat ; rien n'est créé. Le catalogue montre l'ordre
 * d'installation des composants déduit de leurs dépendances. Le centre de retour arrière liste ce qui peut
 * revenir à l'état précédent et prépare une demande ordinaire, approuvée comme les autres.
 */
import { api, expect, expectAccessible, login, logout, need, press, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test.beforeAll(async () => setAssistant('fake', 'nominal'))

test('Simulation à blanc d’une demande, sans rien créer', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  const change = (await api(page, 'POST', '/projects/vitrine/changes', { title: 'Agenda simulé' })).body
  const v = await api(page, 'POST', `/changes/${change.id}/versions`, {
    need: need({ environment: 'dev' }), base_version_no: 0, source: 'webui',
  })
  expect(v.status, JSON.stringify(v.body)).toBe(200)

  // Depuis la vérification de la demande : simuler avant de soumettre.
  await page.goto(`/projets/vitrine/nouvelle?change=${change.id}&etape=2`)
  await expect(page.getByTestId('review')).toBeVisible()
  await press(page.getByTestId('dryrun-run'))
  const report = page.getByTestId('dryrun-report')
  await expect(report).toBeVisible()
  await expect(page.getByTestId('dryrun-outcome')).toContainText(/Passerait|Bloquerait|Incomplète/)
  await expect(page.getByTestId('dryrun-step-resolution')).toBeVisible()
  await expect(report).toContainText('aucune demande, aucun job')
  await press(page.getByTestId('coach-ask-lecture'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '01-simulation-demande')
  await expectAccessible(page, 'simulation à blanc')

  // La demande reste un brouillon : la simulation n'a rien soumis.
  const after = (await api(page, 'GET', `/changes/${change.id}`)).body
  expect(after.state).toBe('draft')
  await page.goto(`/demandes/${change.id}`)
  await press(page.getByTestId('dryrun-run'))
  await expect(page.getByTestId('dryrun-report')).toBeVisible()
  await shot(page, '02-simulation-page-demande')

  // Ordre d'installation déduit des dépendances, visible dans le catalogue.
  await logout(page)
  await login(page, 'admin')
  await page.goto('/admin/templates')
  await press(page.getByTestId('open-docker-host-1.0.0'))
  const order = page.getByTestId('template-install-order')
  await expect(order).toContainText('après docker')
  await expect(order.locator('li').first()).toContainText('Docker')
  await shot(page, '03-ordre-installation')
})

test('Centre de retour arrière : élément, vérification, demande à approuver', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-rollback'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/retour-arriere/)
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))
  await expect(page.getByTestId('rb-wizard')).toBeVisible()
  await expect(page.getByTestId('rb-documents')).toContainText('Fiche projet')
  await press(page.getByTestId('coach-ask-element'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '04-retour-elements')
  await expectAccessible(page, 'retour arrière, éléments')

  const pick = page.locator('[data-testid^="rb-pick-"]').first()
  if (await pick.count()) {
    await press(pick)
    await expect(page.getByTestId('rb-step-verifier')).toBeVisible()
    await expect(page.getByTestId('rb-preview-outcome')).toBeVisible()
    await expect(page.getByTestId('rb-reason')).not.toHaveValue('')
    await shot(page, '05-retour-verifier')
    await expectAccessible(page, 'retour arrière, vérification')
    if (await page.getByTestId('rb-prepare').isEnabled()) {
      await press(page.getByTestId('rb-prepare'))
      await expect(page.getByTestId('rb-result')).toContainText('préparée')
      await shot(page, '06-retour-prepare')
      await press(page.getByTestId('rb-open-change'))
      await expect(page).toHaveURL(/\/demandes\//)
    }
  }

  // Mobile : la liste reste lisible et l'action accessible.
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/projets/vitrine/retour-arriere')
  await page.waitForLoadState('networkidle')
  await expect(page.getByTestId('rb-wizard')).toBeVisible()
  await shot(page, '07-mobile-retour')
})
