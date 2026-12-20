/**
 * T13 : l'administrateur choisit dans l'inventaire relevé (SIMULÉ, vsphere-fake) les ressources qu'un environnement
 * peut utiliser : relevé signalé tel quel, cases à cocher, comparaison avec l'instantané, ressources manquantes
 * signalées, motif, version publiée. « Inventaire requis » (aucun relevé) est couvert par test_t13_ressources.py.
 */
import { api, expect, expectAccessible, login, password, press, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

function letters(n: number): string {
  const a = 'abcdefghijklmnopqrstuvwxyz'
  return Array.from({ length: n }, () => a[Math.floor(Math.random() * a.length)]).join('')
}

test('Ressources autorisées choisies dans l’inventaire', async ({ page }) => {
  test.setTimeout(120_000)
  const code = letters(5)
  const slug = `res-${code}`
  await login(page, 'admin')
  const user = await api(page, 'POST', '/users', { email: `res-${code}@demo.invalid`, display_name: `Ressources ${code}`, password: password('admin') })
  expect(user.status).toBe(200)
  const made = await api(page, 'POST', '/admin/projects', {
    declaration: { name: `Res ${code}`, code, referent: user.body.id, environments: [{ name: 'Recette', kind: 'dev', production: false }] },
    reason: 'Projet de test des ressources',
    expected_version: 0,
  })
  expect(made.status, JSON.stringify(made.body)).toBe(200)

  await page.goto('/admin/projets')
  await press(page.getByTestId(`project-resources-${slug}`))
  const panel = page.getByTestId('project-resources')
  await expect(panel.getByTestId('resources-inventory')).toContainText('Inventaire simulé')
  await expect(panel.getByTestId('resources-kind-network')).toContainText('(0 autorisé(s))')
  await page.getByTestId('resource-service_template-ubuntu-web').check()
  await page.getByTestId('resource-image-vm-500').check()
  await page.getByTestId('resource-cluster-domain-c10').check()
  await page.getByTestId('resource-datastore-datastore-201').check()
  await shot(page, '08-ressources-choisir')
  await expectAccessible(page, 'ressources, choix')
  await press(page.getByTestId('resources-next'))
  await expect(page.getByTestId('resources-snapshot')).toContainText('version 0')
  await expect(page.getByTestId('resources-compare')).toContainText('img-ubuntu-2404-std (vm-500)')
  await expect(page.getByTestId('resources-missing')).toContainText('réseaux')
  await expect(page.getByTestId('resources-publish')).toBeDisabled()
  await page.getByTestId('resources-reason').fill('Ressources de la recette (test de bout en bout)')
  await shot(page, '09-ressources-verifier')
  await expectAccessible(page, 'ressources, vérification')
  await press(page.getByTestId('resources-publish'))
  const dialog = page.getByTestId('step-up-dialog')
  if (await dialog.isVisible().catch(() => false)) {
    await dialog.getByLabel('Mot de passe').fill(password('admin'))
    await press(dialog.getByTestId('step-up-confirm'))
  }
  await expect(page.getByTestId('projects-notice')).toContainText('version 1 publiée')

  const view = await api(page, 'GET', `/admin/projects/${slug}/environments/recette/resources`)
  expect(view.body.version).toBe(1)
  expect(view.body.selection.cluster).toEqual(['domain-c10'])
  // Ajout hors relevé refusé par le serveur, même sans l'écran.
  const refused = await api(page, 'POST', `/admin/projects/${slug}/environments/recette/resources`, {
    selection: { ...view.body.selection, network: ['network-999'] }, reason: 'contournement', expected_version: 1,
  })
  expect(refused.status).toBe(422)
  expect(refused.body.code).toBe('resource_unknown')
})
