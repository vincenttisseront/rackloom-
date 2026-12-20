import { expect, expectAccessible, login, session, test } from './helpers'

/**
 * T06 — les natures de demande et les étapes d'exécution s'affichent avec un libellé fonctionnel ; aucun code
 * interne n'apparaît, même pour une valeur que l'écran ne connaît pas. Les libellés viennent du serveur
 * (tests/unit/test_t06_wording.py, tests/integration/test_t06_libelles.py) ; ici, les écrans, avec les jobs
 * et les événements de la demande interceptés pour couvrir les cas sans libellé.
 */

test('T06 — nature en clair dans les listes, étapes et chronologie sans code interne', async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const created = await alice.call('POST', '/projects/vitrine/changes', { title: 'T06 libellés' })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const id = created.body.id as string
  expect(created.body.kind_label).toBe('Création')

  await login(page, 'alice')
  // Liste du projet : colonne « Nature ».
  await page.goto('/projets/vitrine')
  const row = page.getByRole('row').filter({ hasText: created.body.ref as string })
  await expect(row.getByTestId('change-kind-label')).toHaveText('Création')
  // Accueil : la nature accompagne chaque demande récente et chaque entrée « À traiter ».
  await page.goto('/')
  await expect(page.getByTestId('change-kind-label').first()).toBeVisible()
  await expect(page.getByTestId('inbox-kind').first()).toHaveText(/Création|Modification|Livraison|Accès|Restauration|Redémarrage|Retrait|Correctif/)

  const job = (over: Record<string, unknown>) => ({
    id: crypto.randomUUID(), class: 'write', attempts: 1, blocked_reason: null, wait_reason: null, wait_reason_label: null,
    dispatched_at: null, cancel_requested_at: null, created_at: new Date().toISOString(), finished_at: null, simulated: false, steps: [], ...over,
  })
  await page.route(`**/api/v1/changes/${id}/jobs`, route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify([
      job({ kind: 'app_deploy', kind_label: "Livraison d'application conteneurisée (simulée)", state: 'succeeded', state_label: 'Terminé' }),
      job({ kind: 'tf_apply', kind_label: 'Application du plan approuvé', state: 'blocked', state_label: 'Bloqué', blocked_reason: 'self_approval', blocked_reason_label: "L'approbateur doit être distinct de l'auteur de la demande" }),
      // Valeurs que l'écran ne connaît pas et sans libellé du serveur : phrase générique, jamais le code.
      job({ kind: 'zz_inconnu', state: 'zz_etat', blocked_reason: 'zz_code' }),
    ]),
  }))
  await page.route(new RegExp(`/api/v1/changes/${id}/events$`), async (route) => {
    const now = new Date().toISOString()
    const ev = (n: number, type: string, data: Record<string, unknown>, extra: Record<string, unknown> = {}) => ({
      id: 900000 + n, type, source: 'system', severity: 'info', occurred_at: now, job_id: null, correlation_id: id, data, ...extra,
    })
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([
        ev(1, 'app.release_created', {}, { label: "Livraison d'application préparée" }),
        ev(2, 'zz.type_inconnu', {}),
        ev(3, 'job.failed', { kind: 'zz_inconnu' }),
        ev(4, 'job.queued', { kind: 'app_deploy' }, { job_label: "Livraison d'application conteneurisée (simulée)" }),
      ]),
    })
  })
  await page.goto(`/demandes/${id}`)
  await expect(page.getByTestId('change-kind')).toHaveText('Création')
  const jobs = page.getByTestId('job')
  await expect(jobs).toHaveCount(3)
  await expect(jobs.nth(0).getByTestId('job-kind')).toHaveText("Livraison d'application conteneurisée (simulée)")
  await expect(jobs.nth(1).getByTestId('job-blocked-reason')).toHaveText("L'approbateur doit être distinct de l'auteur de la demande")
  await expect(jobs.nth(2).getByTestId('job-kind')).toHaveText('Étape d’exécution')
  await expect(jobs.nth(2).getByTestId('job-blocked-reason')).toContainText('Blocage à examiner')
  const timeline = page.getByTestId('timeline')
  await expect(timeline).toContainText("Livraison d'application préparée")
  await expect(timeline).toContainText('Événement enregistré')
  await expect(timeline).toContainText("Livraison d'application conteneurisée (simulée) : en file")
  for (const code of ['zz_inconnu', 'zz_etat', 'zz_code', 'zz.type_inconnu', 'app_deploy', 'tf_apply', 'self_approval']) {
    await expect(page.locator('main')).not.toContainText(code)
  }
  await expectAccessible(page, 'T06 page de la demande')
  await page.unrouteAll({ behavior: 'ignoreErrors' })

  const cancelled = await alice.call('POST', `/changes/${id}/cancel`, {})
  expect(cancelled.status, JSON.stringify(cancelled.body)).toBe(200)
  await alice.dispose()
})
