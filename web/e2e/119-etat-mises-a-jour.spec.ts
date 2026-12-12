/**
 * ADR-0023, vague 4b : état des serveurs et des conteneurs d'infrastructure, dérive continue, mises à jour.
 * Alice ouvre « État et mises à jour » depuis le projet : serveurs, conteneurs d'infrastructure des hôtes
 * d'applications (Docker, Traefik), applications livrées. L'accompagnement (Simulé) explique la lecture.
 * Elle règle la vérification continue, lance une vérification (rien n'est corrigé), puis, s'il existe un hôte
 * ou une application, passe une mise à jour en automatique et revient en manuel. Bruno (approbateur) lit
 * l'état sans pouvoir agir. Tout réglage est remis à son état initial en fin de parcours.
 */
import { expect, expectAccessible, login, logout, press, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test.beforeAll(async () => setAssistant('fake', 'nominal'))

test('État du parc, vérification continue et mode des mises à jour', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-fleet'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/etat/)
  await expect(page.getByTestId('fleet-summary')).toBeVisible()
  await expect(page.getByTestId('fleet-servers')).toBeVisible()
  await expect(page.getByTestId('fleet-infra')).toContainText(/Traefik|Aucun hôte d’applications/)
  await expect(page.getByTestId('fleet-apps')).toBeVisible()
  await press(page.getByTestId('coach-ask-lecture'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '01-etat-du-parc')
  await expectAccessible(page, 'état et mises à jour')

  // Vérification continue : réglée avec un motif, puis désactivée en fin de parcours.
  await page.getByTestId('fleet-interval').selectOption('360')
  await page.getByTestId('fleet-checks-reason').fill('Repérer les modifications faites hors Rackloom')
  await press(page.getByTestId('fleet-checks-save'))
  await expect(page.getByTestId('fleet-notice')).toContainText('toutes les 6 heures')
  await press(page.getByTestId('fleet-check-now'))
  await expect(page.getByTestId('fleet-notice')).toContainText('Rien n\'est corrigé')

  // Hôte d'applications : lecture des conteneurs et passage en automatique (s'il y en a un).
  const host = page.locator('[data-testid^="fleet-host-"]').first()
  if (await host.count()) {
    const id = (await host.getAttribute('data-testid'))!.replace('fleet-host-', '')
    await expect(page.getByTestId(`fleet-comp-${id}-traefik`)).toContainText('traefik')
    await press(page.getByTestId(`fleet-mode-${id}`))
    await expect(page.getByTestId('fleet-action')).toContainText('L’approbation reste humaine')
    await page.getByTestId('fleet-action-reason').fill('Suivre les correctifs du socle')
    await press(page.getByTestId('coach-ask-action'))
    await expect(page.getByTestId('fleet-action').getByTestId('coach-turn')).toContainText('Conseil consigné')
    await shot(page, '02-socle-automatique')
    await press(page.getByTestId('fleet-action-confirm'))
    await expect(page.getByTestId(`fleet-policy-${id}`)).toContainText('automatiques')
    await page.getByTestId(`fleet-host-${id}`).scrollIntoViewIfNeeded()
    if (SHOTS) await page.getByTestId(`fleet-host-${id}`).screenshot({ path: `${SHOTS}/03-hote-traefik.png` })
    await press(page.getByTestId(`fleet-mode-${id}`))
    await page.getByTestId('fleet-action-reason').fill('Retour au mode manuel')
    await press(page.getByTestId('fleet-action-confirm'))
    await expect(page.getByTestId(`fleet-policy-${id}`)).toContainText('manuelles')
  }

  // Application livrée : mise à jour proposée (si une version plus récente est publiée).
  const update = page.locator('[data-testid^="fleet-app-update-"]').first()
  if (await update.count()) {
    await press(update)
    await expect(page.getByTestId('fleet-action')).toContainText('Rien ne s’exécute avant l’approbation')
    await page.getByTestId('fleet-action-reason').fill('Passer en mode maintenance')
    await shot(page, '04-application-mise-a-jour')
    await press(page.getByTestId('fleet-action-confirm'))
    await expect(page.getByTestId('fleet-notice')).toContainText('ouverte')
  }

  await page.getByTestId('fleet-interval').selectOption('0')
  await page.getByTestId('fleet-checks-reason').fill('Fin du parcours de test')
  await press(page.getByTestId('fleet-checks-save'))
  await expect(page.getByTestId('fleet-notice')).toContainText('désactivée')

  // Bruno (approbateur) lit l'état, sans action possible.
  await logout(page)
  await login(page, 'bruno')
  await page.goto('/projets/vitrine/etat')
  await expect(page.getByTestId('fleet-servers')).toBeVisible()
  await expect(page.getByTestId('fleet-check-now')).toHaveCount(0)
  await expect(page.locator('[data-testid^="fleet-mode-"]')).toHaveCount(0)
})

test('État et mises à jour sur mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'alice')
  await page.goto('/projets/vitrine/etat')
  await expect(page.getByTestId('fleet-summary')).toBeVisible()
  await shot(page, '05-mobile-etat')
  await expectAccessible(page, 'état et mises à jour, mobile')
})
