/**
 * T11 : l'administrateur de plateforme crée un projet et ses environnements depuis l'application, sans ligne de
 * commande. Brouillon repris puis abandonné (rien n'est créé), production déclarée explicitement, comparaison et
 * motif avant publication, version 1 dans l'historique ; le référent voit le projet, l'administrateur sans rôle
 * n'en lit que la déclaration. Les projets de démonstration restent inchangés.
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

test('Créer un projet et ses environnements depuis l’application', async ({ page }) => {
  test.setTimeout(150_000)
  const code = letters(5)
  const name = `Projet ${code}`
  const email = `ref-${code}@demo.invalid`

  await login(page, 'admin')
  const created = await api(page, 'POST', '/users', { email, display_name: `Référent ${code}`, password: password('admin') })
  expect(created.status, JSON.stringify(created.body)).toBe(200)
  const before = await api(page, 'GET', '/admin/projects')
  const demoBefore = before.body.projects.filter((p: any) => ['vitrine', 'compta'].includes(p.slug))

  await page.goto('/admin/projets')
  await expect(page.getByRole('heading', { level: 1, name: 'Projets' })).toBeVisible()
  await expect(page.getByTestId('project-row-vitrine')).toContainText('Hors application')
  await expectAccessible(page, 'liste des projets')

  // Brouillon : la saisie est reprise, puis abandonnée sans rien créer.
  await press(page.getByTestId('project-new'))
  await page.getByTestId('project-name').fill(`${name} brouillon`)
  await expect(page.getByTestId('draft-saved')).toBeVisible()
  await page.reload()
  await expect(page.getByTestId('draft-banner')).toBeVisible()
  await press(page.getByTestId('draft-resume'))
  await expect(page.getByTestId('project-name')).toHaveValue(`${name} brouillon`)
  await press(page.getByTestId('project-back'))
  await expect(page.getByTestId('project-wizard')).toHaveCount(0)
  const afterDraft = await api(page, 'GET', '/admin/projects')
  expect(afterDraft.body.projects.length).toBe(before.body.projects.length)

  // Code court proposé d'après le nom, tant que la personne ne l'a pas saisi elle-même.
  await press(page.getByTestId('project-new'))
  await page.getByTestId('project-name').fill('Projet EASM - iBanFirst')
  await expect(page.getByTestId('project-code')).toHaveValue('easmib')
  await page.getByTestId('project-name').fill('Projet Équipe Été')
  await expect(page.getByTestId('project-code')).toHaveValue('equipe')
  await page.getByTestId('project-code').fill('abc')
  await page.getByTestId('project-name').fill('Autre nom')
  await expect(page.getByTestId('project-code')).toHaveValue('abc')
  await page.getByTestId('project-code').fill('')
  await page.getByTestId('project-name').fill('Vitrine nouvelle')
  await expect(page.getByTestId('project-code')).toHaveValue('vitrin')
  await press(page.getByTestId('project-back'))

  // Parcours nominal.
  await press(page.getByTestId('project-new'))
  await page.getByTestId('project-name').fill(name)
  await page.getByTestId('project-code').fill('vit')
  await page.getByTestId('project-referent').selectOption({ label: `Référent ${code} · ${email}` })
  await shot(page, '01-nouveau-projet')
  await expectAccessible(page, 'nouveau projet, identité')
  await press(page.getByTestId('project-next'))
  // Production jamais par défaut : un seul environnement hors production est proposé.
  await expect(page.getByTestId('project-env-prod-0')).not.toBeChecked()
  // Nom et production proposés d'après la nature, tant que le nom n'est pas saisi à la main.
  await page.getByTestId('project-env-kind-0').selectOption('prod')
  await expect(page.getByTestId('project-env-prod-0')).toBeChecked()
  await expect(page.getByTestId('project-env-name-0')).toHaveValue('Production')
  await page.getByTestId('project-env-kind-0').selectOption('dev')
  await expect(page.getByTestId('project-env-prod-0')).not.toBeChecked()
  await expect(page.getByTestId('project-env-name-0')).toHaveValue('Développement')
  await expect(page.getByTestId('project-prod-note')).toHaveCount(0)
  await page.getByTestId('project-env-name-0').fill('Recette')
  await page.getByTestId('project-env-kind-0').selectOption('test')
  await press(page.getByTestId('project-env-add'))
  await page.getByTestId('project-env-name-1').fill('Production')
  await page.getByTestId('project-env-kind-1').selectOption('prod')
  await expect(page.getByTestId('project-env-prod-1')).toBeChecked()
  await expect(page.getByTestId('project-prod-note')).toContainText('personne autre que le demandeur')
  await shot(page, '02-environnements')
  await expectAccessible(page, 'nouveau projet, environnements')

  // Code déjà pris : refus avec le champ en cause, retour à l'étape.
  await press(page.getByTestId('project-next'))
  await expect(page.getByTestId('projects-error')).toContainText('code court est déjà pris')
  await expect(page.getByTestId('project-code')).toHaveAttribute('aria-invalid', 'true')
  await page.getByTestId('project-code').fill(code)
  await press(page.getByTestId('project-next'))
  await press(page.getByTestId('project-next'))

  await expect(page.getByTestId('project-snapshot')).toContainText('aucun instantané antérieur')
  await expect(page.getByTestId('project-compare')).toContainText('Environnement Production')
  await expect(page.getByTestId('project-recap')).toContainText('Administrateur de projet')
  await expect(page.getByTestId('project-publish')).toBeDisabled()
  await page.getByTestId('project-reason').fill('Nouvelle équipe (test de bout en bout)')
  await shot(page, '03-verifier')
  await expectAccessible(page, 'nouveau projet, vérification')
  await press(page.getByTestId('project-publish'))
  const dialog = page.getByTestId('step-up-dialog')
  if (await dialog.isVisible().catch(() => false)) {
    await dialog.getByLabel('Mot de passe').fill(password('admin'))
    await press(dialog.getByTestId('step-up-confirm'))
  }
  await expect(page.getByTestId('projects-notice')).toContainText('créé (version 1)')
  const row = page.getByTestId(`project-row-projet-${code}`)
  await expect(row).toContainText('v1')
  await expect(row).toContainText('Production')
  await expect(row.getByRole('link')).toHaveCount(0)
  await press(page.getByTestId(`project-history-projet-${code}`))
  await expect(page.getByTestId('project-version-1')).toContainText('Nouvelle équipe')
  await shot(page, '04-projet-cree')
  await expectAccessible(page, 'projet créé et historique')

  // L'administrateur sans rôle ne lit pas le contenu du projet.
  expect((await api(page, 'GET', `/projects/projet-${code}/environments`)).status).toBe(404)
  // Les projets de démonstration sont inchangés.
  const after = await api(page, 'GET', '/admin/projects')
  expect(after.body.projects.filter((p: any) => ['vitrine', 'compta'].includes(p.slug))).toEqual(demoBefore)
  await logout(page)

  // Le référent voit le projet.
  await page.goto('/connexion')
  await page.getByLabel('Adresse e-mail').fill(email)
  await page.getByLabel('Mot de passe').fill(password('admin'))
  await page.getByLabel('Mot de passe').press('Enter')
  await expect(page.getByRole('heading', { level: 1, name: /Bonjour/ })).toBeVisible()
  await page.goto(`/projets/projet-${code}`)
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible()
})
