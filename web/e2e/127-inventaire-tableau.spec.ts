/**
 * Inventaire et tableau de bord refaits : l'administrateur parcourt ce que la dernière collecte a vu (inventaire
 * SIMULÉ, vsphere-fake) ; capacité des clusters, stockage, machines filtrables, réseaux. Le tableau de bord lui
 * montre la plateforme ; l'opératrice y lit ce qui est à traiter, le flux des demandes et l'activité sur 14 jours.
 */
import { expect, expectAccessible, login, logout, press, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

test('Inventaire parcouru par l’administrateur', async ({ page }) => {
  test.setTimeout(120_000)
  await login(page, 'admin')
  await page.goto('/admin/inventaire')
  await expect(page.getByTestId('inv-freshness')).toContainText('éléments')
  await expect(page.getByTestId('inv-counts')).toContainText('Clusters')
  await expect(page.getByText('cl-dev-a').first()).toBeVisible()
  await shot(page, '01-inventaire-vue-ensemble')
  await expectAccessible(page, 'inventaire, vue d’ensemble')

  await press(page.getByTestId('tab-machines'))
  await expect(page).toHaveURL(/onglet=machines/)
  await expect(page.getByTestId('inv-vms')).toContainText('orphan-web-legacy')
  await page.getByTestId('inv-search').fill('external')
  await expect(page.getByTestId('inv-vm-count')).toContainText('1 machine(s)')
  await expect(page.getByTestId('inv-vms')).toContainText('Autre outil')
  await page.getByTestId('inv-search').fill('')
  await page.getByTestId('inv-power-poweredOff').check({ force: true })
  await expect(page.getByTestId('inv-vm-vm-9001')).toHaveCount(0)
  await page.getByTestId('inv-power-all').check({ force: true })
  await shot(page, '02-inventaire-machines')
  await expectAccessible(page, 'inventaire, machines')

  for (const t of ['calcul', 'stockage', 'reseaux', 'modeles']) {
    await press(page.getByTestId(`tab-${t}`))
    await expect(page.locator(`#panel-${t}`)).toBeVisible()
    await expectAccessible(page, `inventaire, ${t}`)
  }
  await expect(page.getByTestId('inv-networks')).toHaveCount(0)

  await page.goto('/tableau-de-bord')
  await expect(page.getByTestId('db-platform')).toContainText('Clusters')
  await expect(page.getByTestId('db-empty')).toBeVisible()
  await press(page.getByTestId('db-open-inventory'))
  await expect(page).toHaveURL(/\/admin\/inventaire/)
  await logout(page)

  await login(page, 'alice')
  await page.goto('/tableau-de-bord')
  await expect(page.getByTestId('db-summary')).toBeVisible()
  await expect(page.getByTestId('db-activity')).toBeVisible()
  await expect(page.getByTestId('db-platform')).toHaveCount(0)
  await shot(page, '03-tableau-de-bord')
  await expectAccessible(page, 'tableau de bord refait')
  const r = await page.request.get('/api/v1/admin/inventory')
  expect(r.status()).toBe(403)
})
