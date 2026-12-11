import { execFileSync, spawnSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import AxeBuilder from '@axe-core/playwright'
import { test as base, expect, request, type Locator, type Page } from '@playwright/test'

export const ROOT = fileURLToPath(new URL('../..', import.meta.url))
export const D1 = 'Je veux une VM Ubuntu de test avec Nginx'

// Curseur visible dans les vidéos ; il ne capte aucun clic.
export const test = base.extend({
  page: async ({ page }, use) => {
    await page.addInitScript(() => {
      const install = () => {
        if (document.getElementById('__pw_cursor')) return
        const c = document.createElement('div')
        c.id = '__pw_cursor'
        c.setAttribute('aria-hidden', 'true')
        Object.assign(c.style, {
          position: 'fixed', left: '-40px', top: '-40px', width: '18px', height: '18px', borderRadius: '50%',
          border: '2px solid #c2185b', background: 'rgba(194, 24, 91, 0.25)', pointerEvents: 'none',
          zIndex: '2147483647', transform: 'translate(-50%, -50%)', transition: 'left 80ms linear, top 80ms linear',
        })
        document.documentElement.appendChild(c)
        window.addEventListener('mousemove', (e) => {
          c.style.left = `${e.clientX}px`
          c.style.top = `${e.clientY}px`
        }, true)
      }
      if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install)
      else install()
    })
    await use(page)
  },
})
export { expect }

export function password(who: string): string {
  const lines = readFileSync(`${ROOT}.lab/demo-credentials.txt`, 'utf8').split('\n')
  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith('#')) continue
    const [email, pw] = trimmed.split(/\s+/)
    // F35 : jetons Bearer (`bearer:…`) ne sont pas des mots de passe de connexion.
    if (email === `${who}@demo.invalid` && pw && !pw.startsWith('bearer:')) return pw
  }
  throw new Error(`identité de démonstration absente : ${who}`)
}

/** Active un contrôle au clavier : survol (curseur visible), focus, puis touche. */
export async function press(loc: Locator, key = 'Enter'): Promise<void> {
  await loc.scrollIntoViewIfNeeded()
  await loc.hover()
  await loc.focus()
  await loc.press(key)
}

export async function typeInto(loc: Locator, text: string): Promise<void> {
  await loc.hover()
  await loc.focus()
  await loc.pressSequentially(text, { delay: 20 })
}

export async function login(page: Page, who: string): Promise<void> {
  // Relance courte sur ERR_NETWORK_CHANGED (flocon CI / bascule réseau locale).
  let lastErr: unknown
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      await page.goto('/connexion', { waitUntil: 'domcontentloaded' })
      lastErr = undefined
      break
    } catch (err) {
      lastErr = err
      const msg = String(err)
      if (!msg.includes('ERR_NETWORK_CHANGED') && !msg.includes('ERR_CONNECTION_REFUSED')) throw err
      await page.waitForTimeout(500 * (attempt + 1))
    }
  }
  if (lastErr) throw lastErr
  await typeInto(page.getByLabel('Adresse e-mail'), `${who}@demo.invalid`)
  await page.getByLabel('Mot de passe').fill(password(who))
  await page.getByLabel('Mot de passe').press('Enter')
  await expect(page.getByRole('heading', { level: 1, name: /Bonjour/ })).toBeVisible()
  // F12 : preuve fraîche pour actions sensibles (approuver, geler, secrets).
  const stepped = await api(page, 'POST', '/auth/reauth', { password: password(who) })
  expect(stepped.status, JSON.stringify(stepped.body)).toBe(200)
}

export async function logout(page: Page): Promise<void> {
  await press(page.getByRole('button', { name: 'Se déconnecter' }))
  await expect(page).toHaveURL(/\/connexion/)
}

