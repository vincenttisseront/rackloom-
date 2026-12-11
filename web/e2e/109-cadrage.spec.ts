/**
 * ADR-0022, vague 1 : assistant de cadrage du projet.
 * Chloé (opératrice de Compta) remplit la fiche étape par étape avec l'accompagnement de la suite
 * versionnée, voit l'instantané avant modification, publie, modifie l'exposition puis revient à la
 * version 1. On reste sur le projet Compta pour ne pas changer les parcours de Vitrine.
 */
import { expect, test } from '@playwright/test'
import { api, expectAccessible, login, press } from './helpers'

test('cadrage : assistant guidé, comparaison avant publication, historique et retour', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'chloe')
  await page.goto('/projets/compta')
  await press(page.getByTestId('open-cadrage'))
  await expect(page.getByRole('heading', { level: 1, name: 'Cadrage du projet' })).toBeVisible()
  await expect(page.getByTestId('cadrage-current')).toContainText('Aucune fiche publiée')
  await expect(page.getByTestId('readiness-dev')).toContainText('point(s) bloquant(s)')
  await expectAccessible(page, 'cadrage vide')

  // Étape 1 : le projet. L'accompagnement est affiché à côté de chaque question.
  await expect(page.getByTestId('step-projet')).toContainText('Décrivez le service rendu')
  await page.getByTestId('field-purpose').fill('Saisie des notes de frais des agents')
  await page.getByTestId('field-app_kind').selectOption('web')
  await page.getByTestId('field-dependencies').getByLabel('Base PostgreSQL').check()
  await press(page.getByTestId('wizard-next'))

  // Étape 2 : les personnes.
  await page.getByTestId('field-owner_email').fill('chloe@demo.invalid')
  await press(page.getByTestId('wizard-next'))

  // Étape 3 : exposition et données. Une valeur technique est refusée par le serveur plus loin.
  await page.getByTestId('field-exposure').selectOption('internal')
  await page.getByTestId('field-personal_data').getByLabel('Oui').check()
  await page.getByTestId('field-criticality').selectOption('medium')
  await press(page.getByTestId('wizard-next'))

  // Étape 4 : exploitation, avec une adresse IP glissée dans les remarques.
  await page.getByTestId('field-backup').selectOption('daily')
  await page.getByTestId('field-notes').fill('Serveur actuel en 10.20.30.40')
  await press(page.getByTestId('wizard-next'))
  await expect(page.getByTestId('cadrage-error')).toContainText('valeur technique refusée')
  await page.getByTestId('field-notes').fill('Période chargée en fin de mois')
  await press(page.getByTestId('wizard-next'))

  // Vérifier : première version, aucun instantané antérieur ; tableau avant / après.
  await expect(page.getByTestId('snapshot-banner')).toContainText('Première version')
  await expect(page.getByTestId('compare-purpose')).toContainText('Ajouté')
  await expectAccessible(page, 'cadrage, comparaison')
  await page.getByTestId('cadrage-reason').fill('Première fiche')
  await press(page.getByTestId('cadrage-publish'))
  await expect(page.getByTestId('cadrage-notice')).toContainText('version 1')
  await expect(page.getByTestId('readiness-dev')).toContainText('Prêt à déployer')

  // Modification : l'instantané de la version 1 est montré avant de publier la version 2.
  await press(page.getByTestId('wizard-step-projet'))
  await press(page.getByTestId('wizard-next'))
  await press(page.getByTestId('wizard-next'))
  await page.getByTestId('field-exposure').selectOption('partner')
  await press(page.getByTestId('wizard-next'))
  await press(page.getByTestId('wizard-next'))
  await expect(page.getByTestId('snapshot-banner')).toContainText('Instantané avant modification : version 1')
  await expect(page.getByTestId('compare-exposure')).toContainText('Interne')
  await expect(page.getByTestId('compare-exposure')).toContainText('Partenaires')
  await expect(page.getByTestId('compare-exposure')).toContainText('Modifié')
  await page.getByTestId('cadrage-reason').fill('Ouverture aux partenaires')
  await press(page.getByTestId('cadrage-publish'))
  await expect(page.getByTestId('cadrage-notice')).toContainText('version 2')

  // Historique : revenir à la version 1 montre d'abord la comparaison, puis crée une version 3.
  await expect(page.getByTestId('version-2')).toBeVisible()
  await press(page.getByTestId('restore-version-1'))
  await expect(page.getByTestId('restore-preview')).toContainText('Partenaires')
  await page.getByTestId('restore-reason').fill('Retour à l’exposition interne')
  await press(page.getByTestId('restore-confirm'))
  await expect(page.getByTestId('cadrage-notice')).toContainText('nouvelle version 3')
  await expect(page.getByTestId('version-3')).toContainText('retour à 1')

  // Le serveur reste juge : un champ technique envoyé directement est refusé.
  const direct = await api(page, 'POST', '/projects/compta/context/preview', { context: { vcpu: 4 } })
  expect(direct.status).toBe(422)
  expect(direct.body.code).toBe('unknown_field')
})
