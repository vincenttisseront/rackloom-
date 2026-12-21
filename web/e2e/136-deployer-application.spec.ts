import { expect, expectAccessible, login, press, session, test } from './helpers'

/**
 * Parcours express « Déployer une application » : une phrase, six étapes. Les règles sont celles du serveur
 * (tests/integration/test_express_deployer.py, PostgreSQL éphémère) ; ici, l'écran : chaque information avec son
 * origine, la grille des prérequis et leur action suivante, les seules questions manquantes, le plan d'une
 * livraison (jamais d'une création de VM), une seule approbation humaine et un résultat simulé jamais présenté
 * comme un succès. Les réponses du serveur sont interceptées : la pile e2e n'a pas de VM d'applications.
 */

const field = (id: string, label: string, display: string | null, origin: string, originLabel: string, note: string | null = null) =>
  ({ id, label, value: display, display, origin, origin_label: originLabel, note })
const check = (id: string, label: string, status: string, statusLabel: string, detail: string, next: any = null, required = true) =>
  ({ id, label, status, status_label: statusLabel, detail, next, required })
const LABELS = { validated: 'Validé', to_confirm: 'À confirmer', to_complete: 'À compléter', blocking: 'Bloquant', unavailable: 'Non disponible', unverified: 'Non vérifié', simulated: 'Simulé' }

function evaluation(ready: boolean) {
  const version = ready ? field('version', 'Version souhaitée', 'version 2', 'chosen', 'Choisi par vous')
    : field('version', 'Version souhaitée', 'version 2', 'proposed', 'Proposé, à confirmer', 'Dernière version publiée de l\'application : confirmez-la.')
  const checks = [
    check('vm', 'VM existante', 'validated', 'Validé', 'vit-dev-ctr-01 existe (état du service : Prêt).'),
    check('repository', 'Dépôt accessible', 'unavailable', 'Non disponible', 'Aucun dépôt déclaré pour cette application.', { label: 'Déclarer le dépôt', to: '/projets/vitrine/depots', step: null }, false),
    ready ? check('version', 'Version identifiée', 'validated', 'Validé', 'Version 2 publiée.')
      : check('version', 'Version identifiée', 'to_complete', 'À compléter', 'La version à mettre en service n\'est pas encore établie.', { label: 'Choisir la version', to: null, step: 'complements' }),
    check('capability', 'Capacité de déploiement', 'simulated', 'Simulé', 'Exécution simulée : la demande se terminera en « Terminé (simulé) ».', null, false),
    check('notification', 'Notification de fin', 'unverified', 'Non vérifié', 'L\'envoi réel d\'une notification n\'est pas vérifié.', null, false),
  ]
  return {
    reading: {
      fields: [
        field('application', 'Application', 'Portail', 'explicit', 'Fourni dans votre demande'),
        version,
        field('environment', 'Environnement', 'dev', 'explicit', 'Fourni dans votre demande'),
        field('host', 'VM cible', 'vit-dev-ctr-01', 'known', 'Connu par Rackloom', 'VM où cette application est en service dans cet environnement.'),
        field('requester', 'Demandeur', 'Alice (opératrice)', 'known', 'Connu par Rackloom'),
      ],
      questions: ready ? [] : [{ field: 'version', label: 'Version souhaitée', text: 'Quelle version mettre en service ?', kind: 'choice', choices: [{ value: 2, label: 'Version 2 (dernière publiée)' }, { value: 1, label: 'Version 1 (en service)' }], proposed: 2, note: null }],
      incoherences: [], warnings: [], has_secret: false, machine_creation: false,
      summary: 'Déployer Portail sur la VM existante vit-dev-ctr-01 de l\'environnement dev.',
    },
    selection: {}, checks, status_labels: LABELS,
    can_submit: ready,
    blockers: ready ? [] : [checks[2]],
    plan: ready ? {
      nature: 'Livraison d\'une application sur une VM existante : aucune VM n\'est créée.',
      what: 'Portail, version 2', source: 'Version 2 publiée de l\'application', repository: null,
      target: 'vit-dev-ctr-01', environment: 'dev', is_production: false, current_version: 1, current_simulated: true, new_version: 2,
      modified: ['Configuration (non secrète) : APP_MODE=production → APP_MODE=maintenance'],
      unchanged: ['La VM elle-même : aucune VM n\'est créée, redimensionnée ni reconfigurée.'],
      saved: ['Rendu de la version 1 en service, figé dans la demande à l\'envoi.'],
      controls: ['Réponse du chemin de santé déclaré par l\'application.'],
      limitations: [{ label: 'Capacité de déploiement', status: 'simulated', status_label: 'Simulé', detail: 'Exécution simulée.' }],
      approvers: ['Bruno (approbateur)'], approval_rule: 'Une seule approbation humaine.', window: 'Fenêtre ouverte.',
      rollback: 'Revenir à la version 1 reste possible par une nouvelle livraison approuvée.',
      origins: { application: 'Fourni dans votre demande', host: 'Connu par Rackloom', version: 'Choisi par vous' },
      digest: 'b'.repeat(64), interruption: 'Le service de l\'application redémarre pendant la livraison.',
    } : null,
  }
}

