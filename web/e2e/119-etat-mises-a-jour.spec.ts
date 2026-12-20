/**
 * ADR-0023, vague 4b : état des serveurs et des conteneurs d'infrastructure, dérive continue, mises à jour.
 * T04 : seule une lecture réelle et récente vaut « Conforme » ou « Écart ». Pour exercer la règle à chaque
 * exécution (sans dépendre de ce que les parcours précédents ont laissé), le test plante un hôte d'applications
 * de démonstration dans Vitrine et des lectures datées : simulée, réelle périmée (27 h), indisponible, réelle
 * récente. Il vérifie le badge, la date, la source, la preuve et la fraîcheur de chacune, l'absence de
 * « Remettre en conformité » hors écart réel, et que le tableau de bord compte les mêmes écarts que l'écran
 * d'état. Alice règle ensuite la vérification continue, passe le socle en automatique puis en manuel ; Bruno
 * (approbateur) lit l'état sans pouvoir agir. L'hôte planté est abandonné en fin de parcours.
 */
import { api, compose, expect, expectAccessible, login, logout, press, setAssistant, test } from './helpers'

const SHOTS = process.env.RACKLOOM_SHOTS
const TRAEFIK_LATEST = 'docker.io/library/traefik:latest'

async function shot(page: import('@playwright/test').Page, name: string) {
  if (!SHOTS) return
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

function sql(statement: string): string {
  return compose(
    'exec', '-T', 'postgres',
    'psql', '-U', 'rackloom_owner', '-d', 'rackloom', '-v', 'ON_ERROR_STOP=1', '-qAt', '-c', statement,
  ).trim()
}

/** Hôte d'applications de démonstration (docker-host 1.0.0) adossé au premier déploiement actif de Vitrine. */
function plantHost(): string {
  return sql(`
    WITH src AS (
      SELECT d.* FROM deployments d JOIN projects p ON p.id = d.project_id
      WHERE p.slug = 'vitrine' AND d.status = 'active' ORDER BY d.created_at LIMIT 1
    ), st AS (
      INSERT INTO stacks (id, slug, project_id, environment_id, backend_kind, backend_ref)
      SELECT gen_random_uuid(), 'e2e-t04-' || substr(md5(random()::text), 1, 12), project_id, environment_id,
             'local_demo', 'e2e-t04' FROM src
      RETURNING id
    )
    INSERT INTO deployments (id, project_id, environment_id, template_slug, template_version_id, stack_id,
                             created_by_change_id, owner_id, status, service_status, instances)
    SELECT gen_random_uuid(), src.project_id, src.environment_id, 'docker-host', t.id, st.id,
           src.created_by_change_id, src.owner_id, 'active', 'ready',
           '[{"name": "vit-e2e-t04-01", "vcpu": 2, "memory_mb": 4096, "disk_gb": 40}]'::jsonb
    FROM src, st, template_versions t WHERE t.slug = 'docker-host' AND t.version = '1.0.0'
    RETURNING id;`)
}

/** Lecture des conteneurs d'infrastructure, Traefik remplacé à la main par une autre image. */
function plantInfraReading(dep: string, docker: string, opts: { simulated: boolean; hoursAgo: number }) {
  const observed = JSON.stringify({
    components: [
      { slug: 'docker', state: 'running', image: docker, restarts: 0 },
      { slug: 'traefik', state: 'running', image: TRAEFIK_LATEST, restarts: 0 },
    ],
  })
  sql(`
    INSERT INTO infra_observations (id, project_id, deployment_id, observed, simulated, source)
    SELECT gen_random_uuid(), d.project_id, d.id,
           '${observed}'::jsonb || jsonb_build_object('template_version_id', d.template_version_id::text,
             'read_at', to_char((now() - interval '${opts.hoursAgo} hours') AT TIME ZONE 'UTC',
                                'YYYY-MM-DD"T"HH24:MI:SS"+00:00"')),
           ${opts.simulated}, '${opts.simulated ? 'simulated' : 'ssh-discovery'}'
    FROM deployments d WHERE d.id = '${dep}';`)
}

/** Lecture de dérive d'un serveur : écart sur les vCPU, datée de `hoursAgo` heures, ou indisponible. */
function plantServerScan(dep: string, status: 'drift' | 'observation_unavailable', hoursAgo: number) {
  sql(`
    WITH s AS (
      INSERT INTO drift_scans (id, project_id, deployment_id, status, source, started_at, finished_at, summary)
      SELECT gen_random_uuid(), project_id, id, '${status}', 'system', now(),
             now() - interval '${hoursAgo} hours', '{"finding_count": 1, "host_count": 1, "compared": 1}'::jsonb
      FROM deployments WHERE id = '${dep}'
      RETURNING id, project_id, deployment_id
    )
    INSERT INTO drift_findings (id, scan_id, project_id, deployment_id, resource_name, attribute, expected,
                                observed, source, detected_at, kind)
    SELECT gen_random_uuid(), s.id, s.project_id, s.deployment_id,
           ${status === 'drift' ? `'vit-e2e-t04-01', 'vcpu', '2', '4', 'outside_rackloom'` : `'*', 'inventory', NULL, NULL, 'vcenter'`},
           now(), '${status === 'drift' ? 'drift' : 'observation_unavailable'}' FROM s;`)
}

test.beforeAll(async () => setAssistant('fake', 'nominal'))

test('État du parc : seule une lecture réelle et récente vaut « Conforme » ou « Écart »', async ({ page }) => {
  test.setTimeout(240_000)
  const dep = plantHost()
  expect(dep, 'hôte d’applications planté dans Vitrine').toMatch(/^[0-9a-f-]{36}$/)
  try {
    await login(page, 'alice')
    await page.goto('/projets/vitrine')
    await press(page.getByTestId('open-fleet'))
    await expect(page).toHaveURL(/\/projets\/vitrine\/etat/)
    await expect(page.getByTestId('fleet-rule')).toContainText('26 heures')
    const host = page.getByTestId(`fleet-host-${dep}`)
    const traefik = page.getByTestId(`fleet-comp-status-${dep}-traefik`)
    const server = page.getByTestId(`fleet-server-status-${dep}`)
    await expect(traefik).toHaveText('Non observé')
    await expect(server).toHaveText('Non observé')
    const fleet = async () => (await api(page, 'GET', '/projects/vitrine/fleet')).body
    const docker = (await fleet()).infra.find((h: any) => h.deployment_id === dep)
      .components.find((c: any) => c.slug === 'docker').image
    const dashboardDrift = async () =>
      (await api(page, 'GET', '/dashboard')).body.projects.find((p: any) => p.slug === 'vitrine').drift

    // 1. Lecture simulée qui diffère du catalogue : « Simulé », jamais « Écart », ni comptée ni corrigeable.
    const before = (await fleet()).summary.drift
    plantInfraReading(dep, docker, { simulated: true, hoursAgo: 0 })
    await page.reload()
    await expect(traefik).toHaveText('Simulé')
    await expect(page.getByTestId(`fleet-comp-status-${dep}-docker`)).toHaveText('Simulé')
    await expect(host).toContainText('Différence lue, sans valeur d’écart')
    await expect(host).toContainText('Lecture simulée')
    await expect(host).not.toContainText('Remettre en conformité')
    await expect(host.locator('.badge', { hasText: /^(Conforme|Écart)$/ })).toHaveCount(0)
    await expect(page.getByTestId('fleet-sum-drift')).toContainText(String(before))
    expect(await dashboardDrift()).toBe(before)
    await press(page.getByTestId('coach-ask-lecture'))
    await expect(page.getByTestId('coach-turn')).toContainText('Conseil consigné')
    await shot(page, '01-etat-du-parc')
    await expectAccessible(page, 'état et mises à jour')

    // 2. Lecture réelle de 27 heures : « Lecture périmée », datée, source et fraîcheur affichées.
    plantInfraReading(dep, docker, { simulated: false, hoursAgo: 27 })
    plantServerScan(dep, 'drift', 27)
    await page.reload()
    await expect(traefik).toHaveText('Lecture périmée')
    await expect(server).toHaveText('Lecture périmée')
    await expect(host).toContainText('Découverte SSH')
    await expect(host).toContainText('Périmée (plus de 26 h)')
    await expect(page.getByTestId(`fleet-server-reading-${dep}`)).toContainText('ressource de labo')
    await expect(page.getByTestId(`fleet-server-${dep}`)).not.toContainText('Remettre en conformité')
    await expect(host).not.toContainText('Remettre en conformité')
    await expect(page.getByTestId('fleet-sum-drift')).toContainText(String(before))
    expect(await dashboardDrift()).toBe(before)

    // 3. Lecture impossible : « Observation indisponible », motif affiché, rien de compté.
    plantServerScan(dep, 'observation_unavailable', 0)
    await page.reload()
    await expect(server).toHaveText('Observation indisponible')
    await expect(page.getByTestId(`fleet-server-reading-${dep}`)).toContainText('inventaire vCenter indisponible')

    // 4. Lecture réelle récente qui diffère : « Écart », compté, et le même nombre au tableau de bord.
    plantInfraReading(dep, docker, { simulated: false, hoursAgo: 0 })
    await page.reload()
    await expect(traefik).toHaveText('Écart')
    await expect(page.getByTestId(`fleet-comp-status-${dep}-docker`)).toHaveText('Conforme')
    const real = (await fleet()).summary.drift
    expect(real).toBe(before + 1)
    await expect(page.getByTestId('fleet-sum-drift')).toContainText(String(real))
    expect(await dashboardDrift()).toBe(real)

    // Vérification continue : réglée avec un motif, puis désactivée en fin de parcours.
    await page.getByTestId('fleet-interval').selectOption('360')
    await page.getByTestId('fleet-checks-reason').fill('Repérer les modifications faites hors Rackloom')
    await press(page.getByTestId('fleet-checks-save'))
    await expect(page.getByTestId('fleet-notice')).toContainText('toutes les 6 heures')
    await press(page.getByTestId('fleet-check-now'))
    await expect(page.getByTestId('fleet-notice')).toContainText('Rien n\'est corrigé')

    // Socle de l'hôte : passage en automatique (l'approbation reste humaine), puis retour en manuel.
    await expect(page.getByTestId(`fleet-comp-${dep}-traefik`)).toContainText('traefik')
    await press(page.getByTestId(`fleet-mode-${dep}`))
    await expect(page.getByTestId('fleet-action')).toContainText('L’approbation reste humaine')
    await page.getByTestId('fleet-action-reason').fill('Suivre les correctifs du socle')
    await press(page.getByTestId('coach-ask-action'))
    await expect(page.getByTestId('fleet-action').getByTestId('coach-turn')).toContainText('Conseil consigné')
    await shot(page, '02-socle-automatique')
    await press(page.getByTestId('fleet-action-confirm'))
    await expect(page.getByTestId(`fleet-policy-${dep}`)).toContainText('automatiques')
    await host.scrollIntoViewIfNeeded()
    if (SHOTS) await host.screenshot({ path: `${SHOTS}/03-hote-traefik.png` })
    await press(page.getByTestId(`fleet-mode-${dep}`))
    await page.getByTestId('fleet-action-reason').fill('Retour au mode manuel')
    await press(page.getByTestId('fleet-action-confirm'))
    await expect(page.getByTestId(`fleet-policy-${dep}`)).toContainText('manuelles')

    await page.getByTestId('fleet-interval').selectOption('0')
    await page.getByTestId('fleet-checks-reason').fill('Fin du parcours de test')
    await press(page.getByTestId('fleet-checks-save'))
    await expect(page.getByTestId('fleet-notice')).toContainText('désactivée')

    // Bruno (approbateur) lit l'état et les lectures, sans action possible.
    await logout(page)
    await login(page, 'bruno')
    await page.goto('/projets/vitrine/etat')
    await expect(page.getByTestId('fleet-servers')).toBeVisible()
    // La vérification lancée plus haut a pu relire l'hôte en simulé : jamais « Conforme » pour autant.
    await expect(traefik).toHaveText(/^(Écart|Simulé)$/)
    await expect(page.getByTestId('fleet-check-now')).toHaveCount(0)
    await expect(page.locator('[data-testid^="fleet-mode-"]')).toHaveCount(0)
    await expect(page.getByText('Remettre en conformité…')).toHaveCount(0)
  } finally {
    sql(`UPDATE deployments SET status = 'abandoned' WHERE id = '${dep}';`)
  }
})

test('État et mises à jour sur mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'alice')
  await page.goto('/projets/vitrine/etat')
  await expect(page.getByTestId('fleet-summary')).toBeVisible()
  await shot(page, '05-mobile-etat')
  await expectAccessible(page, 'état et mises à jour, mobile')
})
