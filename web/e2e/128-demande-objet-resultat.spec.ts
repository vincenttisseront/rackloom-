import { expect, expectAccessible, login, session, test } from './helpers'

/**
 * T01 — la page d'une demande ne présente la fiche d'un service comme résultat que si ce service est
 * l'objet de la demande et que l'exécution est terminée. Le calcul (objet, étape, résultat, rôle du
 * service rattaché) est fait par le serveur : tests/integration/test_t01_page_demande.py. Ici, l'écran
 * est vérifié sur une vraie demande sans service, puis sur les lectures que la pile de test ne sait pas
 * produire (pas d'hôte de conteneurs) par interception du seul GET de la demande.
 */

const HOST = '00000000-0000-0000-0000-000000000128'

const hostCard = {
  deployment_id: HOST,
  status: 'ready',
  status_label: 'Prêt',
  headline: 'Votre service est prêt',
  detail: 'contrôles réussis',
  service: { title: 'Hôte de conteneurs', slug: 'docker-host', version: '1.0.0' },
  environment: { slug: 'dev', name: 'Développement', is_production: false },
  project: { slug: 'vitrine', name: 'Vitrine' },
  owner: 'Alice (opératrice)',
  access_mode: 'SSH',
  outputs: [],
  checked_at: new Date().toISOString(),
  checks: { succeeded: [], failed: [], summary: '1 réussie(s), 0 en échec' },
  technical: { deployment_status: 'active', service_reason: 'contrôles réussis', hosts: [], note: 'test' },
  notice: "L'état du service vient des contrôles de santé observés, pas du seul succès d'un job.",
}

const hostSummary = (role: 'host' | 'subject') => ({
  id: HOST,
  status: 'active',
  status_label: 'Actif',
  service_status: 'ready',
  service_status_label: 'Prêt',
  service_reason: 'contrôles réussis',
  service_checked_at: new Date().toISOString(),
  template: { slug: 'docker-host', title: 'Hôte de conteneurs', version: '1.0.0' },
  role,
  service_card: hostCard,
})

