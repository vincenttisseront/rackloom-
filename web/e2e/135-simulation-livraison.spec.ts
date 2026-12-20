import { expect, expectAccessible, login, press, session, test } from './helpers'

/**
 * T10 — « Simuler à blanc » sur une livraison simule la livraison elle-même, jamais une création de machines.
 * Les règles sont celles du serveur (tests/integration/test_t10_simulation_livraison.py) ; ici, l'écran : le
 * bouton suit ce que dit le serveur, et le rapport d'une livraison interceptée ne parle que de la livraison.
 */

const REPORT = {
  id: 'dr-1', at: '2026-12-18T09:30:00+00:00', subject: 'delivery', title: 'Simulation à blanc de la livraison',
  outcome: 'blocked', label: 'Bloquerait à l\'étape « Fenêtre, gel et démarrage »', blocked_at: 'execution',
  environment: { slug: 'dev', name: 'dev', is_production: false },
  steps: [
    { id: 'rendering', label: 'Rendu attendu', status: 'ok', summary: "Le rendu recalculé aujourd'hui est identique au rendu figé de la demande.", details: ['portail version 2 sur vit-dev-ctr-01', 'Empreinte du rendu figé : 08b519903540805b'], codes: [], rendering_current: true },
    { id: 'files', label: 'Fichiers concernés', status: 'ok', summary: '2 fichier(s) dans la livraison, dont 1 différent(s) de ce qui est en service.', details: ['compose.yaml : modifié', 'portail.env : inchangé'], codes: [] },
    { id: 'controls', label: 'Contrôles applicables', status: 'ok', summary: "Aucun contrôle ne refuse cette livraison aujourd'hui.", details: [], codes: [] },
    { id: 'approval', label: 'Approbation', status: 'ok', summary: "Par un approbateur du projet, distinct de l'auteur de la demande.", details: ["Peuvent approuver aujourd'hui : Bruno (approbateur)"], codes: [], approvers: ['Bruno (approbateur)'] },
    {
      id: 'execution', label: 'Fenêtre, gel et démarrage', status: 'blocked', summary: "Contrôles évaluables aujourd'hui ; tous sont rejoués au démarrage réel.",
      details: ['environnement gelé : « Incident en cours »'], codes: ['env_frozen'],
      checks: [
        { id: 'R080', label: 'Environnement non gelé', ok: false, reason: 'environnement gelé : « Incident en cours »', code: 'env_frozen' },
        { id: 'R090', label: 'Fenêtre de changement ouverte', ok: true, reason: null, code: null },
      ],
      later: [{ id: 'later-0', label: 'Approbation valide, liée à cette demande, à son plan et à son rendu' }, { id: 'later-1', label: 'Empreinte du rendu identique dans la livraison, la demande d\'exécution et le plan approuvé' }],
    },
    { id: 'health', label: 'Après le démarrage', status: 'ok', summary: "L'exécution d'une livraison est aujourd'hui simulée : la demande se terminerait en « Terminé (simulé) », sans vérification réelle du service.", details: ["Dépôt des fichiers sur l'hôte : simulé (aucun hôte Docker de laboratoire validé)", 'Démarrage du conteneur : simulé'], codes: [], simulated: true },
  ],
  codes: ['env_frozen'], estimate: null, digest: 'a'.repeat(64),
  note: "Simulation à blanc de la livraison : aucune demande, aucun job n'a été créé, aucun fichier n'a été déposé et aucun conteneur n'a été démarré. Le résultat vaut pour maintenant ; tout est revérifié à l'approbation et au démarrage.",
}

test('T10 — la simulation à blanc d\'une livraison porte sur la livraison', async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const created = await alice.call('POST', '/projects/vitrine/changes', { title: 'T10 simulation livraison' })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const id = created.body.id as string
  // Une demande de machines n'a pas de simulation de livraison.
  expect(created.body.simulation).toBeNull()

  let simulation: Record<string, unknown> = { subject: 'delivery', available: true, label: 'Simuler la livraison à blanc', reason: null }
  await login(page, 'alice')
  await page.route(`**/api/v1/changes/${id}`, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const real = await (await route.fetch()).json()
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...real, kind: 'app_deploy', kind_label: "Livraison d'application", simulation }) })
  })
  await page.route(`**/api/v1/changes/${id}/dry-run`, route => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(REPORT) }))

  await page.goto(`/demandes/${id}`)
  const button = page.getByTestId('dryrun-run')
  await expect(button).toHaveText('Simuler la livraison à blanc')
  await press(button)
  const report = page.getByTestId('dryrun-report')
  await expect(report.getByRole('heading', { name: 'Simulation à blanc de la livraison' })).toBeVisible()
  await expect(report.getByTestId('dryrun-outcome')).toContainText('Fenêtre, gel et démarrage')
  for (const step of ['rendering', 'files', 'controls', 'approval', 'execution', 'health']) {
    await expect(report.getByTestId(`dryrun-step-${step}`)).toBeVisible()
  }
  await expect(report.getByTestId('dryrun-step-files')).toContainText('compose.yaml : modifié')
  await expect(report.getByTestId('dryrun-step-approval')).toContainText('Bruno (approbateur)')
  await expect(report.getByTestId('dryrun-step-execution')).toContainText('environnement gelé')
  await expect(report.getByTestId('dryrun-step-health')).toContainText('Terminé (simulé)')
  // Jamais un parcours de création de machines.
  await expect(report.getByTestId('dryrun-step-plan')).toHaveCount(0)
  await expect(report.getByTestId('dryrun-step-configuration')).toHaveCount(0)
  await expect(report).not.toContainText('Terraform')
  await expect(report).not.toContainText('Ansible')
  await expectAccessible(page, 'T10 simulation de livraison')

  // Simulation non offerte : le bouton disparaît et la raison est dite.
  simulation = { subject: 'delivery', available: false, label: 'Simuler la livraison à blanc', reason: 'La simulation à blanc est réservée aux opérateurs du projet.' }
  await page.reload()
  await expect(page.getByTestId('dryrun-run')).toHaveCount(0)
  await expect(page.getByTestId('dryrun-unavailable')).toHaveText('La simulation à blanc est réservée aux opérateurs du projet.')
  await page.unrouteAll({ behavior: 'ignoreErrors' })

  const cancelled = await alice.call('POST', `/changes/${id}/cancel`, {})
  expect(cancelled.status, JSON.stringify(cancelled.body)).toBe(200)
  await alice.dispose()
})
