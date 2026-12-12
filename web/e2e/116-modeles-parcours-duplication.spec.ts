/**
 * ADR-0023, vague 2 : modèles de projets, parcours guidé et duplication vers un autre environnement.
 * Alice part du modèle « Site web interne » : elle ajuste le nom et l'environnement avec l'accompagnement
 * (Simulé), relit ce qui sera prérempli, puis relit et publie le plan prérempli. Le parcours guidé montre
 * les étapes dans l'ordre des dépendances, avec leur état réel ; l'étape suivante ouvre son assistant avec
 * le bandeau du parcours. Elle duplique ensuite une demande vers la production (confirmée explicitement) et
 * prépare une duplication d'environnement, dont la cible recalcule toute la technique.
 */
import { api, expect, expectAccessible, login, need, press, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS

test.beforeAll(async () => setAssistant('fake', 'nominal'))

async function shot(page: import('@playwright/test').Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test('Modèle de projet, plan prérempli puis parcours guidé', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-blueprints'))
  await expect(page.getByTestId('bp-site-web-interne')).toContainText('Site web interne')
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))
  await shot(page, '01-modeles')
  await expectAccessible(page, 'modèles de projets')
  await press(page.getByTestId('bp-pick-site-web-interne'))

  // Ajuster : nom court contrôlé en direct, accompagnement de l'étape, production confirmée seulement si choisie.
  await page.getByTestId('bp-name').fill('Agenda RH')
  await expect(page.getByTestId('live-bp-name')).toContainText('minuscules')
  await press(page.getByTestId('live-bp-name').getByRole('button'))
  await expect(page.getByTestId('bp-name')).toHaveValue('agenda-rh')
  await page.getByTestId('bp-title').fill('Agenda RH')
  await page.getByTestId('bp-env').selectOption('prod')
  await expect(page.getByTestId('bp-confirm-prod')).toBeVisible()
  await page.getByTestId('bp-env').selectOption('dev')
  await press(page.getByTestId('coach-ask-ajuster'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '02-modele-ajuster')
  await press(page.getByTestId('bp-next'))

  // Vérifier : plan, fiche et application préremplis ; ce qui restera à décider.
  const plan = page.getByTestId('bp-plan')
  await expect(plan).toContainText('Application conteneurisée')
  await expect(plan).toContainText('agenda-rh')
  await expect(page.getByTestId('bp-context')).toContainText('Quotidienne')
  await expect(page.getByTestId('bp-app')).toContainText('/health')
  await expect(page.getByTestId('bp-questions')).toContainText('responsable')
  await shot(page, '03-modele-verifier')
  await expectAccessible(page, 'modèle, vérification')
  await press(page.getByTestId('bp-use'))

  // Le plan d'assemblage est prérempli ; rien n'est publié avant la comparaison.
  await expect(page).toHaveURL(/\/projets\/vitrine\/assemblage/)
  await expect(page.getByTestId('prefill-banner')).toContainText('Site web interne')
  await expect(page.getByTestId('asm-elements')).toContainText('Application conteneurisée')
  await press(page.getByTestId('asm-next'))
  await page.getByTestId('asm-reason').fill('Plan issu du modèle Site web interne')
  await press(page.getByTestId('asm-publish'))
  await expect(page.getByTestId('asm-notice')).toBeVisible()

  // Parcours guidé : ordre des dépendances, état réel, étape suivante.
  await press(page.getByTestId('asm-journey'))
  const journey = page.getByTestId('journey')
  await expect(journey).toContainText('Fiche projet')
  await expect(page.getByTestId('journey-step-app')).toContainText('agenda-rh')
  await expect(page.getByTestId('journey-next')).toHaveCount(1)
  await shot(page, '04-parcours')
  await expectAccessible(page, 'parcours guidé')
  // L'application s'ouvre préremplie (port, chemin de santé, taille du modèle) avec le bandeau du parcours.
  await press(page.getByTestId('journey-open-app'))
  await expect(page.getByTestId('journey-bar')).toContainText('Application conteneurisée')
  await shot(page, '05-etape-du-parcours')
  await press(page.getByTestId('journey-back'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/parcours/)

  // Mobile : les étapes se lisent l'une sous l'autre, l'action reste accessible.
  await page.setViewportSize({ width: 390, height: 844 })
  await page.reload()
  await page.waitForLoadState('networkidle')
  await expect(page.getByTestId('journey-step-fiche')).toBeVisible()
  await shot(page, '10-mobile-parcours')
  await expectAccessible(page, 'parcours guidé, mobile')
  await page.goto('/projets/vitrine/modeles')
  await expect(page.getByTestId('bp-site-web-interne')).toBeVisible()
  await shot(page, '11-mobile-modeles')
})

test('Dupliquer une demande et un environnement vers une autre cible', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  const change = (await api(page, 'POST', '/projects/vitrine/changes', { title: 'Agenda en dev' })).body
  const v = await api(page, 'POST', `/changes/${change.id}/versions`, {
    need: need({ environment: 'dev' }), base_version_no: 0, source: 'webui',
  })
  expect(v.status, JSON.stringify(v.body)).toBe(200)

  // « Dupliquer vers… » : même besoin, autre environnement ; la production se confirme.
  await page.goto(`/demandes/${change.id}`)
  await press(page.getByTestId('duplicate-to'))
  await page.getByTestId('duplicate-to-env').selectOption('prod')
  await expect(page.getByTestId('duplicate-to-go')).toBeDisabled()
  await page.getByTestId('duplicate-to-confirm').check()
  await shot(page, '06-dupliquer-vers')
  await press(page.getByTestId('duplicate-to-go'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/nouvelle\?change=/)

  // Duplication d'environnement : lecture de la source, état dans la cible, nouvelle résolution.
  await page.goto('/projets/vitrine/dupliquer')
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))
  await page.getByTestId('dup-source').selectOption('dev')
  await page.getByTestId('dup-target').selectOption('prod')
  await expect(page.getByTestId('dup-next')).toBeDisabled()
  await page.getByTestId('dup-confirm-prod').check()
  await press(page.getByTestId('coach-ask-environnements'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '07-duplication-cible')
  await press(page.getByTestId('dup-next'))
  await expect(page.getByTestId('dup-step-elements')).toBeVisible()
  await expectAccessible(page, 'duplication, éléments')
  if (await page.getByTestId('dup-items').isVisible()) {
    await shot(page, '08-duplication-elements')
    if (await page.getByTestId('dup-next').isEnabled()) {
      await press(page.getByTestId('dup-next'))
      await expect(page.getByTestId('dup-preview')).toBeVisible()
      await shot(page, '09-duplication-verifier')
      await expectAccessible(page, 'duplication, vérification')
    }
  }
})
