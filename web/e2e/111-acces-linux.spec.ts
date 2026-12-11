/**
 * ADR-0022, vague 3 : accès Linux et comptes de service.
 * Chloé (Compta) déclare qui accède aux machines du projet dans l'assistant guidé : rôle du projet,
 * niveau et compte de service, comparaison avec l'instantané avant publication, puis application
 * calculée par le serveur et bloquée avec un motif lisible tant qu'aucune machine n'existe. Un
 * identifiant Linux fourni directement à l'API est refusé. Projet Compta : Vitrine reste inchangé.
 */
import { expect, test } from '@playwright/test'
import { api, expectAccessible, login, press } from './helpers'

test('accès Linux : assistant guidé, instantané, application bloquée sans machine', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'chloe')
  await page.goto('/projets/compta')
  await press(page.getByTestId('open-access'))
  await expect(page.getByRole('heading', { level: 1, name: 'Accès Linux et comptes de service' })).toBeVisible()
  await expect(page.getByTestId('access-hosts')).toContainText('Aucune machine active')
  await expect(page.getByTestId('access-current')).toContainText('Aucune déclaration publiée')
  await expectAccessible(page, 'accès Linux, vide')

  // Étape 1 : qui accède. L'accompagnement explique les niveaux ; la production n'est jamais implicite.
  await press(page.getByTestId('grant-add'))
  await page.getByTestId('grant-level-0').selectOption('operate')
  await expect(page.getByTestId('access-step-personnes')).toContainText('Tous sauf production')
  await press(page.getByTestId('access-next'))

  // Étape 2 : un compte de service sans shell ni SSH, avec un secret à sceller.
  await press(page.getByTestId('sa-add'))
  await page.getByTestId('sa-name-0').fill('export')
  await page.getByTestId('sa-purpose-0').fill('Export mensuel des notes de frais')
  await page.getByTestId('sa-credential-0').check()
  await press(page.getByTestId('access-next'))

  // Vérifier : première déclaration, tableau avant / après.
  await expect(page.getByTestId('access-snapshot-banner')).toContainText('Première déclaration')
  await expect(page.getByTestId('access-compare')).toContainText('Opérateurs du projet')
  await expect(page.getByTestId('access-compare')).toContainText('Ajouté')
  await expectAccessible(page, 'accès Linux, comparaison')
  await page.getByTestId('access-reason').fill('Accès de l’équipe')
  await press(page.getByTestId('access-publish'))
  await expect(page.getByTestId('access-notice')).toContainText('Version 1 publiée')
  await expect(page.getByTestId('access-current')).toContainText('Exploitation')
  await expect(page.getByTestId('cred-export')).toContainText('Manquant')

  // Application : calculée par le serveur, bloquée avec un motif lisible sans machine.
  await press(page.getByTestId('apply-preview'))
  await expect(page.getByTestId('apply-blocked-host_missing')).toBeVisible()
  await expect(page.getByTestId('apply-blocked-credential_missing')).toBeVisible()
  await expect(page.getByTestId('apply-create')).toBeDisabled()
  await expectAccessible(page, 'accès Linux, application bloquée')

  // Le serveur reste juge : un identifiant ou un sudo fourni directement est refusé.
  const direct = await api(page, 'POST', '/projects/compta/linux-access/preview', {
    declaration: { grants: [{ subject: { kind: 'role', ref: 'operator' }, level: 'read', login: 'root' }] },
  })
  expect(direct.status).toBe(422)
  expect(direct.body.code).toBe('locked_field')
})