/** Aucune violation axe sérieuse ou critique (T30). */
export async function expectAccessible(page: Page, where: string): Promise<void> {
  const res = await new AxeBuilder({ page }).exclude('#__pw_cursor').analyze()
  const bad = res.violations.filter(v => v.impact === 'serious' || v.impact === 'critical')
  expect(bad.map(v => `${v.id} (${v.impact}) : ${v.help} — ${v.nodes.map(n => n.target.join(' ')).join(' | ')}`),
    `axe sur ${where}`).toEqual([])
}

/** Appel direct à l'API avec la session du navigateur (comme un client qui contournerait l'UI). */
export async function api(page: Page, method: 'GET' | 'POST' | 'PUT', path: string, data?: unknown) {
  const origin = new URL(page.url()).origin
  const session = await (await page.request.get(`${origin}/api/v1/session`)).json()
  const r = await page.request.fetch(`${origin}/api/v1${path}`, {
    method,
    data,
    headers: { 'X-CSRF-Token': session.csrf_token, Origin: origin, 'Idempotency-Key': randomUUID() },
  })
  return { status: r.status(), body: await r.json().catch(() => null) }
}

export function compose(...args: string[]): string {
  const files = ['compose/compose.yaml', 'compose/compose.demo.yaml', 'compose/compose.oidc.yaml']
  if (process.env.RACKLOOM_COMPOSE_EXTRA) files.push(process.env.RACKLOOM_COMPOSE_EXTRA)
  return execFileSync('docker', ['compose', ...files.flatMap(f => ['-f', f.startsWith('/') ? f : `${ROOT}${f}`]), ...args],
    { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] })
}

export function inDays(days: number): string {
  const d = new Date(Date.now() + days * 86_400_000)
  return d.toLocaleDateString('sv-SE', { timeZone: 'Europe/Paris' })
}

export const BASE = process.env.RACKLOOM_E2E_URL || 'https://localhost:8443'
export const LOCKED = 'Ce réglage est déterminé par le profil de service.'

export type Session = {
  call: (method: 'GET' | 'POST' | 'PUT', path: string, data?: unknown) => Promise<{ status: number; body: any }>
  dispose: () => Promise<void>
}

/** Session API indépendante du navigateur (son propre jar de cookies), vérification TLS active. */
export async function session(who: string): Promise<Session> {
  const ctx = await request.newContext({ baseURL: BASE, extraHTTPHeaders: { Origin: BASE } })
  const r = await ctx.post('/api/v1/auth/login', { data: { email: `${who}@demo.invalid`, password: password(who) } })
  expect(r.status(), `connexion ${who}`).toBe(200)
  let csrf = (await r.json()).csrf_token
  // F12 : step-up immédiat pour les recettes qui approuvent ou gèlent via l'API.
  const up = await ctx.fetch('/api/v1/auth/reauth', {
    method: 'POST',
    data: { password: password(who) },
    headers: { 'X-CSRF-Token': csrf, 'Idempotency-Key': randomUUID() },
  })
  expect(up.status(), `reauth ${who}`).toBe(200)
  return {
    async call(method, path, data) {
      const res = await ctx.fetch(`/api/v1${path}`, {
        method, data, headers: { 'X-CSRF-Token': csrf, 'Idempotency-Key': randomUUID() },
      })
      return { status: res.status(), body: await res.json().catch(() => null) }
    },
    dispose: () => ctx.dispose(),
  }
}

export async function setAssistant(adapter: string, scenario = 'nominal'): Promise<void> {
  const admin = await session('admin')
  const r = await admin.call('PUT', '/admin/assistant', { adapter, scenario })
  await admin.dispose()
  expect(r.status, JSON.stringify(r.body)).toBe(200)
}

export function need(extra: Record<string, unknown> = {}, inputs: Record<string, unknown> = {}) {
  return {
    schema: 'rackloom.need/v1', service: { template: 'ubuntu-web' }, environment: null, confirm_production: false,
    inputs: { lifetime_until: inDays(14), ...inputs }, ...extra,
  }
}

