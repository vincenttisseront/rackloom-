/**
 * ADR-0023, vague 6b : rotation guidée des secrets.
 * L'administrateur renouvelle l'adresse d'un canal Teams simulé qu'il vient de créer : nouvelle valeur scellée
 * (réauthentification), bascule, essai, puis retour à l'ancienne valeur ; aucune valeur n'est affichée.
 * Alice ouvre les secrets du projet : âge, valeur en service par environnement ; si un secret est
 * renouvelable, elle scelle une nouvelle version et ouvre les demandes de livraison (approuvées comme les autres).
 * La spec désactive à la fin le canal qu'elle a créé.
 */
import { expect, expectAccessible, login, logout, password, press, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS
const STAMP = Date.now().toString(36)

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

async function stepUp(page: import('@playwright/test').Page, who: string) {
  const dialog = page.getByTestId('step-up-dialog')
  if (await dialog.isVisible().catch(() => false)) {
    await dialog.getByLabel('Mot de passe').fill(password(who))
    await press(dialog.getByTestId('step-up-confirm'))
  }
}

test.beforeAll(async () => setAssistant('fake', 'nominal'))

test('Rotation guidée des secrets', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'admin')
  await page.goto('/admin/notifications')
  await page.getByTestId('ch-title').fill(`Astreinte ${STAMP}`)
  await press(page.getByTestId('ch-create'))
  await expect(page.getByTestId('ch-notice')).toContainText('créé (simulé)')
  await page.getByTestId('ch-secret').fill('https://hooks.example.invalid/workflows/ancienne')
  await press(page.getByTestId('ch-secret-save'))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('ch-notice')).toContainText('destination approuvée')

  await page.goto('/admin/secrets')
  await expect(page.getByTestId('sec-summary')).toBeVisible()
  const row = page.locator('tr', { hasText: `Astreinte ${STAMP}` })
  await expect(row).toContainText('Adresse du webhook')
  await row.getByRole('button', { name: 'Renouveler' }).click()
  await page.getByTestId('sec-value').fill('https://relais.example.invalid/workflows/nouvelle')
  await press(page.getByTestId('sec-propose'))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('sec-notice')).toContainText('Nouvelle valeur scellée')
  await expect(page.getByTestId('sec-rotation')).toContainText('relais.example.invalid')
  await press(page.getByTestId('sec-cutover'))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('sec-notice')).toContainText('Bascule faite')
  await press(page.getByTestId('sec-verify'))
  await expect(page.getByTestId('sec-notice')).toContainText('simulé')
  await press(page.getByTestId('coach-ask-bascule'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await expect(page.locator('body')).not.toContainText('/workflows/')
  await shot(page, '01-secrets-plateforme')
  await expectAccessible(page, 'secrets de la plateforme')
  await press(page.getByTestId('sec-revert'))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('sec-notice')).toContainText('Retour à l’ancienne valeur')
  await logout(page)

  // Alice : secrets du projet.
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-secrets'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/secrets/)
  await expect(page.getByTestId('psec-summary')).toBeVisible()
  const renew = page.getByTestId('psec-list').getByRole('button', { name: 'Renouveler' }).first()
  if (await renew.isVisible().catch(() => false)) {
    await shot(page, '02-secrets-projet')
    await renew.click()
    await page.getByTestId('psec-value').fill('nouvelle-valeur-e2e')
    await page.getByTestId('psec-reason').fill('Échéance trimestrielle')
    await press(page.getByTestId('psec-rotate'))
    await stepUp(page, 'alice')
    await expect(page.getByTestId('psec-notice')).toContainText('Nouvelle valeur scellée')
    await expect(page.getByTestId('psec-places')).toContainText('ancienne valeur en service')
    await press(page.getByTestId('psec-rollout'))
    await expect(page.getByTestId('psec-opened')).toBeVisible()
    await press(page.getByTestId('coach-ask-livraison'))
    await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
    await shot(page, '03-livraison-nouvelle-valeur')
  } else {
    await expect(page.getByTestId('psec-list')).toBeVisible()
  }
  await expectAccessible(page, 'secrets du projet')
  await logout(page)

  // Nettoyage : canal désactivé.
  await login(page, 'admin')
  await page.goto('/admin/notifications')
  await page.locator('tr', { hasText: `Astreinte ${STAMP}` }).getByRole('button', { name: 'Désactiver' }).click()
  await expect(page.getByTestId('ch-notice')).toContainText('désactivé')
})

test('Secrets du projet sur mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'alice')
  await page.goto('/projets/vitrine/secrets')
  await expect(page.getByTestId('psec-summary')).toBeVisible()
  await shot(page, '04-mobile-secrets')
  await expectAccessible(page, 'secrets du projet, mobile')
})
