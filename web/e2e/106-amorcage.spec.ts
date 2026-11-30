import { expect, expectAccessible, test } from './helpers'

// Profil démo avec administrateur déjà créé : pas de bandeau d'amorçage, note démo visible ;
// la page d'amorçage refuse un jeton inconnu sans créer de compte ni rediriger.
test('amorçage : page publique, jeton invalide refusé', async ({ page }) => {
  await page.goto('/connexion')
  await expect(page.getByTestId('demo-note')).toBeVisible()
  await expect(page.getByTestId('bootstrap-banner')).toHaveCount(0)

  await page.goto('/amorcage')
  await expect(page.getByRole('heading', { name: 'Premier administrateur' })).toBeVisible()
  await expectAccessible(page, 'amorçage')
  await page.getByLabel("Jeton d'amorçage").fill('jeton-inconnu')
  await page.getByLabel('Adresse e-mail').fill('intrus@demo.invalid')
  await page.getByLabel('Nom affiché').fill('Intrus')
  await page.getByLabel('Mot de passe (12 caractères minimum)').fill('mot-de-passe-long-de-test')
  await page.getByLabel('Confirmation').fill('mot-de-passe-long-de-test')
  await page.getByTestId('bootstrap-submit').click()
  await expect(page.getByRole('alert')).toContainText('Jeton invalide')
  await expect(page).toHaveURL(/\/amorcage$/)
})
