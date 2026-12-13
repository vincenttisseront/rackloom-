/**
 * Écrans guidés vCenter et Assistant IA (Administration).
 * La pile de test n'a ni vCenter ni Ollama réel : on vérifie la saisie, la réauthentification,
 * le secret jamais réaffiché et des échecs lisibles (hôtes en .invalid, injoignables).
 * Dernier fichier exécuté : le vCenter réel configuré ici ferait échouer le préflight des parcours suivants.
 */
import { expect, test } from '@playwright/test'
import { api, expectAccessible, logout, password, press, setAssistant, typeInto } from './helpers'

async function loginWithoutStepUp(page: import('@playwright/test').Page, who: string) {
  await page.goto('/connexion', { waitUntil: 'domcontentloaded' })
  await typeInto(page.getByLabel('Adresse e-mail'), `${who}@demo.invalid`)
  await page.getByLabel('Mot de passe').fill(password(who))
  await page.getByLabel('Mot de passe').press('Enter')
  await expect(page.getByRole('heading', { level: 1, name: /Bonjour/ })).toBeVisible()
}

test('vCenter : configuration guidée, réauthentification, échec lisible de la collecte', async ({ page }) => {
  test.setTimeout(180_000)
  await loginWithoutStepUp(page, 'admin')
  await page.goto('/admin/vcenter')
  await expect(page.getByRole('heading', { level: 1, name: 'vCenter' })).toBeVisible()
  await expect(page.getByTestId('vcenter-never')).toContainText('Jamais collecté')
  await expect(page.getByTestId('vcenter-collect')).toBeDisabled()
  await expectAccessible(page, 'vCenter vide')

  await page.getByLabel('Adresse du vCenter').fill('https://vcenter.lab.invalid')
  await page.getByLabel('Compte de lecture').fill('rackloom-lecture@vsphere.invalid')
  await page.getByTestId('vcenter-password').fill('mot-de-passe-vcenter-e2e')
  await press(page.getByTestId('vcenter-save'))

  // Session ouverte par mot de passe sans preuve fraîche : le serveur exige une réauthentification.
  const dialog = page.getByTestId('step-up-dialog')
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('Mot de passe').fill(password('admin'))
  await press(dialog.getByTestId('step-up-confirm'))
  await expect(page.getByTestId('vcenter-notice')).toContainText('Connexion enregistrée')
  await expect(page.getByTestId('vcenter-password-set')).toHaveText('défini')
  await expect(page.getByTestId('vcenter-password')).toHaveValue('')

  // Le secret ne revient jamais par l'API.
  const view = await api(page, 'GET', '/admin/vcenter')
  expect(JSON.stringify(view.body)).not.toContain('mot-de-passe-vcenter-e2e')
  expect(view.body.connector.password).toBe('défini')

  await press(page.getByTestId('vcenter-test'))
  await expect(page.getByTestId('vcenter-test-result')).toContainText('échec')
  await expect(page.getByTestId('vcenter-test-result')).toContainText('injoignable')

  await press(page.getByTestId('vcenter-collect'))
  await expect(page.getByTestId('vcenter-collection')).toContainText('Collecte échec', { timeout: 60_000 })
  await expect(page.getByTestId('vcenter-collection')).toContainText('injoignable')
  await expectAccessible(page, 'vCenter après échec')

  // L'accueil et la page Santé lisent le même état.
  const status = await api(page, 'GET', '/platform/status')
  expect(status.body.vcenter).toMatchObject({
    configured: true, credentials: true, last_test: 'failed', mode: 'real', verify_certificate: true,
  })

  // ADR-0014 : vérification du certificat active par défaut, désactivable avec avertissement permanent.
  const toggle = page.getByTestId('vcenter-tls-switch')
  await expect(toggle).toBeChecked()
  await expect(page.getByTestId('vcenter-tls-warning')).toHaveCount(0)
  await toggle.uncheck()
  await expect(page.getByTestId('vcenter-tls-warning')).toContainText('Vérification désactivée à l’enregistrement')
  await press(page.getByTestId('vcenter-save'))
  await expect(page.getByTestId('vcenter-notice')).toContainText('Connexion enregistrée')
  await expect(page.getByTestId('vcenter-tls-disabled')).toBeVisible()
  await expect(page.getByTestId('vcenter-tls-off')).toHaveText('désactivée')
  await expectAccessible(page, 'vCenter, vérification désactivée')
  await page.goto('/')
  await expect(page.getByTestId('tls-unverified-warning')).toContainText('vCenter')
  // Avertissement dépliable : le titre reste visible, le détail et ses liens se déplient.
  await page.getByTestId('tls-unverified-warning').locator('summary').click()
  await page.getByTestId('tls-unverified-warning').getByRole('link', { name: 'vCenter' }).click()
  // Attendre le chargement de la configuration : sinon il remet l'interrupteur à « désactivé »
  // après le clic et l'enregistrement renvoie la vérification désactivée.
  await expect(page.getByTestId('vcenter-tls-off')).toHaveText('désactivée')
  await expect(page.getByTestId('vcenter-tls-switch')).not.toBeChecked()
  await page.getByTestId('vcenter-tls-switch').check()
  await press(page.getByTestId('vcenter-save'))
  await expect(page.getByTestId('vcenter-notice')).toContainText('Connexion enregistrée')
  await expect(page.getByTestId('vcenter-tls-disabled')).toHaveCount(0)
  expect((await api(page, 'GET', '/platform/status')).body.vcenter.verify_certificate).toBe(true)
  await logout(page)
})

