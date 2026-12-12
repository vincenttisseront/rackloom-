import type { Locator } from '@playwright/test'
import { expect, expectAccessible, login, logout, password, test } from './helpers'

// Menu en accordéon : ouvre le groupe s'il est replié (un seul groupe ouvert à la fois).
async function openGroup(nav: Locator, title: string) {
  const toggle = nav.getByRole('button', { name: new RegExp(`^${title}`) })
  if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')
}

// Navigation : groupes du menu par rôle, fil d'Ariane, Premiers pas, avertissements de l'accueil
// qui mènent à l'écran qui les corrige, comptes et rôles depuis la WebUI.
test('navigation : menus par rôle, premiers pas et liens de correction', async ({ page }) => {
  await login(page, 'admin')
  const nav = page.getByRole('navigation', { name: 'Navigation principale' })
  for (const group of ['Configuration', 'Accès et sécurité', 'Appliance']) {
    await expect(nav.getByText(group, { exact: true })).toBeVisible()
  }
  // Un seul groupe ouvert : la barre latérale tient dans un écran.
  await openGroup(nav, 'Configuration')
  await expect(nav.getByRole('link', { name: 'Gouvernance' })).toBeHidden()
  await expect(nav.getByRole('link', { name: 'vCenter' })).toHaveAttribute('href', '/admin/vcenter')
  await expect(nav.getByRole('link', { name: 'Assistant IA' })).toHaveAttribute('href', '/admin/assistant')

  // Accueil : la checklist et les tuiles mènent directement aux écrans de correction.
  const setup = page.getByTestId('setup-checklist')
  await expect(setup).toBeVisible()
  await expect(page.getByTestId('setup-go-vcenter')).toHaveAttribute('href', '/admin/vcenter')
  await expect(page.getByTestId('setup-go-assistant')).toHaveAttribute('href', '/admin/assistant')
  await expect(page.getByTestId('fix-inventory')).toHaveAttribute('href', /\/admin\/vcenter/)
  await expect(page.getByTestId('fix-assistant')).toHaveAttribute('href', '/admin/assistant')
  await expectAccessible(page, 'accueil avec premiers pas')

  // Fil d'Ariane cohérent avec le groupe du menu ; il ramène au hub, section du groupe.
  await openGroup(nav, 'Accès et sécurité')
  await expect(nav.getByRole('link', { name: 'vCenter' })).toBeHidden()
  await nav.getByRole('link', { name: 'Gouvernance' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Gouvernance' })).toBeVisible()
  const trail = page.getByTestId('trail')
  await expect(trail).toHaveText(/Accès et sécurité\s*›\s*Gouvernance/)
  await expect(nav.getByRole('link', { name: 'Gouvernance' })).toHaveAttribute('aria-current', 'page')
  await trail.getByRole('link', { name: 'Accès et sécurité' }).click()
  await expect(page).toHaveURL(/\/admin#acces$/)
  await expect(page.getByRole('heading', { level: 2, name: 'Accès et sécurité' })).toBeVisible()

  // Premiers pas : page dédiée.
  await openGroup(nav, 'Configuration')
  await nav.getByRole('link', { name: 'Premiers pas' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Premiers pas' })).toBeVisible()
  await expect(page.getByTestId('setup-step-utilisateurs')).toBeVisible()

  // Comptes et rôles : créer un compte puis lui attribuer un rôle dans un projet.
  await openGroup(nav, 'Accès et sécurité')
  await nav.getByRole('link', { name: 'Utilisateurs et rôles' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Utilisateurs et rôles' })).toBeVisible()
  await expectAccessible(page, 'utilisateurs et rôles')
  const email = `nav-${Date.now()}@demo.invalid`
  await page.getByTestId('user-email').fill(email)
  await page.getByTestId('user-name').fill('Navigation (test)')
  await page.getByTestId('user-password').fill('mot-de-passe-de-test-long')
  await page.getByTestId('user-create').click()
  await expect(page.getByTestId('users-notice')).toContainText(email)
  await page.getByTestId('grant-role').selectOption('operator')
  await page.getByTestId('grant-project').selectOption({ label: 'Vitrine' })
  await page.getByTestId('grant-submit').click()
  const reauth = page.getByTestId('reauth-panel')
  if (await reauth.isVisible().catch(() => false)) {
    await page.getByTestId('reauth-password').fill(password('admin'))
    await page.getByTestId('reauth-confirm').click()
  }
  await expect(page.getByTestId('users-notice')).toContainText('Opérateur')
  await expect(page.getByTestId('users-table').getByRole('row').filter({ hasText: email })).toContainText('Opérateur')
  await logout(page)

  // Un opérateur ne voit ni Configuration ni Appliance.
  await login(page, 'alice')
  await expect(nav.getByText('Configuration', { exact: true })).toHaveCount(0)
  await expect(nav.getByText('Appliance', { exact: true })).toHaveCount(0)
  await expect(nav.getByRole('link', { name: 'Accueil' })).toBeVisible()
  await expect(page.getByTestId('setup-checklist')).toHaveCount(0)
})