function brief(final: any) {
  return {
    title: 'Déploiement d\'une application sur une VM existante',
    nature: 'Livraison d\'application sur une VM qui existe déjà : aucune VM n\'est créée, redimensionnée ni reconfigurée.',
    express: true, need: 'Déploie la nouvelle version du portail en dev', need_label: 'Besoin exprimé',
    requester: 'Alice (opératrice)', requested_at: '2026-12-21T13:00:00+00:00', application: 'Portail', target: 'vit-dev-ctr-01',
    environment: 'dev', is_production: false, version: { new: 2, image: 'vitrine/portail', current: 1, current_simulated: true },
    current_state: 'Version 1 en service sur vit-dev-ctr-01 (livraison simulée)', expected_state: 'Version 2 en service sur vit-dev-ctr-01',
    differences: ['Configuration (non secrète) : APP_MODE=production → APP_MODE=maintenance'],
    risks: ['Le service de l\'application redémarre pendant la livraison : courte interruption à prévoir.'],
    controls: ['Réponse du chemin de santé déclaré par l\'application.'],
    simulated: ['Exécution simulée : aucun hôte Docker de laboratoire n\'est validé.'],
    limitations: ['Notification de fin : envoi réel non vérifié.'],
    snapshot: { label: 'Rendu de la version 1 en service, figé dans la demande avant toute modification', at: '2026-12-21T13:00:00+00:00', digest: 'aa98' },
    window: { not_before: null, effective_start: '2026-12-21T13:00:00+00:00', timezone: 'Europe/Paris', note: null, label: 'Dès l\'approbation' },
    approval_rule: 'Une seule approbation humaine, par une autre personne que le demandeur.',
    execution: {
      steps: [
        { id: 'snapshot', label: 'Instantané avant modification', status: 'done', status_label: 'Fait', detail: 'Figé.' },
        { id: 'approval', label: 'Approbation', status: final ? 'done' : 'pending', status_label: final ? 'Fait' : 'À venir', detail: '' },
        { id: 'deploy', label: 'Déploiement sur la VM', status: final ? 'simulated' : 'pending', status_label: final ? 'Simulé' : 'À venir', detail: '' },
      ],
      final, rollback: { possible: true, label: 'Revenir à la version 1 : une nouvelle livraison approuvée.' },
    },
  }
}

