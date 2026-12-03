/**
 * F46 : banc d'évaluation depuis Administration › Assistant IA.
 * Niveau : testé localement (adaptateur fictif). Aucun job créé.
 */
import { expect, test } from '@playwright/test'
import { expectAccessible, login, logout, press, setAssistant } from './helpers'

test('F46 — qualification nominale puis régression defaults_prod', async ({ page }) => {
  test.setTimeout(120_000)
  try {
    // L'adaptateur fictif n'est plus proposé dans l'interface : il se règle par l'API (démo et tests).
    await setAssistant('fake', 'nominal')
    await login(page, 'admin')
    await page.goto('/admin/assistant')
    const card = page.getByTestId('assistant-admin')
    await expect(card).toBeVisible()

    await card.getByLabel('Scénario de démonstration').selectOption('nominal')
    await press(card.getByTestId('assistant-eval-run'))
    await expect(page.getByTestId('assistant-eval-verdict')).toHaveText('qualifié', { timeout: 30_000 })
    await expect(page.getByTestId('assistant-eval-report')).toContainText('fake:nominal')
    await expectAccessible(page, 'F46 eval passed')

    await card.getByLabel('Scénario de démonstration').selectOption('defaults_prod')
    await press(card.getByTestId('assistant-eval-run'))
    await expect(page.getByTestId('assistant-eval-verdict')).toHaveText('échoué', { timeout: 30_000 })
    await expect(page.getByTestId('assistant-eval-report')).toContainText('defaults_prod')
    await logout(page)
  } finally {
    await setAssistant('fake', 'nominal')
  }
})