test('T01 — objet, étape et résultat réels d’une demande', async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const created = await alice.call('POST', '/projects/vitrine/changes', { title: 'T01 objet et résultat' })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const id = created.body.id as string

  // Critère 2 : demande réelle sans service rattaché → aucun encart de service, étape réellement atteinte.
  await login(page, 'alice')
  await page.goto(`/demandes/${id}`)
  await expect(page.getByTestId('change-summary')).toBeVisible()
  await expect(page.getByTestId('change-kind')).toHaveText('Création')
  await expect(page.getByTestId('change-project')).toContainText('Vitrine')
  await expect(page.getByTestId('change-stage')).toContainText('1. Décrire le besoin')
  await expect(page.getByTestId('service-result')).toHaveCount(0)
  await expect(page.getByTestId('service-card')).toHaveCount(0)
  await expect(page.getByTestId('change-outcome')).toHaveCount(0)
  await expect(page.getByText('Votre service est prêt')).toHaveCount(0)
  await expect(page.locator('.steps [aria-current="step"]')).toContainText('Décrire le besoin')
  await expectAccessible(page, 'T01 demande sans service')

  let patch: Record<string, unknown> = {}
  await page.route(`**/api/v1/changes/${id}`, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const real = await (await route.fetch()).json()
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...real, ...patch }) })
  })
  await page.route(`**/api/v1/deployments/${HOST}`, route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ ...hostSummary('host'), hosts: [], allowed_actions: [], service_checks: [] }),
  }))
  const delivery = {
    kind: 'app_deploy',
    kind_label: "Livraison d'application",
    deployment_id: HOST,
    deployment: hostSummary('host'),
    subject: { type: 'application', type_label: 'Application', label: 'portail version 1', app: 'portail', host_label: 'vit-dev-ctr-01' },
    current_version_no: 1,
  }

  // Critère 1 : livraison en brouillon sur un hôte « prêt » → l'hôte est un contexte, jamais le résultat.
  patch = { ...delivery, stage: { step: 2, phase: 'submit', label: 'Vérifier et soumettre', stopped: false }, result: null }
  await page.reload()
  await expect(page.getByTestId('change-kind')).toHaveText("Livraison d'application")
  await expect(page.getByTestId('change-subject')).toContainText('Application : portail version 1')
  await expect(page.getByTestId('change-host-context')).toContainText("n'est pas le résultat de cette demande")
  await expect(page.getByTestId('change-stage')).toContainText('2. Vérifier et soumettre')
  await expect(page.getByTestId('service-result')).toHaveCount(0)
  await expect(page.getByTestId('service-card')).toHaveCount(0)
  await expect(page.getByTestId('change-outcome')).toHaveCount(0)
  await expect(page.getByText('Votre service est prêt')).toHaveCount(0)
  await expect(page.getByText('Succès — service prêt')).toHaveCount(0)
  await expectAccessible(page, 'T01 livraison en brouillon')

  // Critère 4 : un refus reste visible alors qu'un service est rattaché ; toujours aucun résultat.
  patch = {
    ...delivery,
    state: 'rejected',
    state_label: 'Refusée',
    reason: 'Demande refusée : fenêtre inadaptée',
    reason_tone: 'bad',
    stage: { step: 3, phase: 'plan', label: 'Plan et approbation', stopped: false },
    result: null,
  }
  await page.reload()
  await expect(page.getByTestId('change-reason')).toHaveText('Demande refusée : fenêtre inadaptée')
  await expect(page.getByTestId('change-stage')).toContainText('Plan et approbation')
  await expect(page.getByTestId('service-result')).toHaveCount(0)
  await expect(page.getByTestId('change-outcome')).toHaveCount(0)

  // Exécution terminée : le résultat est la livraison (ici simulée), pas la fiche de l'hôte.
  patch = {
    ...delivery,
    state: 'succeeded',
    state_label: 'Terminé (simulé)',
    outcome: 'simulated',
    simulated: true,
    reason: null,
    reason_tone: 'info',
    stage: { step: 3, phase: 'result', label: 'Résultat', stopped: false },
    result: { object: 'app_deploy', title: 'Livraison', label: 'Déployée (simulé)', tone: 'neutral', simulated: true },
  }
  await page.reload()
  await expect(page.getByTestId('change-state')).toHaveText('Terminé (simulé)')
  await expect(page.getByTestId('change-outcome')).toContainText('Livraison : Déployée (simulé)')
  await expect(page.getByTestId('change-outcome')).toContainText("rien n'a été modifié")
  await expect(page.getByTestId('service-result')).toHaveCount(0)
  await expect(page.getByText('Votre service est prêt')).toHaveCount(0)
  await expectAccessible(page, 'T01 livraison terminée')

  // Critère 3 : quand le service est l'objet de la demande et que l'exécution est terminée, sa fiche
  // reste le résultat (le parcours réel est couvert par 10-parcours-principal).
  patch = {
    kind: 'create',
    kind_label: 'Création',
    deployment_id: HOST,
    deployment: hostSummary('subject'),
    subject: { type: 'service', type_label: 'Service du catalogue', label: 'Hôte de conteneurs 1.0.0' },
    state: 'succeeded',
    state_label: 'Succès',
    outcome: 'real',
    simulated: false,
    stage: { step: 3, phase: 'result', label: 'Résultat', stopped: false },
    result: { object: 'service', deployment_id: HOST, simulated: false },
  }
  await page.reload()
  await expect(page.getByTestId('service-result')).toContainText('Votre service est prêt')
  await expect(page.getByTestId('service-result')).toContainText('Succès — service prêt')
  await expect(page.getByTestId('change-host-context')).toHaveCount(0)

  await page.unrouteAll({ behavior: 'ignoreErrors' })
  const cancelled = await alice.call('POST', `/changes/${id}/cancel`, {})
  expect(cancelled.status, JSON.stringify(cancelled.body)).toBe(200)
  await alice.dispose()
})