test('Parcours express : de la phrase au résultat simulé, sans faux succès', async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const created = await alice.call('POST', '/projects/vitrine/changes', { title: 'Parcours express (e2e)' })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const id = created.body.id as string

  let ready = false
  let final: any = null
  let submitted = 0
  await login(page, 'alice')
  await page.route('**/api/v1/express/deploy/evaluate', async (route) => {
    const sent = route.request().postDataJSON()
    ready = sent.selection?.version === 2
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(evaluation(ready)) })
  })
  await page.route('**/api/v1/express/deploy/submit', async (route) => {
    submitted += 1
    expect(route.request().postDataJSON().expected_digest).toBe('b'.repeat(64))
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ change_id: id, ref: created.body.ref, state: 'plan_ready' }) })
  })
  await page.route(`**/api/v1/changes/${id}`, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const real = await (await route.fetch()).json()
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...real, kind: 'app_deploy', state_label: final ? 'Terminé (simulé)' : real.state_label, deployment_brief: brief(final) }) })
  })

  // Le menu mène au parcours.
  await page.getByRole('link', { name: 'Déployer une application' }).first().click()
  await expect(page.getByRole('heading', { level: 1, name: 'Déployer une application' })).toBeVisible()

  // 1. Comprendre le besoin : chaque information avec son origine.
  await page.getByTestId('deployer-text').fill('Déploie la nouvelle version du portail sur la VM de dev déjà utilisée')
  await press(page.getByTestId('deployer-understand'))
  await expect(page.getByTestId('origin-application')).toHaveText('Fourni dans votre demande')
  await expect(page.getByTestId('origin-host')).toHaveText('Connu par Rackloom')
  await expect(page.getByTestId('origin-version')).toHaveText('Proposé, à confirmer')
  await expectAccessible(page, 'parcours express, besoin')

  // 2. Prérequis : états lisibles, action suivante, limitations jamais présentées comme un succès.
  await press(page.getByTestId('deployer-next'))
  await expect(page.getByTestId('check-status-version')).toHaveText('À compléter')
  await expect(page.getByTestId('check-status-capability')).toHaveText('Simulé')
  await expect(page.getByTestId('check-status-notification')).toHaveText('Non vérifié')
  await expect(page.getByTestId('check-repository').getByRole('link', { name: 'Déclarer le dépôt' })).toBeVisible()
  await expectAccessible(page, 'parcours express, prérequis')

  // 3. Seule la question manquante est posée.
  await press(page.getByTestId('deployer-next'))
  await expect(page.locator('[data-testid^="question-"]')).toHaveCount(1)
  await page.getByTestId('choice-version-2').check()
  await expect(page.getByTestId('question-version')).toBeVisible()

  // 4. Plan : une livraison sur une VM existante, ce qui change et ce qui reste inchangé.
  await press(page.getByTestId('deployer-next'))
  await expect(page.getByTestId('plan-nature')).toContainText('aucune VM n\'est créée')
  await expect(page.getByTestId('plan-unchanged')).toContainText('La VM elle-même')
  await expect(page.getByTestId('plan-current')).toContainText('Version 1')
  await expect(page.getByTestId('plan-new')).toContainText('Version 2')
  await expectAccessible(page, 'parcours express, plan')

  // 5. Envoi en approbation : personne n'a approuvé, une seule approbation humaine.
  await press(page.getByTestId('deployer-submit'))
  await expect(page.getByTestId('deployer-submitted')).toContainText('Personne n’a encore approuvé')
  expect(submitted).toBe(1)
  await expect(page.getByTestId('deployment-brief')).toContainText('aucune VM n\'est créée')

  // 6. Exécution simulée : « Terminé, simulé », jamais « Succès ».
  final = { code: 'simulated', label: 'Terminé, simulé', tone: 'neutral', detail: 'Rien de réel n\'a été modifié sur la VM.', simulated: true }
  await press(page.getByTestId('deployer-refresh'))
  await press(page.getByTestId('deployer-follow'))
  await expect(page.getByTestId('brief-final')).toContainText('Terminé, simulé')
  await expect(page.getByTestId('brief-step-deploy')).toContainText('Simulé')
  await expect(page.getByTestId('deployer-step-execution')).not.toContainText('Succès')
  await expectAccessible(page, 'parcours express, exécution')

  // La page de la demande présente le même déploiement à l'approbateur.
  await page.goto(`/demandes/${id}`)
  await expect(page.getByTestId('deployment-brief')).toBeVisible()
  await expect(page.getByTestId('brief-current')).toContainText('Version 1')
  await expect(page.getByTestId('brief-expected')).toContainText('Version 2')
  await expectAccessible(page, 'demande de déploiement')
  await page.unrouteAll({ behavior: 'ignoreErrors' })

  const cancelled = await alice.call('POST', `/changes/${id}/cancel`, {})
  expect(cancelled.status, JSON.stringify(cancelled.body)).toBe(200)
  await alice.dispose()
})
