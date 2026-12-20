<script setup lang="ts">
// Tableau de bord (ADR-0023, vague 5a, évolution 13). Lecture seule, limitée aux projets de la personne :
// chaque chiffre mène à la page où l'on agit. L'administrateur de plateforme y voit aussi l'inventaire et la
// capacité (sans donnée projet).
const api = useApi()
const data = ref<any | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    data.value = await api.get('/dashboard')
  } catch (e) {
    error.value = errorText(e)
  }
})

const STAGE_SHORT: Record<string, string> = {
  to_complete: 'À compléter', to_approve: 'À approuver', approved: 'Approuvées', running: 'En cours', attention: 'À examiner',
}
const STAGE_TONE: Record<string, string> = {
  to_complete: 'neutral', to_approve: 'warn', approved: 'info', running: 'sim', attention: 'bad',
}
const SERVICE: Record<string, [string, string]> = {
  ready: ['Prêts', 'ok'], created_not_ready: ['Pas encore prêts', 'warn'], failed: ['En échec', 'bad'],
  verification_unavailable: ['Vérification indisponible', 'warn'], unknown: ['Inconnus', 'dim'],
}
const SERVICE_ORDER = ['ready', 'created_not_ready', 'verification_unavailable', 'failed', 'unknown']

const observed = computed(() => {
  const t = data.value?.totals
  if (!t) return []
  const codes: string[] = []
  if (t.drift) codes.push('drift')
  if (t.updates) codes.push('update_available')
  return codes
})

// Tout ce qui attend quelqu'un, du plus grave au moins grave : on commence par là.
const todo = computed(() => {
  const d = data.value
  if (!d) return []
  const items: { label: string; href: string; tone: string; project?: string }[] = []
  if (d.mine.actions) items.push({ label: `${d.mine.actions} action(s) attendent votre décision`, href: '/', tone: 'warn' })
  for (const p of d.projects) {
    for (const a of p.attention) items.push({ ...a, project: p.name })
  }
  const rank: Record<string, number> = { bad: 0, warn: 1 }
  return items.sort((a, b) => (rank[a.tone] ?? 2) - (rank[b.tone] ?? 2))
})

const pipeline = computed(() => (data.value?.pipeline || []).map((g: any) => ({
  key: g.key, label: STAGE_SHORT[g.key] || g.label, count: g.count, tone: STAGE_TONE[g.key] || 'neutral',
  href: g.key === 'to_approve' || g.key === 'to_complete' ? '/' : undefined,
})))
const openChanges = computed(() => pipeline.value.reduce((n: number, s: any) => n + s.count, 0))

function serviceSegments(service: Record<string, number>) {
  const keys = [...SERVICE_ORDER, ...Object.keys(service).filter(k => !SERVICE_ORDER.includes(k))]
  return keys.filter(k => service[k] != null).map(k => ({
    key: k, label: SERVICE[k]?.[0] || k, count: service[k] || 0, tone: SERVICE[k]?.[1] || 'dim',
  }))
}
const services = computed(() => serviceSegments(data.value?.services || {}))
const ready = computed(() => data.value?.services?.ready || 0)

const activity = computed<any[]>(() => data.value?.activity || [])
// « Réussie » = aucune étape simulée (classement du serveur) ; les demandes terminées en simulation sont à part
// et n'entrent pas dans le taux de réussite.
const sim = (d: any) => d.simulated || 0
const peak = computed(() => Math.max(1, ...activity.value.map((d: any) => d.succeeded + sim(d) + d.failed)))
const weekSimulated = computed(() => data.value?.totals.week_simulated || 0)
// T03 : le taux vient du serveur (réussites réelles sur réussites réelles et échecs), jamais recalculé ici.
const successRate = computed<number | null>(() => data.value?.totals.week_success_rate ?? null)
const activityLabel = computed(() => {
  const s = activity.value.reduce((n: number, d: any) => n + d.succeeded, 0)
  const m = activity.value.reduce((n: number, d: any) => n + sim(d), 0)
  const f = activity.value.reduce((n: number, d: any) => n + d.failed, 0)
  return `Demandes terminées sur 14 jours : ${s} réussie(s), ${m} terminée(s) en simulation, ${f} en échec`
})
const BAR_W = 14
const GAP = 6
const CHART_H = 64
function barY(n: number) { return CHART_H - (n * CHART_H) / peak.value }
function shortDay(iso: string) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(`${iso}T12:00:00Z`))
}

