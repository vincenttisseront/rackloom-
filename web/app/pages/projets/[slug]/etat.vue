<script setup lang="ts">
// État et mises à jour (ADR-0023, vague 4b, évolutions 11, 21, 22). Tout ici est lu : machines (dérive),
// conteneurs d'infrastructure des hôtes d'applications (moteur Docker, Traefik) et applications livrées.
// Un écart ou une mise à jour se règle par une demande ordinaire, approuvée comme les autres. En mode
// automatique, Rackloom ouvre et dépose seul cette demande ; l'approbation reste humaine.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const state = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const checks = reactive({ interval_minutes: 0, reason: '' })
const INTERVALS: Record<number, string> = { 0: 'Désactivée', 60: 'Toutes les heures', 360: 'Toutes les 6 heures', 1440: 'Chaque jour' }

type Action = { kind: 'update' | 'reconcile' | 'policy'; item: string; label: string; detail?: string; mode?: string }
const action = ref<Action | null>(null)
const reason = ref('')
const panel = ref<HTMLElement | null>(null)

async function load() {
  state.value = await api.get(`/projects/${slug.value}/fleet`)
  checks.interval_minutes = state.value.checks.interval_minutes
}
onMounted(async () => {
  try {
    await load()
  } catch (e) {
    error.value = errorText(e)
  }
})

