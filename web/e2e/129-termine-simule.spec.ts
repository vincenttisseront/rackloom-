import { expect, expectAccessible, login, session, test } from './helpers'

/**
 * T02 — « Succès » : toutes les étapes ont été exécutées réellement. « Terminé (simulé) » : au moins une
 * étape simulée. Le classement est fait par le serveur (tests/integration/test_t02_termine_simule.py) et le
 * parcours réel de création est suivi par 10-parcours-principal. Ici : l'écran d'une demande pour les deux
 * classements (interception du seul GET de la demande), puis les écrans de pilotage sur les demandes réelles
 * laissées par les parcours précédents (création de machines avec vCenter fictif, donc simulées).
 */

const DEP = '00000000-0000-0000-0000-000000000129'

const card = {
  deployment_id: DEP,
  status: 'ready',
  status_label: 'Prêt',
  headline: 'Votre service est prêt',
  detail: 'contrôles réussis',
  service: { title: 'Serveur web Ubuntu', slug: 'ubuntu-web', version: '1.0.0' },
  environment: { slug: 'dev', name: 'dev', is_production: false },
  project: { slug: 'vitrine', name: 'Vitrine' },
  owner: 'Alice (opératrice)',
  access_mode: 'HTTP (port 80)',
  outputs: [],
  checked_at: new Date().toISOString(),
  checks: { succeeded: [], failed: [], summary: '1 réussie(s), 0 en échec' },
  technical: { deployment_status: 'active', service_reason: 'contrôles réussis', hosts: [], note: 'test' },
  notice: "L'état du service vient des contrôles de santé observés, pas du seul succès d'un job.",
}
const deployment = {
  id: DEP,
  status: 'active',
  status_label: 'Actif',
  service_status: 'ready',
  service_status_label: 'Prêt',
  service_reason: 'contrôles réussis',
  service_checked_at: new Date().toISOString(),
  template: { slug: 'ubuntu-web', title: 'Serveur web Ubuntu', version: '1.0.0' },
  role: 'subject',
  service_card: card,
}
const step = (name: string, job_label: string) => ({ name, state: 'succeeded', job_id: 'j', job_kind: 'k', job_label, finished_at: null })

test('T02 — une demande avec une étape simulée ne s’affiche jamais « Succès »', async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const created = await alice.call('POST', '/projects/vitrine/changes', { title: 'T02 terminé simulé' })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const id = created.body.id as string

  let patch: Record<string, unknown> = {}
  await login(page, 'alice')
  await page.route(`**/api/v1/changes/${id}`, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const real = await (await route.fetch()).json()
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...real, ...patch }) })
  })
  await page.route(`**/api/v1/deployments/${DEP}`, route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ ...deployment, hosts: [], allowed_actions: [], service_checks: [] }),
  }))
  const done = {
    kind: 'create',
    kind_label: 'Création',
    deployment_id: DEP,
    deployment,
    subject: { type: 'service', type_label: 'Service du catalogue', label: 'Serveur web Ubuntu 1.0.0' },
    state: 'succeeded',
    stage: { step: 3, phase: 'result', label: 'Résultat', stopped: false },
  }

  // Demande mixte : une étape réelle, une étape simulée → « Terminé (simulé) », étapes présentées à part.
  patch = {
    ...done,
    state_label: 'Terminé (simulé)',
    outcome: 'simulated',
    simulated: true,
    result: { object: 'service', deployment_id: DEP, simulated: true },
    execution_steps: {
      real: [step('Application du plan approuvé', 'Application du plan approuvé')],
      simulated: [step('Personnalisation invitée (vCenter fictif)', 'Préparation des machines')],
      simulated_note: "Au moins une étape a été simulée : rien de réel n'a été modifié pour ces étapes.",
    },
  }
  await page.goto(`/demandes/${id}`)
  await expect(page.getByTestId('change-state')).toHaveText('Terminé (simulé)')
  await expect(page.getByTestId('change-simulated-note')).toContainText('Terminé (simulé)')
  await expect(page.getByTestId('change-success-note')).toHaveCount(0)
  await expect(page.getByText('Succès — service prêt')).toHaveCount(0)
  await expect(page.getByTestId('steps-real')).toContainText('Application du plan approuvé')
  await expect(page.getByTestId('steps-real')).not.toContainText('Personnalisation invitée')
  await expect(page.getByTestId('steps-simulated')).toContainText('Personnalisation invitée (vCenter fictif)')
  await expect(page.getByTestId('steps-simulated-note')).toContainText('ne peut donc pas être classée « Succès »')
  await expectAccessible(page, 'T02 demande terminée en simulation')

  // Toutes les étapes réelles et service vérifié prêt → « Succès — service prêt » (critère 3).
  patch = {
    ...done,
    state_label: 'Succès',
    outcome: 'real',
    simulated: false,
    result: { object: 'service', deployment_id: DEP, simulated: false },
    execution_steps: {
      real: [step('Application du plan approuvé', 'Application du plan approuvé'), step('Vérification du service', 'Vérification du service')],
      simulated: [],
      simulated_note: null,
    },
  }
  await page.reload()
  await expect(page.getByTestId('change-state')).toHaveText('Succès')
  await expect(page.getByTestId('change-success-note')).toContainText('Succès — service prêt')
  await expect(page.getByTestId('change-simulated-note')).toHaveCount(0)
  await expect(page.getByTestId('steps-simulated')).toHaveCount(0)
  await page.unrouteAll({ behavior: 'ignoreErrors' })

  // Pilotage, sur les demandes réelles des parcours précédents : la création de machines du labo contient
  // des étapes simulées (vCenter fictif) ; elle est comptée à part et listée « Terminé (simulé) ».
  const changes = (await alice.call('GET', '/projects/vitrine/changes')).body as { state: string; state_label: string; simulated: boolean }[]
  const finished = changes.filter(c => c.state === 'succeeded')
  expect(finished.length, 'au moins une demande terminée (parcours antérieurs)').toBeGreaterThan(0)
  for (const c of finished) expect(c.state_label, 'libellé des listes').toBe(c.simulated ? 'Terminé (simulé)' : 'Succès')
  expect(finished.some(c => c.simulated), 'création de machines du labo : étapes simulées').toBe(true)
  const dashboard = (await alice.call('GET', '/dashboard')).body
  expect(dashboard.totals.week_simulated).toBeGreaterThan(0)

  await page.goto('/projets/vitrine')
  await expect(page.getByTestId('change-state').filter({ hasText: 'Terminé (simulé)' }).first()).toBeVisible()
  await page.goto('/tableau-de-bord')
  await expect(page.getByTestId('db-week-simulated')).toContainText('terminée(s) en simulation')
  await expectAccessible(page, 'T02 tableau de bord')
  await page.goto('/delais')
  await expect(page.getByTestId('lt-simulated')).toBeVisible()

  const cancelled = await alice.call('POST', `/changes/${id}/cancel`, {})
  expect(cancelled.status, JSON.stringify(cancelled.body)).toBe(200)
  await alice.dispose()
})