test('Assistant IA : serveur Ollama externe, test lisible, activation refusée tant qu’il n’est pas configuré', async ({ page }) => {
  test.setTimeout(120_000)
  try {
    await loginWithoutStepUp(page, 'admin')
    if (!(await api(page, 'GET', '/admin/ollama')).body.ollama_configured) {
      const early = await api(page, 'PUT', '/admin/assistant', { adapter: 'ollama', scenario: 'nominal' })
      expect(early.status).toBe(409)
      expect(early.body.code).toBe('ollama_not_configured')
    }

    await page.goto('/admin/assistant')
    await expect(page.getByRole('heading', { level: 1, name: 'Assistant IA' })).toBeVisible()
    await page.getByLabel('Adresse du serveur').fill('http://ollama.lab.invalid:11434')
    await page.getByLabel('Modèle').fill('llama3.1:8b')
    await press(page.getByTestId('ollama-save'))
    const dialog = page.getByTestId('step-up-dialog')
    await expect(dialog).toBeVisible()
    await dialog.getByLabel('Mot de passe').fill(password('admin'))
    await press(dialog.getByTestId('step-up-confirm'))
    await expect(page.getByTestId('assistant-saved')).toContainText('Serveur Ollama enregistré')
    await expect(page.getByTestId('ollama-unencrypted')).toBeVisible()

    await press(page.getByTestId('ollama-test'))
    await expect(page.getByTestId('ollama-test-result')).toContainText('échec')
    await expect(page.getByTestId('ollama-test-result')).toContainText(/injoignable|refusé|délai/)
    // Un second test au même échec doit s'annoncer : avant, l'écran restait identique (« ne fait rien »).
    await expect(page.getByRole('alert')).toContainText(/Test terminé à .* : échec/)
    await page.getByTestId('ollama-models-refresh').click()
    await expect(page.getByTestId('ollama-models-at')).toBeVisible()
    // Test en échec : pas de bouton d'activation à côté du résultat, mais l'activation reste possible.
    await expect(page.getByTestId('ollama-activate')).toHaveCount(0)
    const activate = page.getByTestId('assistant-activate')
    await expect(activate).toBeEnabled()
    await expectAccessible(page, 'Assistant IA')

    // Jeton collé puis « Tester » sans « Enregistrer » : la saisie est enregistrée d'abord, sinon le test
    // partirait sans jeton (« authentification exigée (HTTP 401) »).
    await page.getByLabel('Adresse du serveur').fill('https://ollama.lab.invalid')
    await page.getByTestId('ollama-token').fill('jeton-ollama-e2e')
    await expect(page.getByTestId('ollama-test')).toHaveText('Enregistrer et tester')
    const put = page.waitForRequest((r) => r.method() === 'PUT' && r.url().endsWith('/admin/ollama'))
    await press(page.getByTestId('ollama-test'))
    expect((await put).postDataJSON()).toMatchObject({ url: 'https://ollama.lab.invalid', api_token: 'jeton-ollama-e2e' })
    await expect(page.getByTestId('ollama-token-set')).toHaveText('défini')
    await expect(page.getByTestId('ollama-token')).toHaveValue('')
    await expect(page.getByTestId('ollama-test')).toHaveText('Tester la connexion')
    await expect(page.getByTestId('ollama-test-result')).toContainText('échec')
    const view = await api(page, 'GET', '/admin/ollama')
    expect(view.body.api_token).toBe('défini')
    expect(JSON.stringify(view.body)).not.toContain('jeton-ollama-e2e')

    await press(activate)
    await expect(page.getByTestId('assistant-saved')).toContainText('Assistant activé avec Ollama sur site')
    await expect(page.getByTestId('assistant-state')).toHaveText('actif (Ollama sur site)')
    await expect(page.getByTestId('assistant-activate')).toHaveCount(0)
    await page.goto('/')
    await expect(page.getByTestId('setup-step-assistant')).toContainText('Ollama actif')
    await logout(page)
  } finally {
    await setAssistant('fake', 'nominal')
  }
})