const platform = computed(() => data.value?.platform)
const inv = computed(() => platform.value?.inventory)
const power = computed(() => {
  const p = inv.value?.power || {}
  return [
    { key: 'on', label: 'Allumées', count: p.poweredOn || 0, tone: 'ok' },
    { key: 'off', label: 'Éteintes', count: p.poweredOff || 0, tone: 'dim' },
    { key: 'susp', label: 'Suspendues', count: p.suspended || 0, tone: 'warn' },
  ]
})
const INV_KINDS: [string, string][] = [['cluster', 'Clusters'], ['host', 'Hôtes'], ['datastore', 'Datastores'], ['network', 'Réseaux'], ['vm', 'Machines']]
function meterTone(pct: number) { return pct >= 90 ? 'bad' : pct >= 75 ? 'warn' : '' }
function stageSegments(p: any) {
  return p.groups.map((g: any) => ({ key: g.key, label: g.label, count: g.count, tone: STAGE_TONE[g.key] || 'neutral' }))
}
function openCount(p: any) { return p.groups.reduce((n: number, g: any) => n + g.count, 0) }
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Tableau de bord</h1>
        <p class="small muted">{{ data?.note || 'Lecture seule, limitée à vos projets.' }}</p>
      </div>
      <div class="head-links">
        <NuxtLink to="/delais" data-testid="open-lead-times">Délais</NuxtLink>
        <NuxtLink to="/capacite" data-testid="open-capacity">Capacité et coût</NuxtLink>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>

    <div v-if="data" class="db-flow">
      <section class="card question focus" aria-labelledby="db-todo-title">
        <div class="q-main">
          <h2 id="db-todo-title">
            À traiter
            <span class="badge" :class="todo.length ? (todo[0]?.tone || 'warn') : 'ok'">{{ todo.length || 'Rien' }}</span>
          </h2>
          <ul v-if="todo.length" class="todo" data-testid="db-todo">
            <li v-for="(t, i) in todo" :key="i" :class="`tone-${t.tone}`">
              <span class="pip" aria-hidden="true" />
              <NuxtLink :to="t.href">{{ t.label }}</NuxtLink>
              <span v-if="t.project" class="muted small">{{ t.project }}</span>
            </li>
          </ul>
          <p v-else class="calm" data-testid="db-calm">
            Rien n’attend votre action. Les demandes, services et environnements de vos projets sont en ordre.
          </p>
        </div>
        <StepCoach wizard="tableau" step="lecture" title="Lire le tableau de bord" :values="{}" :observed="observed" />
      </section>

      <div v-if="data.projects.length" class="bento" data-testid="db-summary">
        <section class="card tile wide" aria-labelledby="db-flow-title">
          <header>
            <h2 id="db-flow-title">Demandes ouvertes</h2>
            <span class="big">{{ openChanges }}</span>
          </header>
          <StackBar :segments="pipeline" label="Demandes ouvertes par étape" />
        </section>

        <section class="card tile" aria-labelledby="db-svc-title">
          <header>
            <h2 id="db-svc-title">Services déployés</h2>
            <span class="big">{{ ready }}<small>/ {{ data.totals.deployments }}</small></span>
          </header>
          <p v-if="!data.totals.deployments" class="small muted">Aucun déploiement actif.</p>
          <StackBar v-else :segments="services" label="État des services" />
          <p class="small muted kpi-foot">
            <span :class="{ 'tone-bad': data.totals.drift }">{{ data.totals.drift }} écart(s) de configuration</span>,
            <span :class="{ 'tone-warn': data.totals.updates }">{{ data.totals.updates }} mise(s) à jour disponible(s)</span>
          </p>
        </section>

        <section class="card tile wide" aria-labelledby="db-act-title">
          <header>
            <h2 id="db-act-title">Activité, 14 jours</h2>
            <span class="big">
              <template v-if="successRate !== null"><span data-testid="db-success-rate" :title="data.totals.week_rate_note">{{ successRate }} %</span><small>réussite réelle sur 7 jours</small></template>
              <template v-else-if="weekSimulated">—<small>aucune exécution réelle terminée sur 7 jours</small></template>
              <template v-else>—<small>rien de terminé sur 7 jours</small></template>
            </span>
          </header>
          <p class="small muted" data-testid="db-week-split">
            Sur 7 jours : <strong class="ok-text">{{ data.totals.week_succeeded }}</strong> réussie(s) réellement,
            <strong>{{ weekSimulated }}</strong> terminée(s) en simulation,
            <strong :class="{ 'tone-bad': data.totals.week_failed }">{{ data.totals.week_failed }}</strong> en échec.
          </p>
          <p v-if="weekSimulated" class="small muted" data-testid="db-week-simulated">
            <span class="badge sim">Simulé</span> {{ weekSimulated }} demande(s) terminée(s) en simulation sur 7 jours, non comptée(s) comme réussite(s) ni dans le taux.
          </p>
          <figure class="chart">
            <svg
              :viewBox="`0 0 ${activity.length * (BAR_W + GAP) - GAP} ${CHART_H}`" preserveAspectRatio="none"
              role="img" :aria-label="activityLabel" data-testid="db-activity"
            >
              <line v-for="g in [0, 0.5, 1]" :key="g" x1="0" :x2="activity.length * (BAR_W + GAP)" :y1="g * CHART_H" :y2="g * CHART_H" class="grid" />
              <g v-for="(d, i) in activity" :key="d.day">
                <title>{{ shortDay(d.day) }} : {{ d.succeeded }} réussie(s), {{ sim(d) }} terminée(s) en simulation, {{ d.failed }} en échec</title>
                <rect :x="i * (BAR_W + GAP)" :width="BAR_W" :y="0" :height="CHART_H" class="hit" />
                <rect v-if="d.succeeded" :x="i * (BAR_W + GAP)" :width="BAR_W" :y="barY(d.succeeded)" :height="CHART_H - barY(d.succeeded)" class="ok" rx="2" />
                <rect v-if="sim(d)" :x="i * (BAR_W + GAP)" :width="BAR_W" :y="barY(d.succeeded + sim(d))" :height="CHART_H - barY(sim(d))" class="sim" rx="2" />
                <rect v-if="d.failed" :x="i * (BAR_W + GAP)" :width="BAR_W" :y="barY(d.succeeded + sim(d) + d.failed)" :height="CHART_H - barY(d.failed)" class="bad" rx="2" />
                <rect v-if="!d.succeeded && !sim(d) && !d.failed" :x="i * (BAR_W + GAP)" :width="BAR_W" :y="CHART_H - 2" height="2" class="zero" />
              </g>
            </svg>
            <figcaption class="axis small muted">
              <span>{{ activity[0] ? shortDay(activity[0].day) : '' }}</span>
              <span class="legend"><span class="sw ok" />réussies <span class="sw sim" />simulées <span class="sw bad" />en échec</span>
              <span>aujourd’hui</span>
            </figcaption>
          </figure>
        </section>

        <NuxtLink to="/delais" class="card tile link-tile" data-testid="db-lead-time">
          <header>
            <h2>Délai médian</h2>
            <span class="big">{{ data.lead_time.median_label }}</span>
          </header>
          <p class="small muted">
            De la demande au service prêt, sur 30 jours ({{ data.lead_time.count }} réussite(s) réelle(s))<template v-if="data.lead_time.trend">, {{ data.lead_time.trend.label }}</template>.
          </p>
          <p v-if="data.lead_time.simulated_count" class="small muted" data-testid="db-lead-simulated">
            <span class="badge sim">Simulé</span> {{ data.lead_time.simulated_count }} demande(s) terminée(s) en simulation, mesurée(s) à part : médiane {{ data.lead_time.simulated_median_label }}.
          </p>
          <p v-if="data.lead_time.bottleneck" class="small">
            Étape la plus longue : <strong>{{ data.lead_time.bottleneck.toLowerCase() }}</strong>.
          </p>
        </NuxtLink>
      </div>

      <section v-if="platform" class="card" :class="{ first: !data.projects.length }" aria-labelledby="db-platform-title" data-testid="db-platform">
        <header class="section-head">
          <h2 id="db-platform-title">
            Plateforme
            <SimBadge v-if="inv?.simulated" title="Inventaire simulé" />
            <span v-if="inv?.available && inv.stale" class="badge warn">inventaire ancien</span>
            <span v-if="inv?.last_failed" class="badge bad">dernière collecte en échec</span>
          </h2>
          <NuxtLink to="/admin/inventaire" data-testid="db-open-inventory">Ouvrir l’inventaire</NuxtLink>
        </header>
        <p v-if="!inv?.available" class="muted">
          Aucun inventaire collecté. <NuxtLink to="/admin/vcenter">Configurer le vCenter</NuxtLink>
        </p>
        <div v-else class="platform">
          <div>
            <dl class="inv-counts">
              <div v-for="[k, l] in INV_KINDS" :key="k"><dt>{{ l }}</dt><dd>{{ inv.counts[k] ?? 0 }}</dd></div>
            </dl>
            <StackBar :segments="power" label="Machines virtuelles" thin />
            <p class="small muted">Collecté le {{ dateTime(inv.observed_at) }}.</p>
          </div>
          <ul class="meters">
            <li v-for="r in platform.capacity" :key="r.label">
              <div class="m-head"><span>{{ r.label }}</span><strong v-if="r.available">{{ r.used_percent }} %</strong><span v-else class="muted">non disponible</span></div>
              <div v-if="r.available" class="meter" :class="meterTone(r.used_percent)" role="img" :aria-label="`${r.label} utilisé à ${r.used_percent} %`"><span :style="{ width: `${r.used_percent}%` }" /></div>
              <p v-if="r.available" class="small muted">{{ r.projection }}</p>
            </li>
          </ul>
        </div>
      </section>

      <section class="card" aria-labelledby="db-projects-title">
        <h2 id="db-projects-title">Projets</h2>
        <p v-if="!data.projects.length" class="empty-state" data-testid="db-empty">
          Aucun projet dans votre périmètre.
          <template v-if="platform">En tant qu’administrateur de plateforme, vous ne lisez les projets que si un rôle vous y est attribué.</template>
        </p>
        <div v-else class="table-scroll">
          <table class="projects">
            <thead>
              <tr>
                <th scope="col">Projet</th>
                <th scope="col">Demandes ouvertes</th>
                <th scope="col">Services</th>
                <th scope="col">7 jours</th>
                <th scope="col">Délai médian</th>
                <th scope="col">À surveiller</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="p in data.projects" :key="p.slug" :data-testid="`db-project-${p.slug}`">
                <th scope="row">
                  <NuxtLink :to="`/projets/${p.slug}`" class="p-name">{{ p.name }}</NuxtLink>
                  <span class="envs">
                    <span v-for="e in p.environments" :key="e.slug" class="badge" :class="e.writable ? (e.is_production ? 'warn prod-badge' : 'neutral') : 'bad'" :title="e.label">{{ e.name }}<template v-if="!e.writable"> · {{ e.label.toLowerCase() }}</template></span>
                  </span>
                </th>
                <td class="flow">
                  <span class="num">{{ openCount(p) }}</span>
                  <StackBar :segments="stageSegments(p)" :label="`Demandes ouvertes de ${p.name}`" no-legend thin />
                </td>
                <td>
                  <span class="num">{{ p.service.ready || 0 }}<small>/ {{ p.deployments }}</small></span>
                  <span v-if="p.service.failed" class="badge bad">{{ p.service.failed }} en échec</span>
                </td>
                <td>
                  <span class="num ok-text" :title="p.week.success_rate === null ? 'Aucune exécution réelle terminée' : `Réussite réelle : ${p.week.success_rate} %`">{{ p.week.succeeded }}</span>
                  <span v-if="p.week.simulated" class="badge sim">{{ p.week.simulated }} simulée(s)</span>
                  <span v-if="p.week.failed" class="badge bad">{{ p.week.failed }} échec(s)</span>
                </td>
                <td>
                  <span class="num">{{ p.lead_time.median_label }}</span>
                  <span v-if="p.lead_time.simulated_count" class="badge sim" :title="`${p.lead_time.simulated_count} demande(s) terminée(s) en simulation, mesurée(s) à part`">simulé : {{ p.lead_time.simulated_median_label }}</span>
                </td>
                <td>
                  <ul v-if="p.attention.length" class="attention" :data-testid="`db-attention-${p.slug}`">
                    <li v-for="a in p.attention" :key="a.label"><span class="badge" :class="a.tone">!</span> <NuxtLink :to="a.href">{{ a.label }}</NuxtLink></li>
                  </ul>
                  <span v-else class="ok-text small">Rien à signaler</span>
                  <nav class="links" :aria-label="`Raccourcis ${p.name}`">
                    <NuxtLink :to="`/projets/${p.slug}/etat`">État</NuxtLink>
                    <NuxtLink :to="`/projets/${p.slug}/calendrier`">Calendrier</NuxtLink>
                    <NuxtLink :to="`/delais?projet=${p.slug}`">Délais</NuxtLink>
                  </nav>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
    <p v-else-if="!error" class="muted">Chargement…</p>
  </div>
