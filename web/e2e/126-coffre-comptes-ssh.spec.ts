/**
 * ADR-0025 : coffre des comptes de service SSH de la découverte.
 * La pile de test n'a aucune machine Linux joignable : on vérifie l'ajout d'un compte à mot de passe (scellé, jamais
 * réaffiché, ni dans l'écran ni dans l'API), le refus lisible d'une clé illisible, l'affectation du compte à une
 * machine, sa présence dans l'écran Secrets, puis le nettoyage (machine retirée, compte supprimé).
 */
import { api, expect, expectAccessible, login, password, press, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS
const STAMP = Date.now().toString(36)
const HOST = `coffre-${STAMP}.e2e.invalid`
const NAME = `Coffre e2e ${STAMP}`
const SECRET = `Secret-e2e-${STAMP}-ne-sort-jamais`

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

test('Coffre SSH : compte à mot de passe scellé, affecté à une machine, puis supprimé', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'admin')
  await page.goto('/admin/decouverte')
  await expect(page.getByRole('heading', { level: 1, name: 'Découverte des conteneurs' })).toBeVisible()
  await expect(page.getByTestId('discovery-account-certificat')).toContainText('Certificats Rackloom')

  // Clé illisible : refus lisible sur le champ, rien n'est enregistré.
  await page.getByTestId('account-name').fill(NAME)
  await page.getByTestId('account-username').fill('svc-e2e')
  await page.getByTestId('account-auth-key').check()
  await page.getByTestId('account-secret').fill('pas une clé')
  await press(page.getByTestId('account-submit'))
  await stepUp(page, 'admin')
  await expect(page.locator('#a-secret-err')).toContainText('clé privée')
  await expect(page.getByTestId('account-secret')).toHaveValue('')

  await page.getByTestId('account-auth-password').check()
  await page.getByTestId('account-secret').fill(SECRET)
  await expect(page.getByTestId('account-secret')).toHaveAttribute('type', 'password')
  await press(page.getByTestId('account-submit'))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('discovery-notice')).toContainText('scellé')
  const accountRow = page.getByTestId(`discovery-account-${NAME}`)
  await expect(accountRow).toContainText('svc-e2e')
  await expect(accountRow).toContainText('jamais réaffiché')
  await expect(page.getByTestId('account-secret')).toHaveValue('')
  expect(await page.content()).not.toContain(SECRET)
  const view = await api(page, 'GET', '/admin/discovery')
  expect(JSON.stringify(view.body)).not.toContain(SECRET)
  await expectAccessible(page, 'Découverte : coffre des comptes')

  // Affectation à une machine ajoutée à la main.
  await page.getByTestId('discovery-address').fill(HOST)
  await page.getByTestId('discovery-name').fill('Machine du coffre')
  await press(page.getByTestId('discovery-add-submit'))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('discovery-notice')).toContainText('Machine ajoutée')
  const select = page.getByTestId(`discovery-target-account-${HOST}`)
  await select.selectOption({ label: NAME })
  await stepUp(page, 'admin')
  await expect(page.getByTestId('discovery-notice')).toContainText('passent par ce compte')
  await expect(accountRow).toContainText('1')
  await shot(page, 'coffre-comptes-ssh')

  // Écran Secrets : le compte y figure, sans valeur.
  await page.goto('/admin/secrets')
  await expect(page.getByText('Compte SSH de découverte').first()).toBeVisible()
  await expect(page.getByText(NAME).first()).toBeVisible()
  expect(await page.content()).not.toContain(SECRET)

  // Nettoyage : la machine reprend le compte par défaut et sort de la liste, puis le compte est supprimé.
  await page.goto('/admin/decouverte')
  await page.getByTestId(`discovery-target-account-${HOST}`).selectOption('')
  await stepUp(page, 'admin')
  await expect(page.getByTestId('discovery-notice')).toContainText('compte par défaut')
  await press(page.getByTestId(`discovery-target-${HOST}`).getByRole('button', { name: 'Retirer' }))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('discovery-notice')).toContainText('retirée')
  if (await accountRow.getByText('par défaut', { exact: true }).isVisible().catch(() => false)) {
    await press(page.getByTestId('discovery-default-Certificats Rackloom'))
    await stepUp(page, 'admin')
    await expect(page.getByTestId('discovery-notice')).toContainText('compte par défaut')
  }
  await press(page.getByTestId(`discovery-account-remove-${NAME}`))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('discovery-notice')).toContainText('supprimé')
  await expect(accountRow).toHaveCount(0)
})
