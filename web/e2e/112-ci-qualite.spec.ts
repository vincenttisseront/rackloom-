/**
 * ADR-0022, vague 4 : CI sans secret long (DP13) et porte de qualité (DP16).
 * L'administrateur déclare un émetteur OIDC (clés publiques, comparaison avec l'instantané) et une
 * source d'analyse (jeton montré une fois). Chloé (Compta) déclare la confiance CI de son projet dans
 * l'assistant guidé. Un jeton OIDC signé par la clé de test est échangé contre une session courte ;
 * un jeton d'une autre branche est refusé sans motif pour la CI, le motif est visible dans le projet.
 */
import { createPrivateKey, generateKeyPairSync, randomUUID, sign } from 'node:crypto'
import { expect, test } from '@playwright/test'
import { api, expectAccessible, login, logout, press } from './helpers'

const ISSUER = 'https://ci-e2e.demo.invalid'
const { publicKey, privateKey } = generateKeyPairSync('rsa', { modulusLength: 2048 })
const JWK = { ...publicKey.export({ format: 'jwk' }), kid: 'e2e-1', use: 'sig', alg: 'RS256' }
const b64 = (v: unknown) => Buffer.from(JSON.stringify(v)).toString('base64url')

function oidcToken(claims: Record<string, unknown>): string {
  const now = Math.floor(Date.now() / 1000)
  const head = b64({ alg: 'RS256', kid: 'e2e-1', typ: 'JWT' })
  const body = b64({ iss: ISSUER, aud: 'rackloom', iat: now, nbf: now, exp: now + 300, jti: randomUUID(), sha: 'f'.repeat(40), ...claims })
  const sig = sign('RSA-SHA256', Buffer.from(`${head}.${body}`), createPrivateKey(privateKey.export({ type: 'pkcs8', format: 'pem' })))
  return `${head}.${body}.${sig.toString('base64url')}`
}

test('CI sans secret long : émetteur, confiance du projet, échange et refus consigné', async ({ page }) => {
  test.setTimeout(180_000)
  await login(page, 'admin')
  await page.goto('/admin/ci')
  await expect(page.getByRole('heading', { level: 1, name: 'Intégration continue et analyse' })).toBeVisible()

  // Émetteur : modèle, URL, audience ; puis clés publiques ; puis instantané et comparaison.
  await press(page.getByTestId('ci-issuer-new'))
  await page.getByTestId('ci-issuer-preset').selectOption('github-actions')
  await page.getByTestId('ci-issuer-slug').fill('ci-e2e')
  await page.getByTestId('ci-issuer-title').fill('CI de recette')
  await page.getByTestId('ci-issuer-url').fill(ISSUER)
  await press(page.getByTestId('ci-issuer-next'))
  await page.getByTestId('ci-issuer-jwks').fill(JSON.stringify({ keys: [{ ...JWK, d: 'refusee' }] }))
  await press(page.getByTestId('ci-issuer-next'))
  await expect(page.getByTestId('admin-ci-error')).toContainText('clé privée refusée')
  await page.getByTestId('ci-issuer-jwks').fill(JSON.stringify({ keys: [JWK] }))
  await press(page.getByTestId('ci-issuer-next'))
  await expect(page.getByTestId('ci-issuer-snapshot')).toContainText('Nouvel émetteur')
  await expect(page.getByTestId('ci-issuer-compare')).toContainText('Clé e2e-1')
  await expectAccessible(page, 'émetteur CI, comparaison')
  await page.getByTestId('ci-issuer-reason').fill('CI de recette')
  await press(page.getByTestId('ci-issuer-publish'))
  await expect(page.getByTestId('admin-ci-notice')).toContainText('version 1 publiée')
  await expect(page.getByTestId('ci-issuer-ci-e2e')).toContainText('e2e-1')

  // Source d'analyse : le jeton n'est montré qu'une fois.
  await page.getByTestId('quality-source-slug').fill('scanoria-e2e')
  await page.getByTestId('quality-source-reason').fill('Analyse des images de recette')
  await press(page.getByTestId('quality-source-create'))
  await expect(page.getByTestId('quality-token')).toContainText('rlq_')

  // Chloé : une application à elle (110 a déjà publié « notes »), puis la confiance CI dans l'assistant.
  await logout(page)
  await login(page, 'chloe')
  await page.goto('/projets/compta')
  const app = await api(page, 'POST', '/projects/compta/apps', {
    slug: 'frais',
    definition: {
      title: 'Frais de mission',
      image: `registry.demo.invalid/compta/frais:2.0.0@sha256:${'e'.repeat(64)}`,
      container_port: 8080,
      exposure: 'none',
      size: 'small',
    },
    reason: 'Première version',
    expected_version: 0,
  })
  expect(app.status).toBe(200)
  await press(page.getByTestId('open-ci'))
  await expect(page.getByRole('heading', { level: 1, name: 'Intégration continue' })).toBeVisible()
  await expect(page.getByTestId('ci-current')).toContainText('Aucune confiance publiée')
  await press(page.getByTestId('ci-add'))
  await page.getByTestId('ci-issuer-0').selectOption('ci-e2e')
  await page.getByTestId('ci-repo-0').fill('compta/notes')
  await page.getByTestId('ci-refs-0').fill('refs/heads/main\nrefs/tags/v*')
  await press(page.getByTestId('ci-next'))
  await page.getByTestId('ci-app-0-frais').check()
  await page.getByTestId('ci-env-0-dev').check()
  await press(page.getByTestId('ci-next'))
  await expect(page.getByTestId('ci-snapshot-banner')).toContainText('Première confiance CI')
  await expect(page.getByTestId('ci-compare')).toContainText('compta/notes')
  await expectAccessible(page, 'confiance CI, comparaison')
  await page.getByTestId('ci-reason').fill('Pipeline des notes de frais')
  await press(page.getByTestId('ci-publish'))
  await expect(page.getByTestId('ci-notice')).toContainText('Version 1 publiée')
  await expect(page.getByTestId('ci-workflow')).toContainText('id-token: write')

  // La CI échange son jeton : session courte ; une autre branche est refusée sans motif.
  const ok = await api(page, 'POST', '/ci/oidc/exchange', {
    project: 'compta', token: oidcToken({ repository: 'compta/notes', ref: 'refs/heads/main' }),
  })
  expect(ok.status).toBe(200)
  expect(ok.body.access_token).toMatch(/^rlci_/)
  expect(ok.body.apps).toEqual(['frais'])
  const refused = await api(page, 'POST', '/ci/oidc/exchange', {
    project: 'compta', token: oidcToken({ repository: 'compta/notes', ref: 'refs/heads/feature' }),
  })
  expect(refused.status).toBe(401)
  expect(refused.body).toEqual({ code: 'ci_token_refused', message: 'jeton CI refusé' })
  await page.reload()
  await expect(page.getByTestId('ci-sessions')).toContainText('refs/heads/main')
  await expect(page.getByTestId('ci-refusal-ref_not_trusted')).toContainText('branche ou étiquette non autorisée')
  await expectAccessible(page, 'intégration continue, activité')
})
