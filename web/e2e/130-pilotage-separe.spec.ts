import { expect, expectAccessible, login, session, test } from './helpers'

/**
 * T03 — le pilotage sépare réussites réelles, demandes terminées en simulation et échecs. Les chiffres sont
 * calculés par le serveur (tests/integration/test_t03_pilotage_separe.py) ; ici, les écrans les affichent tels
 * quels, sur les demandes laissées par les parcours précédents (créations du labo, donc simulées), puis sur un
 * tableau de bord intercepté pour le cas mixte (1 réelle, 2 simulées, 1 échec : 50 %, pas 75 %).
 */

test('T03 — taux, délais et rapport séparent réel, simulé et échec', async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const dashboard = (await alice.call('GET', '/dashboard')).body
  const totals = dashboard.totals
  expect(totals.week_simulated, 'créations du labo terminées en simulation').toBeGreaterThan(0)
  const real = totals.week_succeeded + totals.week_failed
  expect(totals.week_success_rate).toBe(real ? Math.round((100 * totals.week_succeeded) / real) : null)

  await login(page, 'alice')
  await page.goto('/tableau-de-bord')
  const split = page.getByTestId('db-week-split')
  await expect(split).toContainText(`${totals.week_succeeded} réussie(s) réellement`)
  await expect(split).toContainText(`${totals.week_simulated} terminée(s) en simulation`)
  await expect(split).toContainText(`${totals.week_failed} en échec`)
  if (totals.week_success_rate === null) await expect(page.getByTestId('db-success-rate')).toHaveCount(0)
  else await expect(page.getByTestId('db-success-rate')).toHaveText(`${totals.week_success_rate} %`)
  await expect(page.getByTestId('db-lead-simulated')).toContainText('mesurée(s) à part')

  // Délais : deux blocs, chacun avec ses chiffres.
  const lead = (await alice.call('GET', '/insights/lead-times?days=30')).body.summary
  expect(lead.count + lead.simulated_count).toBe(lead.total_count)
  await page.goto('/delais')
  await expect(page.getByTestId('lt-real')).toContainText(String(lead.count))
  await expect(page.getByTestId('lt-simulated')).toContainText(String(lead.simulated_count))
  await expect(page.getByTestId('lt-simulated-summary')).toContainText(lead.simulated.median_label)
  await expect(page.getByTestId('lt-simulated-note')).toContainText('pas une réussite réelle')
  await expectAccessible(page, 'T03 délais')

  // Rapport hebdomadaire (aperçu de la semaine en cours) : trois comptes et un taux hors simulation.
  const preview = (await alice.call('GET', '/projects/vitrine/reports/preview')).body
  await page.goto('/projets/vitrine/rapports')
  await page.getByTestId('report-preview').click()
  await expect(page.getByTestId('report-real')).toContainText(String(preview.changes.succeeded))
  await expect(page.getByTestId('report-simulated')).toContainText(String(preview.changes.simulated))
  await expect(page.getByTestId('report-failed')).toContainText(String(preview.changes.failed))
  await expect(page.getByTestId('report-rate')).toContainText(
    preview.changes.success_rate === null ? '—' : `${preview.changes.success_rate} %`)
  await expectAccessible(page, 'T03 rapport hebdomadaire')

  // Cas mixte : l'écran reprend le taux du serveur, il ne le recalcule pas.
  await page.route('**/api/v1/dashboard', async (route) => {
    const body = await (await route.fetch()).json()
    body.totals = { ...body.totals, week_succeeded: 1, week_simulated: 2, week_failed: 1, week_success_rate: 50 }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) })
  })
  await page.goto('/tableau-de-bord')
  await expect(page.getByTestId('db-success-rate')).toHaveText('50 %')
  await expect(page.getByTestId('db-week-split')).toContainText('2 terminée(s) en simulation')
  await expectAccessible(page, 'T03 tableau de bord')
  await page.unrouteAll({ behavior: 'ignoreErrors' })
  await alice.dispose()
})
