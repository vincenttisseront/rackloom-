import { expect, expectAccessible, login, session, test } from './helpers'

/**
 * T08 — la décision d'approbation est visible en permanence sur la page d'une demande, sans ouvrir la
 * chronologie : qui, quand, commentaire, contenu et empreinte, validité. Les règles sont celles du serveur
 * (tests/integration/test_t08_decision_visible.py) ; ici, l'écran sur un brouillon réel, puis sur des
 * décisions interceptées que ce parcours ne peut pas provoquer vite. La chronologie donne la date complète.
 */

const DIGEST = 'a3f1c29b7d5e4f608192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8'

test("T08 — décision d'approbation visible en permanence, chronologie datée", async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const created = await alice.call('POST', '/projects/vitrine/changes', { title: 'T08 décision visible' })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const id = created.body.id as string
  expect(created.body.decisions?.items ?? []).toEqual([])

  let patch: Record<string, unknown> = {}
  await login(page, 'alice')
  await page.route(`**/api/v1/changes/${id}`, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const real = await (await route.fetch()).json()
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...real, ...patch }) })
  })

  // Brouillon réel : l'absence de décision est dite, sans rien ouvrir.
  await page.goto(`/demandes/${id}`)
  const box = page.getByTestId('decisions')
  await expect(box.getByRole('heading', { name: "Décision d'approbation" })).toBeVisible()
  await expect(box.getByTestId('decision-empty')).toContainText('Aucune décision')
  await expect(box.getByTestId('decision-item')).toHaveCount(0)
  // La chronologie affiche le jour, le mois et l'année, pas seulement l'heure.
  await expect(page.getByTestId('timeline-date').first()).toHaveText(/^\d{2}\/\d{2}\/\d{4}$/)

  // Approbation en vigueur, précédée d'un refus sur un plan antérieur : une seule personne décide à chaque fois.
  patch = {
    decisions: {
      empty: null,
      items: [
        {
          id: 'd-2', subject: 'plan', subject_label: 'Plan', decision: 'approved', decision_label: 'Approuvé',
          by: 'Bruno (approbateur)', at: '2026-12-18T09:41:07+00:00', comment: 'Conforme à la fenêtre de jeudi',
          about: 'Plan de la version 2 du besoin (plan courant)', digest: DIGEST,
          validity: { code: 'valid', label: 'Valide', tone: 'info', detail: "Elle couvre exactement ce plan et cette empreinte, ne sert qu'une fois et reste vérifiée au démarrage de chaque étape." },
        },
        {
          id: 'd-1', subject: 'plan', subject_label: 'Plan', decision: 'rejected', decision_label: 'Refusé',
          by: 'Bruno (approbateur)', at: '2026-12-17T16:02:44+00:00', comment: 'Le port publié ne convient pas',
          about: 'Plan de la version 1 du besoin (plan précédent)', digest: DIGEST.split('').reverse().join(''),
          validity: { code: 'rejected', label: 'Refus enregistré', tone: 'bad', detail: 'Ce plan ne sera pas exécuté. Le besoin a changé depuis : cette décision concerne une version précédente.' },
        },
      ],
    },
  }
  await page.reload()
  await expect(box.getByTestId('decision-empty')).toHaveCount(0)
  const items = box.getByTestId('decision-item')
  await expect(items).toHaveCount(2)
  const current = items.nth(0)
  await expect(current.getByTestId('decision-verdict')).toHaveText('Approuvé')
  await expect(current.getByTestId('decision-by')).toHaveText('Bruno (approbateur)')
  // Date complète, heure de Paris.
  await expect(current.getByTestId('decision-at')).toHaveText('18 décembre 2026 à 10:41:07')
  await expect(current.getByTestId('decision-comment')).toContainText('Conforme à la fenêtre de jeudi')
  await expect(current.getByTestId('decision-about')).toContainText('Plan de la version 2 du besoin (plan courant)')
  await expect(current.getByTestId('decision-digest')).toHaveText(DIGEST.slice(0, 16))
  await expect(current.getByTestId('decision-validity-label')).toHaveText('Valide')
  await expect(current.getByTestId('decision-validity')).toContainText("ne sert qu'une fois")
  const past = items.nth(1)
  await expect(past.getByTestId('decision-verdict')).toHaveText('Refusé')
  await expect(past.getByTestId('decision-comment')).toContainText('Le port publié ne convient pas')
  await expect(past.getByTestId('decision-validity-label')).toHaveText('Refus enregistré')
  // Aucun second approbateur, aucun relecteur : la carte ne propose aucune action.
  await expect(box.getByRole('button')).toHaveCount(0)
  await expectAccessible(page, 'T08 décisions')

  // Décision révoquée : l'état de validité le dit en clair.
  patch = {
    decisions: {
      empty: null,
      items: [{
        id: 'd-3', subject: 'plan', subject_label: 'Plan', decision: 'approved', decision_label: 'Approuvé',
        by: 'Bruno (approbateur)', at: '2026-12-18T09:41:07+00:00', comment: null,
        about: 'Plan de la version 2 du besoin (plan précédent)', digest: DIGEST,
        validity: { code: 'revoked', label: 'Révoquée', tone: 'warn', detail: 'Le besoin a été modifié après cette décision : elle ne vaut plus, et le nouveau plan demande une nouvelle approbation.' },
      }],
    },
  }
  await page.reload()
  await expect(items).toHaveCount(1)
  await expect(items.first().getByTestId('decision-validity-label')).toHaveText('Révoquée')
  await expect(items.first().getByTestId('decision-comment')).toHaveText('Aucun commentaire')
  await page.unrouteAll({ behavior: 'ignoreErrors' })

  const cancelled = await alice.call('POST', `/changes/${id}/cancel`, {})
  expect(cancelled.status, JSON.stringify(cancelled.body)).toBe(200)
  await alice.dispose()
})
