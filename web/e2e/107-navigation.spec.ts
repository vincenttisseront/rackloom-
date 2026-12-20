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
  // T05 : disponibilité en six niveaux et limite « aucune VM réelle » visibles dès l'accueil.
  const readiness = page.getByTestId('readiness')
  await expect(readiness).toBeVisible()
  for (const id of ['installed', 'integrations', 'project', 'project_ready', 'real_resources', 'limits']) {
    await expect(page.getByTestId(`readiness-${id}`)).toBeVisible()
  }
  await expect(page.getByTestId('readiness-real_resources')).toContainText('Simulé')
  await expect(page.getByTestId('known-limits')).toContainText('aucune machine virtuelle réelle')
  await expect(page.getByText('L’appliance est prête')).toHaveCount(0)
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
  // Le jeu de démo a des projets : l'étape « Créer un premier projet » est faite, sans lien inventé.
  await expect(page.getByTestId('setup-step-projet')).toContainText('Créer un premier projet')
  await expect(page.getByTestId('setup-step-projet')).toContainText('Fait')
  await expect(page.getByTestId('setup-go-projet')).toHaveCount(0)
  await expect(page.getByTestId('limit-vm_creation')).toContainText('Aucune machine virtuelle réelle')
  await expect(page.getByTestId('setup-summary')).not.toContainText('L’appliance est prête')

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

// T05 : appliance sans projet. Les réponses du serveur sont remplacées dans le navigateur pour figurer une
// appliance neuve (le jeu de démo a des projets) : seul l'affichage est vérifié ici, les règles le sont
// côté serveur (tests unitaires et d'intégration T05).
test('accueil sans projet : ce qui manque, pourquoi, quelle action, qui', async ({ page }) => {
  await page.route('**/api/v1/projects', route => route.fulfill({ json: [] }))
  await page.route('**/api/v1/platform/readiness', async (route) => {
    const body = await (await route.fetch()).json()
    await route.fulfill({ json: { ...body, projects_exist: false } })
  })
  await login(page, 'alice')
  const empty = page.getByTestId('no-project')
  await expect(empty).toContainText('Aucun projet n’existe encore sur l’appliance')
  await expect(empty).toContainText('personne ne peut demander')
  await expect(empty).toContainText('créer un premier projet')
  await expect(empty).toContainText('Administrateur de plateforme')
  // T11 : la création de projet existe ; seul un administrateur de plateforme voit le bouton.
  await expect(empty).not.toContainText('Non disponible')
  await expect(empty).toContainText('Contactez un administrateur de plateforme')
  await expect(page.getByTestId('create-first-project')).toHaveCount(0)
  await expect(page.getByTestId('known-limits')).toBeVisible()
  await expectAccessible(page, 'accueil sans projet')
})