async function run(fn: () => Promise<any>, done: (out: any) => string) {
  busy.value = true
  error.value = null
  notice.value = null
  try {
    const out = await fn()
    notice.value = done(out)
    await load()
    return out
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
function checkNow() {
  return run(() => api.post(`/projects/${slug.value}/fleet/check`, {}), (o) =>
    `Vérification lancée : ${o.drift_scans} machine(s) relue(s), ${o.infra_observations} hôte(s) et ${o.app_observations} application(s) en cours de lecture. Rien n'est corrigé.`)
}
function saveChecks() {
  return run(() => api.put(`/projects/${slug.value}/fleet/checks`, { interval_minutes: Number(checks.interval_minutes), reason: checks.reason }), (o) => {
    checks.reason = ''
    return o.interval_minutes ? `Vérification continue : ${INTERVALS[o.interval_minutes]!.toLowerCase()}.` : 'Vérification continue désactivée.'
  })
}
function observeHost(h: any) {
  return run(() => api.post(`/projects/${slug.value}/fleet/hosts/${h.deployment_id}/observe`, {}), (o) =>
    o.queued ? `Lecture des conteneurs de ${h.host} en file.` : `Une lecture de ${h.host} est déjà en cours.`)
}
async function open(a: Action) {
  action.value = a
  reason.value = ''
  error.value = null
  await nextTick()
  panel.value?.scrollIntoView({ block: 'nearest' })
  panel.value?.querySelector<HTMLElement>('input, select')?.focus()
}
async function confirm() {
  const a = action.value
  if (!a) return
  if (a.kind === 'policy') {
    await run(() => api.put(`/projects/${slug.value}/fleet/policy`, { item: a.item, mode: a.mode, reason: reason.value }), (o) =>
      `${a.label} : mise à jour ${o.mode === 'auto' ? 'automatique (demande ouverte et déposée seule, approbation humaine)' : 'manuelle'}.`)
  } else {
    const out = await run(() => api.post(`/projects/${slug.value}/fleet/${a.kind}`, { item: a.item, reason: reason.value }), (o) =>
      `${o.change_ref} ouverte : « ${o.title} ». Relisez-la, déposez-la et faites-la approuver.`)
    if (out?.change_id) lastChange.value = out.change_id
  }
  if (!error.value) action.value = null
}
const lastChange = ref<string | null>(null)

const TONE: Record<string, string> = { conform: 'ok', ok: 'ok', drift: 'bad', never: 'neutral', stale: 'warn', observation_unavailable: 'warn', not_deployed: 'neutral' }
const SERVICE: Record<string, [string, string]> = {
  ready: ['Prêt', 'ok'], created_not_ready: ['Créé, pas encore prêt', 'warn'], failed: ['En échec', 'bad'],
  unknown: ['Inconnu', 'neutral'], verification_unavailable: ['Vérification indisponible', 'warn'],
}
const observed = computed(() => {
  const s = state.value
  if (!s) return []
  const codes = new Set<string>()
  if (s.servers.some((x: any) => x.drift.status === 'drift') || s.infra.some((x: any) => x.drift)) codes.add('drift')
  if (s.infra.some((x: any) => x.update) || s.apps.some((x: any) => x.update.available)) codes.add('update_available')
  return [...codes]
})
const counts = computed(() => {
  const s = state.value
  if (!s) return null
  return {
    drift: s.servers.filter((x: any) => x.drift.status === 'drift').length + s.infra.filter((x: any) => x.drift).length
      + s.apps.filter((x: any) => x.observation.status === 'drift').length,
    updates: s.infra.filter((x: any) => x.update).length + s.apps.filter((x: any) => x.update.available).length,
    auto: [...s.infra, ...s.apps].filter((x: any) => x.policy.mode === 'auto').length,
  }
})
function machines(s: any) {
  return s.machines.map((m: any) => m.name).filter(Boolean).join(', ') || '—'
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ state?.project.name || slug }}</NuxtLink> › État et mises à jour
        </div>
        <h1>État et mises à jour</h1>
        <p class="small muted">{{ state?.note || 'Lecture seule : un écart ou une mise à jour se règle par une demande ordinaire.' }}</p>
      </div>
      <div v-if="state?.can_operate" class="head-actions">
        <button type="button" class="primary" :disabled="busy" data-testid="fleet-check-now" @click="checkNow">Vérifier tout maintenant</button>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="fleet-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="fleet-notice">
      {{ notice }} <NuxtLink v-if="lastChange" :to="`/demandes/${lastChange}`">Ouvrir la demande</NuxtLink>
    </div>

    <template v-if="state">
      <section class="card question" aria-labelledby="fleet-sum-title">
        <div class="q-main">
          <h2 id="fleet-sum-title">En bref</h2>
          <div v-if="counts" class="sum" data-testid="fleet-summary">
            <div class="sum-item"><span class="n">{{ state.servers.length }}</span><span class="small muted">serveur(s)</span></div>
            <div class="sum-item"><span class="n">{{ state.infra.length }}</span><span class="small muted">hôte(s) d’applications</span></div>
            <div class="sum-item"><span class="n">{{ state.apps.length }}</span><span class="small muted">application(s) livrée(s)</span></div>
            <div class="sum-item" :class="{ bad: counts.drift }"><span class="n">{{ counts.drift }}</span><span class="small muted">écart(s)</span></div>
            <div class="sum-item" :class="{ warn: counts.updates }"><span class="n">{{ counts.updates }}</span><span class="small muted">mise(s) à jour disponible(s)</span></div>
            <div class="sum-item"><span class="n">{{ counts.auto }}</span><span class="small muted">en automatique</span></div>
          </div>
          <div class="checks" data-testid="fleet-checks">
            <h3>Vérification continue</h3>
            <p class="small muted">
              Relit périodiquement les machines (dérive), les conteneurs d’infrastructure et les applications.
              Dernier tour : {{ state.checks.last_run ? dateTime(state.checks.last_run) : 'jamais' }}<template v-if="state.checks.set_by"> · réglée par {{ state.checks.set_by }}</template>.
            </p>
            <div v-if="state.can_operate" class="row3">
              <div>
                <label for="fleet-interval" class="q-label">Fréquence</label>
                <select id="fleet-interval" v-model.number="checks.interval_minutes" data-testid="fleet-interval">
                  <option v-for="c in state.checks.choices" :key="c" :value="c">{{ INTERVALS[c] }}</option>
                </select>
              </div>
              <div class="span2">
                <label for="fleet-checks-reason" class="q-label">Motif <span class="small muted">(requis)</span></label>
                <div class="inline">
                  <input id="fleet-checks-reason" v-model="checks.reason" type="text" maxlength="500" placeholder="Suivre les écarts hors Rackloom" data-testid="fleet-checks-reason">
                  <button type="button" :disabled="busy || checks.reason.trim().length < 3" data-testid="fleet-checks-save" @click="saveChecks">Enregistrer</button>
                </div>
              </div>
            </div>
            <p v-else class="small">{{ INTERVALS[state.checks.interval_minutes] }}</p>
          </div>
        </div>
        <StepCoach wizard="etat" step="lecture" title="Lire l’état" :project="slug" :values="{}" :observed="observed" :readonly="!state.can_operate" />
      </section>

      <section class="card" aria-labelledby="fleet-srv-title" data-testid="fleet-servers">
        <h2 id="fleet-srv-title">Serveurs</h2>
        <p v-if="!state.servers.length" class="empty">Aucun déploiement actif dans ce projet.</p>
        <div v-else class="table-scroll">
          <table>
            <thead><tr><th scope="col">Machines</th><th scope="col">Service</th><th scope="col">État du service</th><th scope="col">Dérive</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
            <tbody>
              <tr v-for="s in state.servers" :key="s.id" :data-testid="`fleet-server-${s.deployment_id}`">
                <th scope="row">{{ machines(s) }}<div class="small muted">{{ s.environment_name }}<span v-if="s.is_production" class="badge warn">production</span></div></th>
                <td class="small">{{ s.service }}</td>
                <td><span class="badge" :class="SERVICE[s.service_status]?.[1] || 'neutral'">{{ SERVICE[s.service_status]?.[0] || s.service_status }}</span><div class="small muted">{{ s.service_reason }}</div></td>
                <td>
                  <span class="badge" :class="TONE[s.drift.status]">{{ s.drift.status_label }}</span>
                  <div class="small muted">
                    <template v-if="s.drift.at">lu le {{ dateTime(s.drift.at) }}</template>
                    <template v-if="s.drift.findings.length"> · {{ s.drift.findings.map((f: any) => `${f.resource_name} : ${f.attribute}`).join(', ') }}</template>
                  </div>
                </td>
                <td class="actions-cell">
                  <NuxtLink v-if="s.busy" :to="`/demandes/${s.busy.change_id}`" class="small">{{ s.busy.ref }} en cours</NuxtLink>
                  <button
                    v-else-if="s.can_operate && s.reconcilable" type="button" :disabled="busy" :data-testid="`fleet-reconcile-${s.deployment_id}`"
                    @click="open({ kind: 'reconcile', item: s.id, label: `Remettre en conformité ${machines(s)}`, detail: 'Le même besoin est rejoué : le plan montre ce qui revient à l’attendu.' })"
                  >Remettre en conformité…</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="card" aria-labelledby="fleet-infra-title" data-testid="fleet-infra">
        <h2 id="fleet-infra-title">Conteneurs d’infrastructure</h2>
        <p class="small muted">Moteur Docker et point d’entrée Traefik des hôtes d’applications : version épinglée par le catalogue contre état observé.</p>
        <p v-if="!state.infra.length" class="empty">Aucun hôte d’applications dans ce projet.</p>
        <article v-for="h in state.infra" :key="h.id" class="host" :data-testid="`fleet-host-${h.deployment_id}`">
          <header class="host-head">
            <div>
              <h3>{{ h.host }}</h3>
              <div class="small muted">{{ h.service }} · {{ h.environment_name }}<span v-if="h.is_production" class="badge warn">production</span></div>
            </div>
            <div class="host-actions">
              <span class="badge" :class="h.policy.mode === 'auto' ? 'info' : 'neutral'" :data-testid="`fleet-policy-${h.deployment_id}`">Mises à jour : {{ h.policy.mode === 'auto' ? 'automatiques' : 'manuelles' }}</span>
              <template v-if="h.can_operate">
                <button type="button" :disabled="busy || h.observing" :data-testid="`fleet-observe-${h.deployment_id}`" @click="observeHost(h)">{{ h.observing ? 'Lecture en cours…' : 'Lire maintenant' }}</button>
                <button
                  type="button" :disabled="busy" :data-testid="`fleet-mode-${h.deployment_id}`"
                  @click="open({ kind: 'policy', item: h.subject, label: `Socle de ${h.host}`, mode: h.policy.mode === 'auto' ? 'manual' : 'auto' })"
                >{{ h.policy.mode === 'auto' ? 'Passer en manuel…' : 'Passer en automatique…' }}</button>
              </template>
            </div>
          </header>
          <div class="table-scroll">
            <table>
              <thead><tr><th scope="col">Composant</th><th scope="col">Attendu</th><th scope="col">Observé</th><th scope="col">État</th></tr></thead>
              <tbody>
                <tr v-for="c in h.components" :key="c.slug" :data-testid="`fleet-comp-${h.deployment_id}-${c.slug}`">
                  <th scope="row">{{ c.label }}<div class="small muted">{{ c.kind === 'container' ? 'conteneur' : 'service' }} {{ c.unit }}</div></th>
                  <td class="small">composant {{ c.version }}<div class="mono">{{ c.image_short }}</div></td>
                  <td class="small">
                    {{ c.observed_state }}<div class="mono">{{ c.observed_image }}</div>
                    <div v-if="c.observed_at" class="muted">lu le {{ dateTime(c.observed_at) }} <span v-if="c.simulated" class="badge sim">Simulé</span></div>
                  </td>
                  <td><span class="badge" :class="TONE[c.status]">{{ c.status_label }}</span><div v-for="d in c.drifts" :key="d" class="small muted">{{ d }}</div></td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="h.update" class="update" :data-testid="`fleet-update-${h.deployment_id}`">
            <div>
              <strong>Mise à jour disponible : {{ h.update.label }}</strong>
              <ul class="small">
                <li v-for="c in h.update.components" :key="c.slug">
                  {{ c.title || c.slug }} : {{ c.from || '—' }} → {{ c.to || 'retiré' }}
                  <span v-if="c.image_from !== c.image_to" class="muted">(image {{ c.image_to ? 'changée' : 'retirée' }})</span>
                  <span v-else class="muted">(réglages)</span>
                </li>
                <li v-if="!h.update.components.length" class="muted">Mêmes composants ; nouvelle version du template.</li>
              </ul>
            </div>
            <NuxtLink v-if="h.busy" :to="`/demandes/${h.busy.change_id}`" class="small">{{ h.busy.ref }} en cours</NuxtLink>
            <button
              v-else-if="h.can_operate" type="button" class="primary" :disabled="busy" :data-testid="`fleet-host-update-${h.deployment_id}`"
              @click="open({ kind: 'update', item: h.subject, label: `Mettre à jour le socle de ${h.host}`, detail: `${h.update.label} : version choisie par Rackloom, fixée sur la demande.` })"
            >Mettre à jour…</button>
          </div>
          <div v-else-if="h.drift && h.can_operate && h.reconcilable && !h.busy" class="update">
            <span class="small">Un conteneur ne correspond pas au catalogue.</span>
            <button type="button" :disabled="busy" @click="open({ kind: 'reconcile', item: `vm:${h.deployment_id}`, label: `Remettre en conformité ${h.host}`, detail: 'La configuration en service est réappliquée (même version).' })">Remettre en conformité…</button>
          </div>
        </article>
      </section>

      <section class="card" aria-labelledby="fleet-apps-title" data-testid="fleet-apps">
        <h2 id="fleet-apps-title">Applications</h2>
        <p v-if="!state.apps.length" class="empty">Aucune application livrée dans ce projet.</p>
        <div v-else class="table-scroll">
          <table>
            <thead><tr><th scope="col">Application</th><th scope="col">En service</th><th scope="col">Observé</th><th scope="col">Mise à jour</th><th scope="col">Mode</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
            <tbody>
              <tr v-for="a in state.apps" :key="a.id" :data-testid="`fleet-app-${a.app}-${a.environment}`">
                <th scope="row">{{ a.title }}<div class="small muted">{{ a.app }} · {{ a.environment_name }}<span v-if="a.is_production" class="badge warn">production</span></div></th>
                <td class="small">v{{ a.deployed_version }}<div class="mono">{{ a.image }}</div></td>
                <td>
                  <span class="badge" :class="TONE[a.observation.status]">{{ a.observation.status_label }}</span>
                  <div v-if="a.observation.observed_at" class="small muted">lu le {{ dateTime(a.observation.observed_at) }} <span v-if="a.observation.simulated" class="badge sim">Simulé</span></div>
                </td>
                <td class="small">
                  <template v-if="a.pending"><NuxtLink :to="`/demandes/${a.pending.change_id}`">{{ a.pending.ref }}</NuxtLink> en attente (v{{ a.pending.version }})</template>
                  <span v-else-if="a.update.available" class="badge warn">{{ a.update.label }}</span>
                  <span v-else class="muted">à jour</span>
                </td>
                <td><span class="badge" :class="a.policy.mode === 'auto' ? 'info' : 'neutral'" :data-testid="`fleet-app-mode-${a.app}-${a.environment}`">{{ a.policy.mode === 'auto' ? 'Automatique' : 'Manuelle' }}</span></td>
                <td class="actions-cell">
                  <template v-if="state.can_operate">
                    <button
                      v-if="a.update.available && !a.pending" type="button" class="primary" :disabled="busy" :data-testid="`fleet-app-update-${a.app}-${a.environment}`"
                      @click="open({ kind: 'update', item: a.id, label: `Mettre à jour ${a.title} (${a.environment_name})`, detail: `${a.update.label} : livraison ordinaire, rendu recalculé.` })"
                    >Mettre à jour…</button>
                    <button
                      v-else-if="a.observation.status === 'drift' && !a.pending" type="button" :disabled="busy"
                      @click="open({ kind: 'reconcile', item: a.id, label: `Remettre en conformité ${a.title}`, detail: `La version en service (v${a.deployed_version}) est livrée à nouveau.` })"
                    >Remettre en conformité…</button>
                    <button
                      type="button" :disabled="busy" :data-testid="`fleet-app-policy-${a.app}-${a.environment}`"
                      @click="open({ kind: 'policy', item: a.id, label: `${a.title} (${a.environment_name})`, mode: a.policy.mode === 'auto' ? 'manual' : 'auto' })"
                    >{{ a.policy.mode === 'auto' ? 'Manuel…' : 'Automatique…' }}</button>
                  </template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-if="action" ref="panel" class="card question" aria-labelledby="fleet-act-title" data-testid="fleet-action">
        <div class="q-main">
          <h2 id="fleet-act-title">{{ action.label }}</h2>
          <template v-if="action.kind === 'policy'">
            <p>
              <template v-if="action.mode === 'auto'">
                Dès qu’une version plus récente est publiée, Rackloom ouvre la demande de mise à jour et la dépose
                à votre nom, tant que vous gardez le droit d’opérateur. <strong>L’approbation reste humaine</strong> ;
                le calendrier et l’admission s’appliquent comme pour toute demande.
              </template>
              <template v-else>Les mises à jour disponibles seront signalées ici ; vous ouvrirez vous-même la demande.</template>
            </p>
          </template>
          <p v-else>{{ action.detail }} Rien ne s’exécute avant l’approbation.</p>
          <label for="fleet-action-reason" class="q-label">Motif <span class="small muted">(requis, lu par l’approbateur)</span></label>
          <input id="fleet-action-reason" v-model="reason" type="text" maxlength="500" placeholder="Correctif de sécurité de Traefik" data-testid="fleet-action-reason">
          <div class="actions">
            <button type="button" :disabled="busy" @click="action = null">Annuler</button>
            <button type="button" class="primary" :disabled="busy || reason.trim().length < 3" data-testid="fleet-action-confirm" @click="confirm">
              {{ action.kind === 'policy' ? (action.mode === 'auto' ? 'Passer en automatique' : 'Passer en manuel') : 'Ouvrir la demande' }}
            </button>
          </div>
        </div>
        <StepCoach wizard="etat" step="action" title="Mise à jour" :project="slug" :values="reason ? { reason } : {}" :observed="observed" @apply="(f: string, v: any) => { if (f === 'reason') reason = v }" />
      </section>

      <section class="card" aria-labelledby="fleet-runs-title" data-testid="fleet-runs">
        <h2 id="fleet-runs-title">Mises à jour automatiques récentes</h2>
        <p v-if="!state.auto_runs.length" class="empty">Aucune pour l’instant.</p>
        <ul v-else class="runs">
          <li v-for="r in state.auto_runs" :key="r.at + r.subject_label">
            <span class="small muted">{{ dateTime(r.at) }}</span>
            <span class="badge" :class="r.outcome === 'skipped' ? 'warn' : 'ok'">{{ r.outcome_label }}</span>
            {{ r.subject_label }}
            <NuxtLink v-if="r.change_id" :to="`/demandes/${r.change_id}`">{{ r.change_ref }}</NuxtLink>
            <div class="small muted">{{ r.reason.replace(/\s*\[[^\]]+\]$/, '') }}</div>
          </li>
        </ul>
      </section>
    </template>
    <p v-else-if="!error" class="muted">Chargement…</p>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-main { min-width: 0; }
