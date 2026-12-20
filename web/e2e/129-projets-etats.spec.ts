/**
 * T12 : états du projet. Un projet neuf est « En préparation » ; l'administrateur le clôt depuis Configuration ›
 * Projets (refusé tant qu'une demande est en cours, instantané et motif sinon) ; clos, il reste consultable par son
 * équipe mais n'accepte plus de nouvelle demande, ni à l'écran ni par l'API.
 */
import { api, expect, expectAccessible, login, logout, password, press, test } from './helpers'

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

async function signIn(page: import('@playwright/test').Page, email: string) {
  await page.goto('/connexion')
  await page.getByLabel('Adresse e-mail').fill(email)
  await page.getByLabel('Mot de passe').fill(password('admin'))
  await page.getByLabel('Mot de passe').press('Enter')
  await expect(page.getByRole('heading', { level: 1, name: /Bonjour/ })).toBeVisible()
}

test('États du projet : en préparation, clos et consultable', async ({ page }) => {
  test.setTimeout(150_000)
  const code = letters(5)
  const slug = `etat-${code}`
  const email = `etat-${code}@demo.invalid`

  await login(page, 'admin')
  const user = await api(page, 'POST', '/users', { email, display_name: `Équipe ${code}`, password: password('admin') })
  expect(user.status).toBe(200)
  const made = await api(page, 'POST', '/admin/projects', {
    declaration: { name: `Etat ${code}`, code, referent: user.body.id, environments: [{ name: 'Recette', kind: 'test', production: false }] },
    reason: 'Projet de test des états',
    expected_version: 0,
  })
  expect(made.status, JSON.stringify(made.body)).toBe(200)
  expect(made.body.state.code).toBe('preparation')
  expect((await api(page, 'POST', '/role-bindings', { user_id: user.body.id, role: 'operator', project_id: made.body.id })).status).toBe(200)
  await logout(page)

  // L'équipe voit un projet en préparation et peut demander.
  await signIn(page, email)
  await page.goto(`/projets/${slug}`)
  await expect(page.getByTestId('project-state')).toHaveText('En préparation')
  await expect(page.getByTestId('project-preparation-banner')).toBeVisible()
  await expect(page.getByTestId('new-request')).toBeVisible()
  const change = await api(page, 'POST', `/projects/${slug}/changes`, { title: 'Demande avant clôture' })
  expect(change.status).toBe(200)
  await logout(page)

  // Clôture refusée tant qu'une demande est en cours.
  await login(page, 'admin')
  await page.goto('/admin/projets')
  await expect(page.getByTestId(`project-state-${slug}`)).toHaveText('En préparation')
  await press(page.getByTestId(`project-close-${slug}`))
  await expect(page.getByTestId('project-close-blocker')).toContainText('1 demande(s) en cours')
  await expect(page.getByTestId('project-close-confirm')).toBeDisabled()
  await shot(page, '05-cloture-refusee')
  await expectAccessible(page, 'clôture refusée')
  await logout(page)

  await signIn(page, email)
  expect((await api(page, 'POST', `/changes/${change.body.id}/cancel`, {})).status).toBe(200)
  await logout(page)

  await login(page, 'admin')
  await page.goto('/admin/projets')
  await press(page.getByTestId(`project-close-${slug}`))
  await expect(page.getByTestId('project-close-compare')).toContainText('Clos')
  await expect(page.getByTestId('project-close-confirm')).toBeDisabled()
  await page.getByTestId('project-close-reason').fill('Équipe dissoute (test de bout en bout)')
  await shot(page, '06-cloture')
  await press(page.getByTestId('project-close-confirm'))
  const dialog = page.getByTestId('step-up-dialog')
  if (await dialog.isVisible().catch(() => false)) {
    await dialog.getByLabel('Mot de passe').fill(password('admin'))
    await press(dialog.getByTestId('step-up-confirm'))
  }
  await expect(page.getByTestId('projects-notice')).toContainText('clos')
  await expect(page.getByTestId(`project-state-${slug}`)).toHaveText('Clos')
  await expect(page.getByTestId(`project-close-${slug}`)).toHaveCount(0)
  await expect(page.getByTestId(`project-edit-${slug}`)).toHaveCount(0)
  await expectAccessible(page, 'projet clos dans la liste')
  await logout(page)

  // Clos : consultable, sans nouvelle demande.
  await signIn(page, email)
  await page.goto(`/projets/${slug}`)
  await expect(page.getByTestId('project-state')).toHaveText('Clos')
  await expect(page.getByTestId('project-closed-banner')).toContainText('n’accepte plus de nouvelle demande')
  await expect(page.getByTestId('new-request')).toHaveCount(0)
  await expect(page.getByText('Demande avant clôture').first()).toBeVisible()
  await shot(page, '07-projet-clos')
  await expectAccessible(page, 'page d’un projet clos')
  const refused = await api(page, 'POST', `/projects/${slug}/changes`, { title: 'Après clôture' })
  expect(refused.status).toBe(409)
  expect(refused.body.code).toBe('project_closed')
})
