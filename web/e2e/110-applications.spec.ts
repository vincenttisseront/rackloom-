/**
 * ADR-0022, vague 2 : application conteneurisée.
 * Chloé (Compta) décrit une application dans l'assistant guidé : une adresse IP glissée dans une
 * variable est refusée par le serveur, la comparaison avec l'instantané précède la publication, puis
 * la livraison calcule le rendu et bloque avec un motif lisible tant qu'aucun hôte d'applications
 * n'existe dans l'environnement. Projet Compta : les parcours de Vitrine restent inchangés.
 */
import { expect, test } from '@playwright/test'
import { api, expectAccessible, login, press } from './helpers'

const IMAGE = `registry.demo.invalid/compta/notes:2.0.1@sha256:${'b'.repeat(64)}`

test('applications : assistant guidé, instantané, livraison bloquée sans hôte', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'chloe')
  await page.goto('/projets/compta')
  await press(page.getByTestId('open-apps'))
  await expect(page.getByRole('heading', { level: 1, name: 'Applications conteneurisées' })).toBeVisible()
  await expect(page.getByTestId('app-hosts-dev')).toContainText('Hôte d’applications conteneurisées')
  await expectAccessible(page, 'applications, liste vide')
  await press(page.getByTestId('new-app'))

  // Étape 1 : image épinglée par empreinte.
  await page.getByTestId('app-slug').fill('notes')
  await page.getByTestId('app-title').fill('Notes de frais')
  await page.getByTestId('app-image').fill(IMAGE)
  await press(page.getByTestId('app-next'))
  // Étape 2 : service.
  await page.getByTestId('app-port').fill('8080')
  await page.getByTestId('app-health').fill('/healthz')
  await press(page.getByTestId('app-next'))
  // Étape 3 : exposition comparée à la fiche du projet.
  await page.getByTestId('app-exposure-internal').check()
  await press(page.getByTestId('app-next'))
  // Étape 4 : configuration, avec une adresse IP qui sera refusée.
  await press(page.getByTestId('app-env-add'))
  await page.getByTestId('app-env-name-0').fill('DB_HOST')
  await page.getByTestId('app-env-value-0').fill('10.20.30.40')
  await press(page.getByTestId('app-secret-add'))
  await page.getByTestId('app-secret-0').fill('DB_PASSWORD')
  await press(page.getByTestId('app-next'))
  // Étape 5 : données.
  await press(page.getByTestId('app-volume-add'))
  await page.getByTestId('app-volume-name-0').fill('justificatifs')
  await page.getByTestId('app-volume-path-0').fill('/var/lib/notes')
  await press(page.getByTestId('app-next'))
  await expect(page.getByTestId('app-error')).toContainText('adresse IP')
  await expect(page.getByTestId('app-step-configuration')).toBeVisible()
  await page.getByTestId('app-env-name-0').fill('APP_MODE')
  await page.getByTestId('app-env-value-0').fill('production')
  await press(page.getByTestId('app-next'))
  await press(page.getByTestId('app-next'))

  // Vérifier : première version, tableau avant / après.
  await expect(page.getByTestId('app-snapshot-banner')).toContainText('Première version')
  await expect(page.getByTestId('compare-image')).toContainText('Ajouté')
  await expectAccessible(page, 'application, comparaison')
  await page.getByTestId('app-reason').fill('Première version')
  await press(page.getByTestId('app-publish'))
  await expect(page.getByRole('heading', { level: 1, name: 'Notes de frais' })).toBeVisible()
  await expect(page.getByTestId('secret-DB_PASSWORD')).toContainText('Manquant')

  // Livraison : rendu calculé par le serveur, blocage lisible sans hôte d'applications.
  await press(page.getByTestId('tab-livrer'))
  await press(page.getByTestId('release-preview'))
  await expect(page.getByTestId('blocked-host_missing')).toBeVisible()
  await expect(page.getByTestId('blocked-secret_missing')).toBeVisible()
  await expect(page.getByTestId('release-files')).toContainText('compose.yaml')
  await expect(page.getByTestId('release-create')).toBeDisabled()
  await expectAccessible(page, 'livraison bloquée')

  // Le serveur reste juge : un champ technique envoyé directement est refusé.
  const direct = await api(page, 'POST', '/projects/compta/apps/preview', {
    slug: 'notes',
    definition: { title: 'x', image: IMAGE, container_port: 80, exposure: 'internal', host_port: 8080 },
  })
  expect(direct.status).toBe(422)
  expect(direct.body.code).toBe('locked_field')
})