</template>

<style scoped>
.head-links { display: flex; gap: 1rem; }
.db-flow { display: flex; flex-direction: column; }
.db-flow > * { order: 2; }
.db-flow > .focus { order: 0; }
.db-flow > .first { order: 1; }
.card h2 { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.focus h2 { margin-bottom: 0.6rem; }
.todo { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.todo li { display: flex; align-items: center; gap: 0.6rem; padding: 0.5rem 0; border-top: 1px solid var(--border); min-width: 0; flex-wrap: wrap; }
.todo li:first-child { border-top: none; }
.todo a { color: var(--text); font-weight: 500; }
.todo .muted { margin-left: auto; }
.pip { width: 0.5rem; height: 0.5rem; border-radius: 999px; background: var(--faint); flex: none; }
.tone-bad .pip { background: var(--bad); box-shadow: 0 0 0 3px var(--bad-soft); }
.tone-warn .pip { background: var(--warn); box-shadow: 0 0 0 3px var(--warn-soft); }
.calm { color: var(--ok); margin: 0; }

.bento { display: grid; min-width: 0; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; margin-bottom: 1rem; }
.bento .card { margin: 0; }
.tile { display: flex; flex-direction: column; gap: 0.9rem; min-width: 0; }
.tile.wide { grid-column: span 2; }
.tile header { display: flex; justify-content: space-between; align-items: flex-start; gap: 0.75rem; }
.tile h2 { margin: 0; color: var(--muted); font-weight: 500; font-size: 0.75rem; }
.big { font-size: 1.6rem; font-weight: 600; letter-spacing: -0.03em; line-height: 1; font-variant-numeric: tabular-nums; text-align: right; }
.big small { display: block; font-size: 0.62rem; font-weight: 450; letter-spacing: 0; color: var(--muted); margin-top: 0.3rem; }
.tile p { margin: 0; }
.kpi-foot { margin-top: auto !important; }
.tone-bad { color: var(--bad); }
.tone-warn { color: var(--warn); }
.link-tile { color: var(--text); text-decoration: none; transition: border-color 0.15s; }
.link-tile:hover { border-color: var(--border-strong); color: var(--text); }

.chart { margin: 0; display: flex; flex-direction: column; gap: 0.4rem; }
.chart svg { width: 100%; height: 6rem; display: block; overflow: visible; }
.chart .grid { stroke: var(--border); stroke-width: 1; vector-effect: non-scaling-stroke; }
.chart .hit { fill: transparent; }
.chart g:hover .hit { fill: rgba(255, 255, 255, 0.03); }
.chart .ok { fill: var(--ok); }
.chart .sim { fill: var(--sim); }
.chart .bad { fill: var(--bad); }
.chart .zero { fill: var(--border-strong); }
.axis { display: flex; justify-content: space-between; gap: 0.5rem; flex-wrap: wrap; }
.legend { display: inline-flex; align-items: center; gap: 0.35rem; }
.sw { width: 0.55rem; height: 0.55rem; border-radius: 3px; display: inline-block; }
.sw.ok { background: var(--ok); }
.sw.sim { background: var(--sim); margin-left: 0.5rem; }
.sw.bad { background: var(--bad); margin-left: 0.5rem; }

.section-head { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 0.75rem; }
.section-head h2 { margin: 0; }
.platform { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 1.5rem; }
.inv-counts { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0.5rem; margin: 0 0 0.9rem; }
.inv-counts div { display: flex; flex-direction: column-reverse; gap: 0.1rem; }
.inv-counts dt { font-size: 0.64rem; color: var(--muted); }
.inv-counts dd { margin: 0; font-size: 1.1rem; font-weight: 600; font-variant-numeric: tabular-nums; }
.meters { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.8rem; }
.m-head { display: flex; justify-content: space-between; font-size: 0.72rem; margin-bottom: 0.3rem; }
.meters p { margin: 0.25rem 0 0; }

.projects th[scope='row'] { min-width: 11rem; }
.p-name { color: var(--text); font-weight: 600; font-size: 0.78rem; text-decoration: none; display: block; margin-bottom: 0.35rem; }
.p-name:hover { color: var(--primary-text); }
.envs { display: flex; gap: 0.3rem; flex-wrap: wrap; }
.flow { min-width: 9rem; }
.flow .num { display: block; margin-bottom: 0.35rem; }
.num { font-weight: 600; font-variant-numeric: tabular-nums; font-size: 0.8rem; margin-right: 0.35rem; }
.num small { color: var(--muted); font-weight: 450; margin-left: 0.15rem; }
.ok-text { color: var(--ok); }
.attention { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.25rem; min-width: 12rem; }
.links { display: flex; gap: 0.75rem; flex-wrap: wrap; margin-top: 0.4rem; font-size: 0.66rem; }
.empty-state { border: 1px dashed var(--border-strong); border-radius: var(--radius-lg); padding: 1.25rem 1.35rem; margin: 0; }

@media (max-width: 1100px) {
  .bento { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .tile.wide { grid-column: span 2; }
}
@media (max-width: 720px) {
  .bento { grid-template-columns: minmax(0, 1fr); }
  .tile.wide { grid-column: auto; }
  .platform { grid-template-columns: minmax(0, 1fr); }
  .inv-counts { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .head-links { flex-wrap: wrap; }
}
</style>
