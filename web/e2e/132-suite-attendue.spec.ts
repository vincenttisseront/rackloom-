import { expect, expectAccessible, login, session, test } from './helpers'

/**
 * T07 — chaque demande dit où elle en est, qui doit agir et quelle est l'action suivante. La ligne est calculée
 * par le serveur (tests/integration/test_t07_suite_attendue.py) ; ici, l'écran sur un brouillon réel, puis sur
 * les états interceptés que ce parcours ne peut pas provoquer vite (approbation attendue, fenêtre, blocage).
 */

test('T07 — où en est la demande, qui doit agir, action suivante', async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const created = await alice.call('POST', '/projects/vitrine/changes', { title: 'T07 suite attendue' })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const id = created.body.id as string
  expect(created.body.status_line.where).toBe('Brouillon, pas encore soumise')

  let patch: Record<string, unknown> = {}
  await login(page, 'alice')
  await page.route(`**/api/v1/changes/${id}`, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const real = await (await route.fetch()).json()
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...real, ...patch }) })
  })

  // Brouillon réel : la demandeuse doit agir.
  await page.goto(`/demandes/${id}`)
  const line = page.getByTestId('status-line')
  await expect(line.getByTestId('status-where')).toContainText('Brouillon, pas encore soumise')
  await expect(line.getByTestId('status-who')).toContainText('Un opérateur du projet')
  await expect(line.getByTestId('status-you')).toBeVisible()
  await expect(line.getByTestId('status-next')).not.toBeEmpty()
  await expectAccessible(page, 'T07 brouillon')

  // En attente d'approbation : l'approbateur doit agir, pas la demandeuse.
  patch = {
    state: 'plan_ready',
    state_label: "En attente d'approbation",
    reason: null,
    status_line: {
      where: "En attente d'approbation", detail: null, cause: null, who: 'Un approbateur du projet', who_names: ['Bruno (approbateur)'],
      you: false, next: "Examiner le plan, puis l'approuver ou le refuser", next_action: 'approve', tone: 'info', wait: null,
    },
  }
  await page.reload()
  await expect(page.getByTestId('change-state')).toHaveText("En attente d'approbation")
  await expect(line.getByTestId('status-who')).toContainText('Un approbateur du projet (Bruno (approbateur))')
  await expect(line.getByTestId('status-you')).toHaveCount(0)
  await expect(line.getByTestId('status-next')).toHaveText("Examiner le plan, puis l'approuver ou le refuser")

  // Approuvée : l'attente est nommée (ici la fenêtre), pas un simple « Approuvée ».
  patch = {
    state: 'approved',
    state_label: 'Approuvée, attend la prochaine fenêtre',
    reason: null,
    status_line: {
      where: 'Approuvée, attend la prochaine fenêtre', detail: "Hors fenêtre de maintenance : démarrage à l'ouverture suivante, le 21/12 à 22:00 (Europe/Paris).",
      cause: null, who: 'Personne : le démarrage est automatique', who_names: [], you: false,
      next: "Aucune action : la demande démarrera d'elle-même", next_action: null, tone: 'info', wait: { code: 'window', until: null },
    },
  }
  await page.reload()
  await expect(page.getByTestId('change-state')).toHaveText('Approuvée, attend la prochaine fenêtre')
  await expect(line.getByTestId('status-detail')).toContainText("démarrage à l'ouverture suivante")

  // Blocage : la cause lisible est en tête de page, une seule fois.
  const cause = "Dossier d'exécution modifié depuis l'approbation"
  patch = {
    state: 'blocked',
    state_label: "Bloquée à l'admission",
    reason: cause,
    reason_tone: 'bad',
    status_line: {
      where: 'Bloquée au démarrage', detail: null, cause, who: 'Un opérateur du projet', who_names: [], you: true,
      next: 'Demander une nouvelle planification', next_action: 'replan', tone: 'bad', wait: null,
    },
  }
  await page.reload()
  await expect(line.getByTestId('status-where')).toContainText('Bloquée au démarrage')
  await expect(page.getByTestId('change-reason')).toHaveCount(1)
  await expect(page.getByTestId('change-reason')).toHaveText(cause)
  await expectAccessible(page, 'T07 demande bloquée')
  await page.unrouteAll({ behavior: 'ignoreErrors' })

  const cancelled = await alice.call('POST', `/changes/${id}/cancel`, {})
  expect(cancelled.status, JSON.stringify(cancelled.body)).toBe(200)
  await alice.dispose()
})
