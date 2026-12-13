/**
 * ADR-0024 : découverte SSH des conteneurs Docker et des pods Kubernetes.
 * La pile de test n'a aucune machine Linux joignable : on vérifie l'autorité de découverte (réauthentification),
 * le script d'installation, l'ajout d'une machine (adresse refusée puis acceptée), un passage de découverte qui
 * se termine avec un motif lisible, puis le retrait de la machine ajoutée.
 */
import { api, expect, expectAccessible, login, password, press, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS
const HOST = `machine-${Date.now().toString(36)}.e2e.invalid`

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

test('Découverte SSH : autorité, script, machine, passage lisible', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'admin')
  await page.goto('/admin/decouverte')
  await expect(page.getByRole('heading', { level: 1, name: 'Découverte des conteneurs' })).toBeVisible()
  await expect(page.getByTestId('discovery-steps')).toBeVisible()

  const create = page.getByTestId('discovery-create-ca')
  if (await create.isVisible().catch(() => false)) {
    await press(create)
    await stepUp(page, 'admin')
    await expect(page.getByTestId('discovery-notice')).toContainText('Autorité créée')
  }
  await expect(page.getByTestId('discovery-ca')).toContainText('SHA256:')
  await expectAccessible(page, 'Découverte : compte de service')

  const script = await page.evaluate(async () => {
    const r = await fetch('/api/v1/admin/discovery/setup-script', { credentials: 'include' })
    return { status: r.status, text: await r.text() }
  })
  expect(script.status).toBe(200)
  expect(script.text).toContain('rackloom-discover')
  expect(script.text).toContain('ForceCommand')
  expect(script.text).not.toMatch(/PRIVATE KEY/)

  await page.getByTestId('discovery-address').fill('127.0.0.1')
  await press(page.getByTestId('discovery-add-submit'))
  await stepUp(page, 'admin')
  await expect(page.locator('#d-address-err')).toBeVisible()

  await page.getByTestId('discovery-address').fill(HOST)
  await page.getByTestId('discovery-name').fill('Machine e2e')
  await press(page.getByTestId('discovery-add-submit'))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('discovery-notice')).toContainText('Machine ajoutée')
  const row = page.getByTestId(`discovery-target-${HOST}`)
  await expect(row).toContainText('Machine e2e')
  await expect(page.getByTestId('discovery-next')).toBeVisible()

  await press(page.getByTestId('discovery-run'))
  await expect(page.getByTestId('discovery-cycle')).toContainText(
    /Dernier passage (terminée|échec|bloquée|incertaine)/, { timeout: 120_000 })
  const view = await api(page, 'GET', '/admin/discovery')
  const target = view.body.targets.find((t: { address: string }) => t.address === HOST)
  expect(target.status).not.toBe('ok')
  expect(JSON.stringify(view.body)).not.toMatch(/PRIVATE KEY/)
  await shot(page, 'decouverte')
  await expectAccessible(page, 'Découverte après un passage')

  await press(row.getByRole('button', { name: 'Retirer' }))
  await stepUp(page, 'admin')
  await expect(page.getByTestId('discovery-notice')).toContainText('retirée')
})
