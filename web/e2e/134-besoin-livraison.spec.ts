import { expect, expectAccessible, login, session, test } from './helpers'

/**
 * T09 — une livraison d'application n'est plus présentée comme un besoin saisi : la page range chaque
 * information sous son origine réelle, et « Modifier le besoin » n'apparaît que s'il existe un besoin humain.
 * Les règles sont celles du serveur (tests/integration/test_t09_besoin_livraison.py) ; ici, l'écran sur une
 * demande de machines réelle (besoin modifiable), puis sur une livraison interceptée.
 */

const item = (label: string, value: string | null, origin: string, note: string | null = null) => ({ label, value, origin, note })

test("T09 — livraison : saisi, observé, proposé et calculé sont distincts", async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const created = await alice.call('POST', '/projects/vitrine/changes', { title: 'T09 besoin livraison' })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const id = created.body.id as string
  expect(created.body.delivery_request).toBeNull()

  let patch: Record<string, unknown> = {}
  await login(page, 'alice')
  await page.route(`**/api/v1/changes/${id}`, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const real = await (await route.fetch()).json()
    const merged = { ...real, ...patch }
    if (patch.drop_edit) merged.allowed_actions = real.allowed_actions.filter((a: { action: string }) => a.action !== 'edit')
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(merged) })
  })

  // Demande de machines réelle : un besoin humain existe, il est modifiable, aucune section de livraison.
  await page.goto(`/demandes/${id}`)
  await expect(page.getByRole('link', { name: 'Modifier le besoin' })).toBeVisible()
  await expect(page.getByTestId('delivery-request')).toHaveCount(0)

  // Livraison : le serveur n'offre pas « Modifier le besoin » et range les informations par origine.
  patch = {
    drop_edit: true,
    kind: 'app_deploy',
    kind_label: "Livraison d'application",
    need: null,
    need_provenance: null,
    delivery_request: {
      human: {
        by: 'Alice (opératrice)', at: '2026-12-18T09:12:00+00:00',
        items: [
          item('Application', 'portail', 'Saisi par une personne'),
          item('Version à livrer', 'version 2', 'Saisi par une personne'),
          item('Environnement', 'dev', 'Saisi par une personne'),
          item("Hôte d'applications", 'vit-dev-ctr-01', 'Saisi par une personne'),
          item('Motif', 'Mise en service du portail', 'Saisi par une personne'),
        ],
      },
      observed: {
        simulated: true, note: "Lecture simulée : aucun hôte n'a été interrogé.",
        items: [
          item('En service avant cette livraison', 'version 1', 'Observé', "D'après la dernière livraison enregistrée ; son rendu est conservé comme instantané."),
          { ...item("Dernière lecture de l'application", 'Lecture simulée', 'Observé', 'Relevée le'), at: '2026-12-18T08:00:00+00:00' },
        ],
      },
      assistant: { items: [], empty: "Aucune proposition de l'assistant n'est rattachée à cette livraison." },
      required: {
        items: [
          item('Nom du conteneur', 'rl-vitrine-portail', 'Calculé par Rackloom', 'Rackloom (convention de nommage)'),
          item('Secrets référencés', '1 (valeurs jamais affichées)', 'Calculé par Rackloom'),
        ],
        carrier: [
          item("Libellé d'usage", 'Application portail v2', 'Calculé par Rackloom'),
          item('Échéance technique du dossier', '2027-01-01', 'Calculé par Rackloom'),
        ],
        carrier_note: "Ces valeurs de portage sont produites par Rackloom pour faire passer la livraison par le plan et l'approbation. Personne ne les a saisies ; elles ne modifient ni l'hôte ni sa durée de vie.",
      },
      editable: false,
      editable_note: "Une livraison n'a pas de besoin modifiable : pour la changer, préparez une nouvelle livraison depuis la page de l'application.",
    },
  }
  await page.reload()
  const box = page.getByTestId('delivery-request')
  await expect(box).toBeVisible()
  await expect(page.getByRole('link', { name: 'Modifier le besoin' })).toHaveCount(0)
  await expect(box.getByTestId('delivery-not-editable')).toContainText('préparez une nouvelle livraison')

  const human = box.getByTestId('delivery-human')
  await expect(human.getByRole('heading', { name: 'Besoin saisi par une personne' })).toBeVisible()
  await expect(human).toContainText('Mise en service du portail')
  // Les valeurs produites par Rackloom ne sont jamais rangées parmi les valeurs saisies.
  await expect(human).not.toContainText('Échéance technique')
  await expect(human).not.toContainText('rl-vitrine-portail')

  await expect(box.getByTestId('delivery-observed')).toContainText('version 1')
  await expect(box.getByTestId('delivery-observed')).toContainText('Lecture simulée')
  await expect(box.getByTestId('delivery-observed')).toContainText('Relevée le 18 décembre 2026 à 09:00:00.')
  await expect(box.getByTestId('delivery-assistant-empty')).toContainText('Aucune proposition')
  const required = box.getByTestId('delivery-required')
  await expect(required).toContainText('Calculé par Rackloom')
  await expect(required.getByTestId('delivery-carrier')).toContainText('Personne ne les a saisies')
  await expect(required.getByTestId('delivery-carrier')).toContainText('Échéance technique du dossier')
  // La décision d'approbation reste une section à part, en tête de page.
  await expect(page.getByTestId('decisions')).toBeVisible()
  await expectAccessible(page, 'T09 livraison par origine')
  await page.unrouteAll({ behavior: 'ignoreErrors' })

  const cancelled = await alice.call('POST', `/changes/${id}/cancel`, {})
  expect(cancelled.status, JSON.stringify(cancelled.body)).toBe(200)
  await alice.dispose()
})
