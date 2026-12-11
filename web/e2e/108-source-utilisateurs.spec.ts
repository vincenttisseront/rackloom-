/**
 * ADR-0017 : Source des utilisateurs (SSO ou annuaire LDAPS).
 * La pile de test n'a pas d'annuaire : on vérifie la saisie, la réauthentification, le secret jamais
 * réaffiché, l'aperçu qui échoue lisiblement (hôte en .invalid) et l'avertissement TLS. La source reste le
 * SSO, pour ne pas changer la connexion des parcours suivants. ADR-0020 : un utilisateur de l'annuaire s'ajoute
 * individuellement, à côté des groupes.
 */
import { expect, test } from '@playwright/test'
import { api, expectAccessible, password, press, typeInto } from './helpers'

test('source des utilisateurs : annuaire LDAPS configuré, aperçu en échec lisible', async ({ page }) => {
  test.setTimeout(180_000)
  await page.goto('/connexion', { waitUntil: 'domcontentloaded' })
  await typeInto(page.getByLabel('Adresse e-mail'), 'admin@demo.invalid')
  await page.getByLabel('Mot de passe').fill(password('admin'))
  await page.getByLabel('Mot de passe').press('Enter')
  await expect(page.getByRole('heading', { level: 1, name: /Bonjour/ })).toBeVisible()

  await page.goto('/admin/source-utilisateurs')
  await expect(page.getByRole('heading', { level: 1, name: 'Source des utilisateurs' })).toBeVisible()
  await expect(page.getByTestId('source-sso')).toContainText('Source active')
  await expect(page.getByTestId('source-use-ldaps')).toBeDisabled()
  await expectAccessible(page, 'source des utilisateurs vide')

  await page.getByLabel('Adresse', { exact: true }).fill('ldap://annuaire.lab.invalid')
  await page.getByLabel('Compte de service (DN)').fill('CN=svc-rackloom,OU=Services,DC=lab,DC=invalid')
  await page.getByTestId('annuaire-password').fill('mot-de-passe-annuaire-e2e')
  await page.getByLabel('Base de recherche des utilisateurs').fill('OU=Utilisateurs,DC=lab,DC=invalid')
  await press(page.getByTestId('annuaire-save'))
  // Validation avant toute réauthentification : LDAP en clair refusé, champ signalé.
  await expect(page.locator('#ld-url-err')).toContainText('ldaps://')

  await page.getByLabel('Adresse', { exact: true }).fill('ldaps://annuaire.lab.invalid')
  await press(page.getByTestId('annuaire-save'))
  const dialog = page.getByTestId('step-up-dialog')
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('Mot de passe').fill(password('admin'))
  await press(dialog.getByTestId('step-up-confirm'))
  await expect(page.getByTestId('source-notice')).toContainText('Annuaire enregistré')
  await expect(page.getByTestId('annuaire-password-set')).toHaveText('défini')
  await expect(page.getByTestId('source-use-ldaps')).toBeEnabled()

  const view = await api(page, 'GET', '/admin/identity-source')
  expect(JSON.stringify(view.body)).not.toContain('mot-de-passe-annuaire-e2e')
  expect(view.body.ldaps).toMatchObject({ url: 'ldaps://annuaire.lab.invalid:636', password: 'défini', ready: true })

  await press(page.getByTestId('annuaire-preview'))
  await expect(page.getByTestId('annuaire-result')).toContainText('échec', { timeout: 60_000 })
  await expect(page.getByTestId('annuaire-result-message')).not.toBeEmpty()
  await expectAccessible(page, 'source des utilisateurs après aperçu')

  // ADR-0014 étendu : désactiver la vérification du certificat est signalé ici et sur l'accueil.
  await page.getByTestId('annuaire-tls-switch').uncheck()
  await expect(page.getByTestId('annuaire-tls-warning')).toContainText('compte de service')
  await press(page.getByTestId('annuaire-save'))
  await expect(page.getByTestId('annuaire-tls-disabled')).toBeVisible()
  await page.goto('/')
  await expect(page.getByTestId('tls-unverified-warning')).toContainText('Annuaire LDAPS')
  await page.goto('/admin/source-utilisateurs')
  await page.getByTestId('annuaire-tls-switch').check()
  await press(page.getByTestId('annuaire-save'))
  await expect(page.getByTestId('annuaire-tls-disabled')).toHaveCount(0)

  // ADR-0020 : ajouter un utilisateur précis, pas seulement un groupe.
  await page.getByTestId('map-kind-user').check()
  await expect(page.getByLabel('Utilisateur', { exact: true })).toBeVisible()
  await page.getByTestId('map-role').selectOption('auditor')
  await page.getByTestId('map-group').fill('jdupont-e2e')
  await press(page.getByTestId('map-add'))
  if (await dialog.waitFor({ state: 'visible', timeout: 3_000 }).then(() => true).catch(() => false)) {
    await dialog.getByLabel('Mot de passe').fill(password('admin'))
    await press(dialog.getByTestId('step-up-confirm'))
  }
  const added = page.locator('[data-testid="group-mapping"][data-subject="user"]', { hasText: 'jdupont-e2e' })
  await expect(added).toContainText('Utilisateur')
  await expect(added).toContainText('Auditeur')
  await expectAccessible(page, 'utilisateur ajouté individuellement')
  const mappings = await api(page, 'GET', '/admin/identity-source')
  expect(mappings.body.mappings).toContainEqual(expect.objectContaining({ idp_group: 'jdupont-e2e', subject_type: 'user' }))
  await press(added.getByRole('button', { name: /Retirer/ }))
  if (await dialog.waitFor({ state: 'visible', timeout: 3_000 }).then(() => true).catch(() => false)) {
    await dialog.getByLabel('Mot de passe').fill(password('admin'))
    await press(dialog.getByTestId('step-up-confirm'))
  }
  await expect(added).toHaveCount(0)
})
