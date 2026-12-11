/**
 * ADR-0022, vague 5 : plan d'assemblage depuis une phrase (DP06) et import de rôles AWX, voie A (DP15).
 * Alice décrit son besoin en une phrase ; l'assistant fictif (Simulé) propose des éléments de besoin que le
 * serveur revalide ; elle les relit dans un tableau, se voit refuser la production non demandée, compare
 * avec l'instantané et publie. Chaque élément ouvre ensuite son assistant habituel, prérempli. Inès lit
 * deux rôles AWX : l'un bloqué (constats cités par fichier et ligne), l'autre rendu en dossier de
 * catalogue, consigné et téléchargé. L'administrateur consulte l'historique et le périmètre à retirer d'AWX.
 */
import { expect, test } from '@playwright/test'
import { api, expectAccessible, login, logout, press } from './helpers'

const SENTENCE = 'Je veux l’appli budget en recette, accessible sur un nom interne, avec un compte de service, une base postgres, un dépôt GitHub et Kafka'

test('Plan d’assemblage depuis une phrase, puis assistants préremplis', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-assembly'))
  await expect(page.getByTestId('asm-current')).toContainText('Aucun plan publié')

  await page.getByTestId('asm-sentence').fill(SENTENCE)
  await expect(page.getByTestId('asm-wizard')).toContainText('Simulé')
  await press(page.getByTestId('asm-propose'))
  const table = page.getByTestId('asm-elements')
  await expect(table).toContainText('Application conteneurisée')
  await expect(table).toContainText('Hors catalogue')
  await expect(table.locator('tbody tr')).toHaveCount(8)
  await expect(page.getByTestId('asm-name-2')).toHaveValue('budget')
  await expectAccessible(page, 'éléments du plan')

  // La production n'est jamais choisie par défaut : sans confirmation, le serveur refuse.
  await page.getByTestId('asm-env-1').selectOption('prod')
  await expect(page.getByTestId('asm-prod-1')).toBeVisible()
  await press(page.getByTestId('asm-next'))
  await expect(page.getByTestId('asm-error')).toContainText('production')
  await page.getByTestId('asm-env-1').selectOption('dev')
  await press(page.getByTestId('asm-next'))

  await expect(page.getByTestId('asm-snapshot-banner')).toContainText('Premier plan')
  await expect(page.getByTestId('asm-compare')).toContainText('budget')
  await expect(page.getByTestId('asm-preview-steps')).toContainText('Non disponible')
  await page.getByTestId('asm-reason').fill('Plan de l’application budget')
  await press(page.getByTestId('asm-publish'))
  await expect(page.getByTestId('asm-notice')).toContainText('Version 1 du plan publiée')

  const steps = page.getByTestId('asm-steps')
  await expect(steps.locator('tbody tr')).toHaveCount(8)
  await expect(page.getByTestId('asm-step-dns_name')).toContainText('ADR-0018')
  await expect(page.getByTestId('asm-step-design')).toContainText('À concevoir')
  await expect(page.getByTestId('asm-step-docker_host')).toContainText('docker-host')
  await expect(page.getByTestId('asm-step-ci_trust')).toContainText('Bloqué')
  await expect(page.getByTestId('asm-proposals')).toContainText('Retenue pour relecture')
  await expectAccessible(page, 'plan d’assemblage')

  // Chaque élément ouvre son assistant, prérempli ; rien n'est publié sans sa propre comparaison.
  await press(page.getByTestId('asm-open-app'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/applications\/nouvelle$/)
  await expect(page.getByTestId('app-slug')).toHaveValue('budget')
  await expect(page.getByTestId('prefill-banner')).toContainText('plan d’assemblage')

  await page.goto('/projets/vitrine/assemblage')
  await press(page.getByTestId('asm-open-service_account'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/acces$/)
  await expect(page.getByTestId('access-notice')).toContainText('svc-budget')
  await expect(page.locator('[data-testid^="sa-name-"]').last()).toHaveValue('svc-budget')

  await page.goto('/projets/vitrine/assemblage')
  await press(page.getByTestId('asm-open-repository'))
  await expect(page).toHaveURL(/\/projets\/vitrine\/depots$/)
  await expect(page.getByTestId('repos-notice')).toContainText('budget')
  await expect(page.locator('[data-testid^="repos-name-"]').last()).toHaveValue('budget')

  // Deuxième version, puis retour : l'instantané est montré et le retour crée une nouvelle version.
  await page.goto('/projets/vitrine/assemblage')
  await press(page.getByTestId('asm-manual'))
  await page.getByTestId('asm-keep-7').uncheck()
  await press(page.getByTestId('asm-next'))
  await expect(page.getByTestId('asm-snapshot-banner')).toContainText('version 1')
  await page.getByTestId('asm-reason').fill('Kafka retiré du plan')
  await press(page.getByTestId('asm-publish'))
  await expect(page.getByTestId('asm-notice')).toContainText('Version 2 du plan publiée')
  await press(page.getByTestId('asm-version-1').getByRole('button', { name: 'Revenir à cette version' }))
  await expect(page.getByTestId('asm-restore-compare')).toContainText('Kafka')
  await page.locator('#asm-restore-reason').fill('Kafka reste à concevoir')
  await press(page.getByRole('button', { name: 'Confirmer le retour' }))
  await expect(page.getByTestId('asm-notice')).toContainText('nouvelle version 3')

  // Côté serveur : champ technique refusé ; hors périmètre, 404.
  const locked = await api(page, 'POST', '/projects/vitrine/assembly/preview', {
    plan: { sentence: 'x', elements: [{ kind: 'app', need: { name: 'budget', exposure: 'internal', environment: 'dev', vlan: 'vlan-120' } }] },
  })
  expect(locked.status).toBe(422)
  expect(locked.body.code).toBe('locked_field')
  await logout(page)
  await login(page, 'chloe')
  expect((await api(page, 'GET', '/projects/vitrine/assembly')).status).toBe(404)
  await logout(page)
})

test('Import de rôles AWX : constats, paramètres, dossier de catalogue', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'ines')
  await page.goto('/admin/import-awx')
  await expect(page.getByTestId('awx-source-awx')).toContainText('Non disponible')
  await expect(page.getByTestId('awx-source-demo')).toContainText('Simulé')

  // Rôle hérité : constats bloquants cités par fichier et ligne ; dossier refusé.
  await page.getByTestId('awx-demo').selectOption('awx-legacy')
  await press(page.getByTestId('awx-next'))
  await press(page.getByTestId('awx-next'))
  await expect(page.getByTestId('awx-count-blocking')).toContainText('8 bloquant')
  await expect(page.getByTestId('awx-finding-secret_literal')).toContainText('defaults/main.yml:3')
  await expect(page.getByTestId('awx-finding-ssh_host_key_check_disabled')).toBeVisible()
  await expect(page.getByTestId('awx-variables')).toContainText('masquée')
  await expectAccessible(page, 'analyse AWX')
  await press(page.getByTestId('awx-next'))
  await press(page.getByTestId('awx-next'))
  await expect(page.getByTestId('awx-blocked')).toContainText('secret_literal')
  await expect(page.getByTestId('awx-download')).toBeDisabled()

  // Rôle propre : variable AWX exposée en paramètre, dossier rendu, consigné, téléchargé.
  await press(page.getByTestId('wizard-step-source'))
  await page.getByTestId('awx-demo').selectOption('awx-chrony')
  await press(page.getByTestId('awx-next'))
  await press(page.getByTestId('awx-next'))
  await expect(page.getByTestId('awx-count-blocking')).toContainText('0 bloquant')
  await expect(page.getByTestId('awx-effects')).toContainText('chrony')
  await press(page.getByTestId('awx-next'))
  await expect(page.getByTestId('awx-slug')).toHaveValue('chrony')
  await expect(page.getByTestId('awx-expose-ntp_zone')).toBeChecked()
  await expectAccessible(page, 'paramètres du composant')
  await press(page.getByTestId('awx-next'))
  await expect(page.getByTestId('awx-ready')).toContainText('rackloom.chrony')
  await expect(page.getByTestId('awx-file-view')).toContainText('chrony')
  await expect(page.getByTestId('awx-dossier-files')).toContainText('tasks/awx-main.yml')
  await expect(page.getByTestId('awx-dossier-params')).toContainText('ntp_zone')
  await press(page.getByTestId('awx-record'))
  await expect(page.getByTestId('awx-notice')).toContainText('chrony@1.0.0')
  const [dl] = await Promise.all([page.waitForEvent('download'), press(page.getByTestId('awx-download'))])
  expect(dl.suggestedFilename()).toBe('chrony-1.0.0-import-awx.tar.gz')
  await expect(page.getByTestId('awx-history')).toContainText('chrony@1.0.0')

  // Fichiers collés : un chiffré Ansible Vault est refusé avant toute lecture.
  await press(page.getByTestId('wizard-step-source'))
  await page.getByTestId('awx-src-pasted').check()
  await press(page.getByTestId('awx-next'))
  await page.getByTestId('awx-content-0').fill('$ANSIBLE_VAULT;1.1;AES256\n6162636465\n')
  await press(page.getByTestId('awx-next'))
  await expect(page.getByTestId('awx-error')).toContainText('Vault')
  await expect(page.getByTestId('awx-perimeter')).toHaveCount(0)
  await logout(page)

  // Administrateur : historique et périmètre, sans droit d'importer.
  await login(page, 'admin')
  await page.goto('/admin/import-awx')
  await expect(page.getByTestId('awx-readonly')).toBeVisible()
  await expect(page.getByTestId('awx-wizard')).toHaveCount(0)
  await expect(page.getByTestId('awx-history')).toContainText('chrony@1.0.0')
  await press(page.getByTestId('awx-show-perimeter'))
  await expect(page.getByTestId('awx-perimeter-inventory')).toContainText('[geres_par_rackloom]')
  await expectAccessible(page, 'import AWX (administrateur)')
})
