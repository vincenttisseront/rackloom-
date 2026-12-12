/**
 * ADR-0023, vague 6a : recherche globale ⌘K et notifications Teams, Slack, e-mail.
 * Alice ouvre la recherche au clavier, trouve sa demande, une page du menu, puis confie une phrase à
 * l'assistant « phrase → parcours » (brouillon seulement). L'administrateur crée un canal Teams simulé,
 * scelle l'adresse du webhook (réauthentification), envoie un essai ; Alice diffuse les demandes à approuver
 * et les échecs du projet vers ce canal, puis règle ses e-mails (non disponibles sans canal e-mail).
 * La spec désactive à la fin les canaux qu'elle a créés.
 */
import { expect, expectAccessible, login, logout, password, press, session, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS
const STAMP = Date.now().toString(36)

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test.beforeAll(async () => setAssistant('fake', 'nominal'))

test('Recherche ⌘K et notifications', async ({ page }) => {
  test.setTimeout(180_000)
  const alice = await session('alice')
  const title = `Recherche e2e ${STAMP} portail`
  expect((await alice.call('POST', '/projects/vitrine/changes', { title })).status).toBe(200)
  await alice.dispose()

  await login(page, 'alice')
  await page.goto('/')
  await expect(page.getByTestId('open-palette')).toBeAttached()
  await page.keyboard.press('Control+k')
  const input = page.getByTestId('palette-input')
  await expect(input).toBeFocused()
  await input.fill(`e2e ${STAMP}`)
  const change = page.getByRole('option', { name: new RegExp(`Recherche e2e ${STAMP}`) })
  await expect(change).toBeVisible()
  await shot(page, '01-recherche')
  await expectAccessible(page, 'recherche')
  await input.press('ArrowDown')
  await input.press('Enter')
  await expect(page).toHaveURL(/\/demandes\//)

  await press(page.getByTestId('open-palette'))
  await page.getByTestId('palette-input').fill('délais')
  await page.getByRole('option', { name: /Délais/ }).first().click()
  await expect(page).toHaveURL(/\/delais/)

  await press(page.getByTestId('open-palette'))
  await page.getByTestId('palette-input').fill('une base postgres pour la recette')
  await page.getByTestId('palette-item-compose:vitrine').click()
  await expect(page).toHaveURL(/\/projets\/vitrine\/assemblage/)
  await expect(page.locator('#asm-sentence')).toHaveValue('une base postgres pour la recette')
  await logout(page)

  // Administrateur : canal Teams simulé, secret scellé, essai.
  await login(page, 'admin')
  await page.goto('/admin/notifications')
  await page.getByTestId('ch-title').fill(`Exploitation ${STAMP}`)
  await press(page.getByTestId('ch-create'))
  await expect(page.getByTestId('ch-notice')).toContainText('créé (simulé)')
  await page.getByTestId('ch-secret').fill('https://hooks.example.invalid/workflows/e2e')
  await press(page.getByTestId('ch-secret-save'))
  const dialog = page.getByTestId('step-up-dialog')
  if (await dialog.isVisible().catch(() => false)) {
    await dialog.getByLabel('Mot de passe').fill(password('admin'))
    await press(dialog.getByTestId('step-up-confirm'))
  }
  await expect(page.getByTestId('ch-notice')).toContainText('destination approuvée : hooks.example.invalid')
  await expect(page.locator('body')).not.toContainText('/workflows/e2e')
  await press(page.getByTestId('ch-test'))
  await expect(page.getByTestId('ch-notice')).toContainText('simulé')
  await press(page.getByTestId('coach-ask-reglages'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '02-canaux')
  await expectAccessible(page, 'canaux de notification')
  await logout(page)

  // Alice : diffusion du projet et e-mails personnels.
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-notifications'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/notifications/)
  await page.getByTestId('diff-channel').selectOption({ label: `Exploitation ${STAMP} (Microsoft Teams, simulé)` })
  await press(page.getByTestId('diff-add'))
  await expect(page.getByTestId('diff-notice')).toContainText(`Exploitation ${STAMP}`)
  await expect(page.getByTestId('diff-routes')).toContainText('Demandes à approuver')
  await press(page.getByTestId('coach-ask-regles'))
  await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
  await shot(page, '03-diffusion')
  await expectAccessible(page, 'diffusion du projet')

  await press(page.getByTestId('my-notifications'))
  await expect(page).toHaveURL(/\/mes-notifications/)
  await expect(page.getByTestId('mynotif-email')).toBeVisible()
  await shot(page, '04-mes-notifications')
  await expectAccessible(page, 'mes notifications')

  // Nettoyage : règle retirée, canal désactivé.
  await page.goto('/projets/vitrine/notifications')
  await page.getByTestId('diff-routes').getByRole('button', { name: 'Retirer' }).last().click()
  await expect(page.getByTestId('diff-notice')).toContainText('retirée')
  await logout(page)
  await login(page, 'admin')
  await page.goto('/admin/notifications')
  const row = page.locator('tr', { hasText: `Exploitation ${STAMP}` })
  await row.getByRole('button', { name: 'Désactiver' }).click()
  await expect(page.getByTestId('ch-notice')).toContainText('désactivé')
})

test('Recherche sur mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'alice')
  await page.goto('/')
  await press(page.getByTestId('open-palette-mobile'))
  await expect(page.getByTestId('palette-input')).toBeFocused()
  await page.getByTestId('palette-input').fill('vitrine')
  await expect(page.getByRole('option', { name: /Vitrine/ }).first()).toBeVisible()
  await shot(page, '05-mobile-recherche')
  await expectAccessible(page, 'recherche, mobile')
})