/** Demande déposée par l'API jusqu'au plan prêt (préparation de scénario). */
export async function planViaApi(s: Session, project: string, title: string) {
  const change = (await s.call('POST', `/projects/${project}/changes`, { title })).body
  const v = await s.call('POST', `/changes/${change.id}/versions`, { need: need(), base_version_no: 0, source: 'webui' })
  expect(v.status, JSON.stringify(v.body)).toBe(200)
  expect((await s.call('POST', `/changes/${change.id}/submit`, { revision_no: v.body.revision_no })).status).toBe(200)
  let view: any
  await expect.poll(async () => (view = (await s.call('GET', `/changes/${change.id}`)).body).state,
    { timeout: 180_000, intervals: [1000] }).toMatch(/^(plan_ready|plan_failed|resolution_blocked|needs_info|cancelled|succeeded)$/)
  if (view.state !== 'plan_ready') {
    // Diagnostic d'un échec de plan : jobs et événements de la demande (codes et messages, sans secret).
    const jobs = (await s.call('GET', `/changes/${change.id}/jobs`)).body ?? []
    const events = (await s.call('GET', `/changes/${change.id}/events`)).body ?? []
    const detail = {
      jobs: jobs.map((j: any) => ({ kind: j.kind, state: j.state, blocked: j.blocked_reason, steps: j.steps })),
      events: events.filter((e: any) => e.severity !== 'info').map((e: any) => ({ type: e.type, data: e.data })),
    }
    expect(view.state, `${title} : ${JSON.stringify(detail)}`).toBe('plan_ready')
  }
  return view
}

/** Client CI réel (`rackloom ci submit`) lancé depuis l'hôte, CA locale vérifiée. */
export function ciSubmit(who: string, project: string, body: unknown): { code: number; out: string } {
  const dir = mkdtempSync(join(tmpdir(), 'rackloom-ci-'))
  try {
    writeFileSync(join(dir, 'pw'), password(who), { mode: 0o600 })
    writeFileSync(join(dir, 'need.json'), JSON.stringify(body))
    const res = spawnSync(process.env.RACKLOOM_UV || 'uv', ['run', '--project', `${ROOT}backend`, 'rackloom', 'ci', 'submit',
      '--url', BASE, '--ca', `${ROOT}.lab/ca.crt`, '--email', `${who}@demo.invalid`, '--password-file', join(dir, 'pw'),
      '--project', project, '--need', join(dir, 'need.json')], { encoding: 'utf8' })
    return { code: res.status ?? -1, out: `${res.stdout}${res.stderr}` }
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}

/** Retire ou rétablit un octroi par la commande d'exploitation (conteneur cli). */
export function grants(action: 'revoke' | 'restore', project: string, environment: string, kind: string): string {
  return compose('run', '--rm', 'cli', 'grants', action, '--project', project, '--environment', environment,
    '--kind', kind, '--reason', `Démonstration ${action === 'revoke' ? 'D4 : retrait' : 'D4 : rétablissement'}`)
}

/** Bruno ouvre la demande depuis son accueil et approuve l'empreinte affichée. */
export async function approveAsBruno(page: Page, ref: string): Promise<void> {
  await logout(page)
  await login(page, 'bruno')
  await press(page.getByRole('link', { name: new RegExp(ref) }).first())
  await expect(page.getByTestId('plan-panel')).toBeVisible()
  await press(page.getByTestId('approve'))
  await expect(page.getByText('Plan approuvé : exécution du plan approuvé.')).toBeVisible()
}

/** Étape 1 au clavier par le formulaire seul : service, date de fin ; le reste vient des défauts. */
export async function describeByForm(page: Page, days = 14): Promise<void> {
  await press(page.getByRole('radio', { name: /Serveur web Ubuntu/ }), 'Space')
  const until = page.getByLabel(/Date de fin/)
  await until.hover()
  await until.fill(inDays(days))
  await press(page.getByTestId('continue'))
  await expect(page.getByTestId('review')).toBeVisible()
}

export async function waitState(page: Page, label: string | RegExp, timeout = 180_000): Promise<void> {
  await expect(page.getByTestId('change-state')).toHaveText(label, { timeout })
}