.table-scroll { overflow-x: auto; }
.sum { display: grid; grid-template-columns: repeat(auto-fill, minmax(8.5rem, 1fr)); gap: 0.6rem; margin: 0.5rem 0 1rem; }
.sum-item { border: 1px solid var(--border); border-radius: var(--radius); background: var(--surface-2); padding: 0.6rem 0.75rem; display: flex; flex-direction: column; gap: 0.15rem; }
.sum-item .n { font-size: 1.35rem; font-weight: 600; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
.sum-item.bad { border-color: var(--bad-line); background: var(--bad-soft); }
.sum-item.warn { border-color: var(--warn-line); background: var(--warn-soft); }
.checks { border-top: 1px solid var(--border); padding-top: 0.75rem; }
.checks h3 { margin: 0 0 0.25rem; }
.row3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.75rem; }
.span2 { grid-column: span 2; }
.inline { display: flex; gap: 0.5rem; }
.inline input { flex: 1; min-width: 0; }
.host { border-top: 1px solid var(--border); padding: 0.85rem 0; }
.host-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; flex-wrap: wrap; margin-bottom: 0.5rem; }
.host-head h3 { margin: 0; }
.host-actions { display: flex; gap: 0.4rem; align-items: center; flex-wrap: wrap; }
.update { display: flex; justify-content: space-between; align-items: center; gap: 1rem; margin-top: 0.6rem; padding: 0.6rem 0.75rem; border: 1px solid var(--warn-line); background: var(--warn-soft); border-radius: var(--radius); }
.update ul { margin: 0.3rem 0 0; padding-left: 1.1rem; }
.mono { word-break: break-all; }
.actions-cell { white-space: nowrap; text-align: right; }
.actions-cell button + button { margin-left: 0.35rem; }
.actions { margin-top: 0.75rem; display: flex; gap: 0.5rem; justify-content: flex-end; }
.badge { margin-left: 0.35rem; }
.runs { list-style: none; margin: 0; padding: 0; }
.runs li { padding: 0.45rem 0; border-top: 1px solid var(--border); }
.runs li .badge { margin: 0 0.35rem; }
.head-actions { display: flex; gap: 0.5rem; }
@media (max-width: 720px) {
  .question, .row3 { grid-template-columns: minmax(0, 1fr); }
  .span2 { grid-column: auto; }
  .update { flex-direction: column; align-items: flex-start; }
}
</style>
