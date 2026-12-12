/**
 * ADR-0023, vague 1 : accompagnement IA de chaque étape, brouillons repris sur un autre appareil et
 * validation en direct. Alice commence une application : la référence d'image sans empreinte est signalée
 * pendant la saisie, l'assistant (fictif, « Simulé ») propose un chemin de santé et une taille qu'elle
 * applique ou écarte, et chaque décision est consignée. Elle quitte l'assistant ; sur un autre navigateur,
 * le brouillon lui est proposé et la reprend à la même étape. Un conseil glissant une valeur technique
 * est refusé en entier par le serveur.
 */
import { expect, test } from '@playwright/test'
import { expectAccessible, login, logout, press, setAssistant, typeInto } from './helpers'

const DIGEST = 'b'.repeat(64)
const SHOTS = process.env.RACKLOOM_SHOTS

async function shot(page: import('@playwright/test').Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test('Accompagnement des étapes, validation en direct et brouillon repris', async ({ page, browser }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine/applications/nouvelle')
  await expect(page.getByTestId('step-coach')).toBeVisible()
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))

  // Validation en direct : nom corrigé, image non épinglée signalée avant la dernière étape.
  await typeInto(page.getByTestId('app-slug'), 'Agenda RH')
  await expect(page.getByTestId('live-slug')).toContainText('minuscules')
  await press(page.getByTestId('live-slug').getByRole('button'))
  await expect(page.getByTestId('app-slug')).toHaveValue('agenda-rh')
  await typeInto(page.getByTestId('app-title'), 'Agenda RH')
  await typeInto(page.getByTestId('app-image'), 'registry.demo.invalid/rh/nginx:1.27')
  await expect(page.getByTestId('live-image')).toContainText('empreinte')
  await shot(page, '01-validation-en-direct')
  await page.getByTestId('app-image').fill(`registry.demo.invalid/rh/nginx:1.27@sha256:${DIGEST}`)
  await expect(page.getByTestId('live-image')).toHaveCount(0)

  // Accompagnement de l'étape « Service » : suggestions revalidées, appliquées ou écartées.
  await press(page.getByTestId('app-next'))
  await page.getByTestId('app-health').fill('')
  await press(page.getByTestId('coach-ask-service'))
  const turn = page.getByTestId('coach-turn')
  await expect(turn).toContainText('Conseil consigné')
  await expect(page.getByTestId('step-coach')).toContainText('Simulé')
  await expect(page.getByTestId('coach-suggestion-health_path')).toContainText('Chemin de santé')
  await expect(page.getByTestId('coach-suggestion-health_path')).toContainText('/health')
  await shot(page, '02-accompagnement-etape-service')
  await press(page.getByTestId('coach-apply-health_path'))
  await expect(page.getByTestId('app-health')).toHaveValue('/health')
  await expect(page.getByTestId('coach-suggestion-health_path')).toContainText('Appliquée')
  await expectAccessible(page, 'accompagnement de l’étape')

  // Brouillon enregistré automatiquement, puis repris dans un autre navigateur (autre appareil).
  await expect(page.getByTestId('draft-saved')).toBeVisible({ timeout: 10_000 })
  const other = await browser.newContext({ baseURL: page.url().replace(/\/projets.*/, '') })
  const page2 = await other.newPage()
  await login(page2, 'alice')
  await page2.goto('/')
  await expect(page2.getByTestId('drafts-card')).toContainText('Définition d’application')
  await shot(page2, '03-accueil-brouillons')
  await page2.goto('/projets/vitrine/applications/nouvelle')
  await expect(page2.getByTestId('draft-banner')).toContainText('Service')
  await shot(page2, '04-reprise-brouillon')
  await press(page2.getByTestId('draft-resume'))
  await expect(page2.getByTestId('app-health')).toHaveValue('/health')
  await expect(page2.getByTestId('app-port')).toBeVisible()
  await other.close()

  // Un conseil qui glisse une valeur technique est refusé en entier et rien n'est retenu.
  await setAssistant('fake', 'asks_vlan')
  await page.goto('/projets/vitrine/cadrage')
  await page.getByTestId('field-purpose').fill('Agenda des équipes RH, utilisé chaque jour par 200 personnes')
  await press(page.getByTestId('coach-ask-projet'))
  await expect(page.getByTestId('coach-notice')).toContainText('refusé par le serveur')
  await shot(page, '05-conseil-refuse')
  await setAssistant('fake', 'nominal')

  await page.goto('/projets/vitrine/cadrage')
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-resume'))
  await page.getByTestId('field-purpose').fill('API des congés pour les équipes RH, avec une base postgres')
  // La fiche peut déjà être publiée par un parcours précédent : on repart d'un type et de dépendances vides.
  await page.getByTestId('field-app_kind').selectOption('')
  for (const box of await page.getByTestId('field-dependencies').getByRole('checkbox').all()) await box.uncheck()
  await press(page.getByTestId('coach-ask-projet'))
  await expect(page.getByTestId('coach-suggestion-app_kind')).toContainText('api')
  await expect(page.getByTestId('coach-suggestion-dependencies')).toContainText('postgresql')
  await shot(page, '06-cadrage-suggestions')
  await expectAccessible(page, 'accompagnement du cadrage')

  // L'administrateur relit la suite d'accompagnement en vigueur.
  await logout(page)
  await login(page, 'admin')
  await page.goto('/admin/suites')
  // Une version par vague du programme : la première reste chargée et consultable.
  await page.getByRole('row', { name: /accompagnement-etapes 1\.0\.0/ }).getByRole('button', { name: 'Voir' }).click()
  await expect(page.getByTestId('suite-coach-steps')).toContainText('app/service')
  await shot(page, '07-suite-accompagnement')

  // Sur téléphone, l'accompagnement passe sous les champs de l'étape.
  await logout(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'alice')
  await page.goto('/projets/vitrine/applications/nouvelle')
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))
  await press(page.getByTestId('coach-ask-image'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await expectAccessible(page, 'accompagnement sur téléphone')
  await shot(page, '08-mobile-accompagnement')
})
