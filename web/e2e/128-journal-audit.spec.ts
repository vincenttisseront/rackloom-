import { expect, expectAccessible, login, logout, press, test } from './helpers'

// T14 : journal d'audit filtrable, périmètre explicite, noms et libellés en clair.
test('T14 — journal d’audit : périmètre, filtres et détail', async ({ page }) => {
  test.setTimeout(120_000)
  await login(page, 'admin')
  await page.goto('/audit')
  await expect(page.getByTestId('audit-scope')).toContainText('Entrées de la plateforme uniquement')
  await logout(page)

  await login(page, 'david')
  await page.goto('/audit')
  await expect(page.getByTestId('audit-scope')).toContainText('Tout le journal')
  await expect(page.getByTestId('audit-chain')).toHaveClass(/ok/)
  // Aucune colonne ne montre un identifiant tronqué ou un code à la place d'un nom.
  await expect(page.getByTestId('audit-table')).toContainText('David (auditeur)')
  await expect(page.getByTestId('audit-table')).not.toContainText('auth.login')

  await page.getByTestId('af-action').selectOption({ label: 'Connexion' })
  await press(page.getByTestId('af-apply'))
  await expect(page).toHaveURL(/action=auth\.login/)
  await expect(page.getByTestId('audit-summary')).toContainText('action : Connexion')
  const labels = await page.getByTestId('audit-action').allTextContents()
  expect(labels.length).toBeGreaterThan(0)
  expect(new Set(labels.map(l => l.trim()))).toEqual(new Set(['Connexion']))

  const first = page.locator('[data-testid^="audit-open-"]').first()
  await press(first)
  await expect(page.locator('dl.kv').first()).toContainText('Code de l’action')
  await expect(page.locator('dl.kv').first()).toContainText('auth.login')

  await page.getByTestId('af-until').fill('2000-01-01')
  await press(page.getByTestId('af-apply'))
  await expect(page.getByTestId('audit-empty')).toContainText('Aucune entrée ne correspond')
  await press(page.getByTestId('af-reset'))
  await expect(page.getByTestId('audit-table')).toBeVisible()
  await expectAccessible(page, 'journal d’audit (David)')
})
