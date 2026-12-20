import { expect, expectAccessible, login, logout, press, setAssistant, test, typeInto } from './helpers'

// T15 : appliquer puis écarter une suggestion de l'assistant donne deux entrées au journal d'audit,
// à côté du conseil retenu ; l'assistant fictif reste marqué « Simulé ».
const DIGEST = 'c'.repeat(64)

test('T15 — accompagnement IA inscrit au journal d’audit', async ({ page }) => {
  test.setTimeout(180_000)
  await setAssistant('fake', 'nominal')
  await login(page, 'alice')
  await page.goto('/projets/vitrine/applications/nouvelle')
  await expect(page.getByTestId('step-coach')).toBeVisible()
  await page.waitForLoadState('networkidle')
  if (await page.getByTestId('draft-banner').isVisible()) await press(page.getByTestId('draft-discard'))
  await typeInto(page.getByTestId('app-slug'), 'journal-t15')
  await typeInto(page.getByTestId('app-title'), 'Journal T15')
  await page.getByTestId('app-image').fill(`registry.demo.invalid/rh/nginx:1.27@sha256:${DIGEST}`)
  await press(page.getByTestId('app-next'))
  await page.getByTestId('app-health').fill('')
  await page.getByTestId('app-port').fill('')
  await press(page.getByTestId('coach-ask-service'))
  await expect(page.getByTestId('coach-turn')).toContainText('inscrits au journal d’audit')
  await press(page.getByTestId('coach-apply-health_path'))
  await expect(page.getByTestId('coach-suggestion-health_path')).toContainText('Appliquée')
  await press(page.getByTestId('coach-dismiss-container_port'))
  await expect(page.getByTestId('coach-suggestion-container_port')).toContainText('Écartée')
  await logout(page)

  await login(page, 'david')
  await page.goto('/audit?family=coach')
  const table = page.getByTestId('audit-table')
  await expect(table).toContainText('Conseil de l\'assistant retenu (assistant simulé)')
  await expect(table).toContainText('Suggestion de l\'assistant appliquée (assistant simulé)')
  await expect(table).toContainText('Suggestion de l\'assistant écartée (assistant simulé)')
  await expect(table).toContainText('Alice (opératrice)')
  await expectAccessible(page, 'journal, accompagnement IA (David)')
})
