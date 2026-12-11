/**
 * ADR-0022, vague 4b : lecture du dépôt (DP03) et dépôts GitHub standardisés (DP14).
 * L'administrateur autorise une organisation GitHub (instantané, comparaison) et déclare l'émetteur
 * GitHub Actions. Alice colle trois fichiers de son dépôt : Rackloom en tire des faits avec leur source,
 * n'en reprend aucune valeur, montre sans les reprendre les réglages refusés, puis préremplit les
 * assistants de l'application et de la fiche. Elle déclare ensuite un dépôt dans l'assistant guidé :
 * le rendu (réglages, pipeline, valeurs et provenance) est calculé par le serveur ; la confiance CI est
 * préremplie depuis le dossier ; l'archive se télécharge ; un champ technique est refusé.
 */
import { generateKeyPairSync } from 'node:crypto'
import { expect, test } from '@playwright/test'
import { api, expectAccessible, login, logout, press } from './helpers'

const { publicKey } = generateKeyPairSync('rsa', { modulusLength: 2048 })
const JWK = { ...publicKey.export({ format: 'jwk' }), kid: 'gh-e2e-1', use: 'sig', alg: 'RS256' }
const DIGEST = `sha256:${'a'.repeat(64)}`

test('Lecture du dépôt, dossier de dépôts GitHub, confiance CI préremplie', async ({ page }) => {
  test.setTimeout(240_000)

  // Administrateur : organisation autorisée, émetteur GitHub Actions.
  await login(page, 'admin')
  await page.goto('/admin/ci')
  await expect(page.getByTestId('github-creation')).toContainText('non disponible')
  await expect(page.getByTestId('github-templates')).toContainText('app-conteneur')
  await press(page.getByTestId('github-orgs-edit'))
  await page.getByTestId('github-orgs-text').fill('equipe-web\nÉquipe Web')
  await press(page.getByTestId('github-orgs-compare'))
  await expect(page.getByTestId('admin-ci-error')).toContainText('organisation')
  await page.getByTestId('github-orgs-text').fill('equipe-web')
  await press(page.getByTestId('github-orgs-compare'))
  await expect(page.getByTestId('github-snapshot')).toContainText('Première déclaration')
  await page.getByTestId('github-reason').fill('Organisation de l’équipe web')
  await press(page.getByTestId('github-publish'))
  await expect(page.getByTestId('admin-ci-notice')).toContainText('version 1 publiée')
  await expect(page.getByTestId('github-orgs')).toContainText('equipe-web')
  await expectAccessible(page, 'administration GitHub')
  const issuer = await api(page, 'POST', '/admin/ci/issuers', {
    slug: 'github-e2e',
    definition: {
      title: 'GitHub Actions',
      issuer: 'https://token.actions.githubusercontent.com',
      audience: 'rackloom',
      claims: { repository: 'repository', ref: 'ref', sha: 'sha', workflow: 'workflow_ref' },
      jwks: { keys: [JWK] },
    },
    reason: 'GitHub Actions de recette (clé de test)',
    expected_version: 0,
  })
  expect(issuer.status, JSON.stringify(issuer.body)).toBe(200)

  // Alice : fiche et application du projet (pré-requis du rendu), puis lecture du dépôt.
  await logout(page)
  await login(page, 'alice')
  await page.goto('/projets/vitrine')
  const ctx = await api(page, 'GET', '/projects/vitrine/context')
  const fiche = await api(page, 'POST', '/projects/vitrine/context', {
    context: {
      purpose: 'Agenda partagé des équipes', app_kind: 'web', owner_email: 'alice@demo.invalid', exposure: 'internal',
      personal_data: false, criticality: 'medium', backup: 'daily', maintenance_window: 'night',
    },
    reason: 'Fiche de l’agenda',
    expected_version: ctx.body.current?.version ?? 0,
  })
  expect(fiche.status, JSON.stringify(fiche.body)).toBe(200)
  const app = await api(page, 'POST', '/projects/vitrine/apps', {
    slug: 'agenda',
    definition: {
      title: 'Agenda', image: `registry.demo.invalid/vitrine/agenda:1.0.0@${DIGEST}`, container_port: 3000,
      exposure: 'none', size: 'small',
    },
    reason: 'Première version',
    expected_version: 0,
  })
  expect(app.status, JSON.stringify(app.body)).toBe(200)

  await press(page.getByTestId('open-repo-profile'))
  await expect(page.getByRole('heading', { level: 1, name: 'Lecture du dépôt' })).toBeVisible()
  await expect(page.getByTestId('rp-source-github')).toContainText('Non disponible')
  await page.getByTestId('rp-source-pick-pasted').check()
  await press(page.getByTestId('rp-next'))
  await page.getByTestId('rp-file-content-0').fill(
    'FROM node:20-alpine\nUSER node\nEXPOSE 3000\nHEALTHCHECK CMD wget -qO- http://localhost:3000/sante || exit 1\n')
  await press(page.getByTestId('rp-add-file'))
  await page.getByTestId('rp-file-path-1').selectOption('.env.example')
  await page.getByTestId('rp-file-content-1').fill('LOG_LEVEL=info\nSMTP_PASSWORD=valeur-a-ne-jamais-montrer\n')
  await press(page.getByTestId('rp-add-file'))
  await page.getByTestId('rp-file-path-2').selectOption('compose.yaml')
  await page.getByTestId('rp-file-content-2').fill([
    'services:', '  web:', '    build: .', '    ports:', '      - "8080:3000"', '    privileged: true',
    '    volumes:', '      - pieces:/srv/pieces', '  db:', '    image: postgres:16', 'volumes:', '  pieces:', '',
  ].join('\n'))
  await press(page.getByTestId('rp-next'))

  // Faits : chacun avec sa source ; aucune valeur reprise ; réglages refusés affichés, jamais repris.
  const facts = page.getByTestId('rp-facts')
  await expect(facts.locator('[data-testid^="rp-fact-container_port-"]')).toContainText('Dockerfile:3')
  await expect(facts.locator('[data-testid^="rp-fact-health_path-"]')).toContainText('/sante')
  await expect(facts.locator('[data-testid^="rp-fact-secret-"]')).toContainText('SMTP_PASSWORD')
  await expect(facts.locator('[data-testid^="rp-fact-dependency-"]')).toContainText('PostgreSQL')
  await expect(page.getByTestId('rp-wizard')).not.toContainText('valeur-a-ne-jamais-montrer')
  await expect(page.getByTestId('rp-infos')).toContainText('Mode privilégié : refusé par Rackloom')
  await expect(page.getByTestId('rp-infos')).toContainText("Port publié sur l'hôte")
  await expectAccessible(page, 'lecture du dépôt, faits')
  await press(page.getByTestId('rp-keep'))
  await expect(page.getByTestId('rp-suggestion')).toContainText('container_port')
  await expect(page.getByTestId('rp-history')).toContainText('compose.yaml')

  // L'assistant de l'application est prérempli ; rien n'est publié sans la comparaison habituelle.
  await press(page.getByTestId('rp-open-app'))
  await expect(page.getByTestId('prefill-banner')).toContainText('Aucune valeur du dépôt')
  await page.getByTestId('app-slug').fill('agenda-web')
  await page.getByTestId('app-title').fill('Agenda (lecture du dépôt)')
  await page.getByTestId('app-image').fill(`registry.demo.invalid/vitrine/agenda:1.0.0@${DIGEST}`)
  await press(page.getByTestId('app-next'))
  await expect(page.getByTestId('app-port')).toHaveValue('3000')
  await expect(page.getByTestId('app-health')).toHaveValue('/sante')

  // Dossier de dépôts : assistant guidé, instantané, rendu calculé par le serveur.
  await page.goto('/projets/vitrine')
  await press(page.getByTestId('open-repos'))
  await expect(page.getByRole('heading', { level: 1, name: 'Dépôts GitHub standardisés' })).toBeVisible()
  await expect(page.getByTestId('repos-creation')).toContainText('non disponible')
  await press(page.getByTestId('repos-add'))
  await page.getByTestId('repos-org-0').selectOption('equipe-web')
  await page.getByTestId('repos-name-0').fill('vitrine-agenda')
  await press(page.getByTestId('repos-next'))
  await page.getByTestId('repos-app-0').selectOption('agenda')
  await page.getByTestId('repos-env-0').selectOption('dev')
  await press(page.getByTestId('repos-next'))
  await expect(page.getByTestId('repos-snapshot-banner')).toContainText('Premier dossier de dépôts')
  await expect(page.getByTestId('repos-preview-rendered')).toContainText('equipe-web/vitrine-agenda')
  await expectAccessible(page, 'dossier de dépôts, comparaison')
  await page.getByTestId('repos-reason').fill('Dépôt de l’agenda')
  await press(page.getByTestId('repos-publish'))
  await expect(page.getByTestId('repos-notice')).toContainText('Version 1 publiée')
  const row = page.getByTestId('repo-row-vitrine-agenda')
  await expect(row).toContainText('app-conteneur@1.0.0')
  await expect(row).toContainText('Prêt')
  await expect(page.getByTestId('repo-settings')).toContainText('approbations requises')
  await press(page.getByTestId('repo-file-.github/workflows/rackloom.yml'))
  await expect(page.getByTestId('repo-file-view')).toContainText('id-token: write')
  await expect(page.getByTestId('repo-file-view')).toContainText('/api/v1/ci/apps/agenda/deliveries')
  await expect(page.getByTestId('repo-values')).toContainText('fiche projet')

  // Archive reproductible du dossier rendu.
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    press(page.getByTestId('repo-download-vitrine-agenda')),
  ])
  expect(download.suggestedFilename()).toBe('vitrine-agenda-rackloom.tar.gz')

  // Un champ technique est refusé, même par l'API.
  const locked = await api(page, 'POST', '/projects/vitrine/repos/preview', {
    declaration: {
      repositories: [{
        name: 'vitrine-agenda', organization: 'equipe-web', template: 'app-conteneur@1.0.0', app: 'agenda',
        environment: 'dev', visibility: 'public',
      }],
    },
  })
  expect(locked.status).toBe(422)
  expect(locked.body.code).toBe('locked_field')

  // Confiance CI préremplie depuis le dossier, publiée dans l'assistant habituel.
  await press(page.getByTestId('repo-trust-vitrine-agenda'))
  await expect(page.getByTestId('prefill-banner')).toContainText('dossier de dépôts')
  await expect(page.getByTestId('ci-repo-0')).toHaveValue('equipe-web/vitrine-agenda')
  await press(page.getByTestId('ci-next'))
  await expect(page.getByTestId('ci-app-0-agenda')).toBeChecked()
  await press(page.getByTestId('ci-next'))
  await page.getByTestId('ci-reason').fill('Pipeline du dépôt de l’agenda')
  await press(page.getByTestId('ci-publish'))
  await expect(page.getByTestId('ci-notice')).toContainText('Version 1 publiée')
  await page.goto('/projets/vitrine/depots')
  await expect(page.getByTestId('repo-row-vitrine-agenda')).toContainText('Déclarée')
  await expectAccessible(page, 'dossier de dépôts publié')
})
