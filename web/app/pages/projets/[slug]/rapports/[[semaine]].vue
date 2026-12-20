<script setup lang="ts">
// Rapport hebdomadaire (ADR-0023, vague 5b, évolution 17). Composé chaque lundi à 7 h (heure du projet) pour
// la semaine écoulée, enregistré tel quel, et signalé dans Rackloom aux abonnés. L'aperçu de la semaine en
// cours n'enregistre ni n'envoie rien. L'e-mail arrive avec les canaux de notification.
const route = useRoute()
const router = useRouter()
const api = useApi()
const slug = computed(() => String(route.params.slug))
const week = computed(() => (typeof route.params.semaine === 'string' && route.params.semaine) || '')

const listing = ref<any | null>(null)
const report = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)

async function loadReport() {
  error.value = null
  try {
    if (week.value) report.value = await api.get(`/projects/${slug.value}/reports/${week.value}`)
    else if (listing.value?.items.length) report.value = await api.get(`/projects/${slug.value}/reports/${listing.value.items[0].week_start}`)
    else report.value = await api.get(`/projects/${slug.value}/reports/preview`)
  } catch (e) {
    report.value = null
    error.value = errorText(e)
  }
}
async function showPreview() {
  error.value = null
  try {
    report.value = await api.get(`/projects/${slug.value}/reports/preview`)
    if (week.value) router.replace(`/projets/${slug.value}/rapports`)
  } catch (e) {
    error.value = errorText(e)
  }
}
onMounted(async () => {
  try {
    listing.value = await api.get(`/projects/${slug.value}/reports`)
  } catch (e) {
    error.value = errorText(e)
    return
  }
  await loadReport()
})
watch(week, loadReport)

async function toggle(enabled: boolean, channel: 'app' | 'email' = 'app') {
  busy.value = true
  error.value = null
  notice.value = null
  try {
    const sub = await api.put(`/projects/${slug.value}/reports/subscription`, { channel, enabled })
    listing.value.subscription = sub
    const where = channel === 'email' ? 'par e-mail' : 'dans Rackloom'
    notice.value = enabled ? `Abonnement enregistré : le rapport vous sera envoyé ${where} chaque lundi.` : 'Abonnement retiré.'
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
const fmtWeek = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })
const fmtDay = (iso: string) => new Date(iso).toLocaleString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const observed = computed(() => (report.value?.changes.failed ? ['report_failed'] : []))
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ listing?.project.name || slug }}</NuxtLink> › Rapport hebdomadaire
        </div>
        <h1>Rapport hebdomadaire</h1>
        <p class="small muted">Composé {{ listing?.schedule || 'chaque lundi' }} pour la semaine écoulée, puis conservé tel quel.</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="report-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="report-notice">{{ notice }}</div>

    <section v-if="listing" class="card question" aria-labelledby="rp-sub-title">
      <div class="q-main">
        <h2 id="rp-sub-title">Recevoir le rapport</h2>
        <label class="check">
          <input type="checkbox" :checked="listing.subscription.app" :disabled="busy" data-testid="report-subscribe" @change="toggle(($event.target as HTMLInputElement).checked)">
          Me le signaler dans Rackloom chaque lundi
        </label>
        <label v-if="listing.subscription.email.available" class="check">
          <input type="checkbox" :checked="listing.subscription.email.enabled" :disabled="busy" data-testid="report-email-subscribe" @change="toggle(($event.target as HTMLInputElement).checked, 'email')">
          Me l’envoyer aussi par e-mail <span v-if="listing.subscription.email.simulated" class="badge sim">Simulé</span>
        </label>
        <p v-else class="small muted">Par e-mail : <span class="badge neutral" data-testid="report-email">non disponible</span> {{ listing.subscription.email.label.replace(/^non disponible : /, '') }}.</p>
        <h3 class="sub">Semaines</h3>
        <ul class="weeks" data-testid="report-weeks">
          <li>
            <button type="button" class="link" :class="{ on: report?.preview }" data-testid="report-preview" @click="showPreview">Semaine en cours (aperçu)</button>
          </li>
          <li v-for="w in listing.items" :key="w.week_start">
            <NuxtLink :to="`/projets/${slug}/rapports/${w.week_start}`" :class="{ on: !report?.preview && report?.week_start === w.week_start }">
              Semaine du {{ fmtWeek(w.week_start) }}
            </NuxtLink>
            <span class="small muted">{{ w.succeeded }} réussie(s) réellement, {{ w.simulated || 0 }} simulée(s)<template v-if="w.failed">, <span class="bad-text">{{ w.failed }} en échec</span></template></span>
          </li>
          <li v-if="!listing.items.length" class="small muted">Aucun rapport enregistré pour l'instant : le premier sera composé lundi.</li>
        </ul>
      </div>
      <StepCoach wizard="rapport" step="lecture" title="Lire le rapport" :project="slug" :values="{}" :observed="observed" />
    </section>

    <template v-if="report">
      <section class="card" aria-labelledby="rp-title" data-testid="report-body">
        <h2 id="rp-title">
          Semaine du {{ fmtWeek(report.week_start) }} au {{ fmtWeek(report.week_end) }}
          <span v-if="report.preview" class="badge info">aperçu, jusqu'à maintenant</span>
        </h2>
        <ul class="highlights" data-testid="report-highlights">
          <li v-for="h in report.highlights" :key="h">{{ h }}</li>
        </ul>
        <p v-if="report.reclassified" class="banner info small" data-testid="report-reclassified">{{ report.reclassified_note }}</p>
        <div class="sum" data-testid="report-outcomes">
          <div class="sum-item ok" data-testid="report-real"><span class="n">{{ report.changes.succeeded }}</span><span class="l">réussie(s) réellement</span></div>
          <div class="sum-item" data-testid="report-simulated"><span class="n">{{ report.changes.simulated || 0 }}</span><span class="l">terminée(s) en simulation</span></div>
          <div class="sum-item" :class="{ bad: report.changes.failed }" data-testid="report-failed"><span class="n">{{ report.changes.failed }}</span><span class="l">en échec</span></div>
          <div class="sum-item" data-testid="report-rate"><span class="n">{{ report.changes.success_rate === null || report.changes.success_rate === undefined ? '—' : `${report.changes.success_rate} %` }}</span><span class="l">réussite réelle (hors simulation)</span></div>
          <div class="sum-item"><span class="n">{{ report.changes.created }}</span><span class="l">créée(s)</span></div>
          <div class="sum-item"><span class="n">{{ report.lead_time.median_label }}</span><span class="l">délai médian des réussites réelles ({{ report.lead_time.count }})</span></div>
          <div v-if="report.lead_time.simulated?.count" class="sum-item" data-testid="report-lead-simulated"><span class="n">{{ report.lead_time.simulated.median_label }}</span><span class="l">délai médian en simulation ({{ report.lead_time.simulated.count }})</span></div>
          <div class="sum-item"><span class="n">{{ report.changes.waiting_now }}</span><span class="l">en attente aujourd'hui</span></div>
        </div>
      </section>

      <section v-if="report.changes.list.length" class="card" aria-labelledby="rp-changes-title" data-testid="report-changes">
        <h2 id="rp-changes-title">Demandes terminées</h2>
        <div class="table-scroll">
          <table>
            <thead><tr><th scope="col">Demande</th><th scope="col">Environnement</th><th scope="col">Résultat</th></tr></thead>
            <tbody>
              <tr v-for="c in report.changes.list" :key="c.change_id">
                <th scope="row"><NuxtLink :to="`/demandes/${c.change_id}`"><span class="muted">{{ c.ref }}</span> {{ c.title }}</NuxtLink></th>
                <td>{{ c.environment || '—' }}<span v-if="c.is_production" class="badge warn prod-badge">Production</span></td>
                <td><span class="badge" :class="c.outcome === 'Échec' ? 'bad' : c.simulated ? 'sim' : 'ok'">{{ c.outcome }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <div class="grid-2">
        <section class="card" aria-labelledby="rp-fleet-title">
          <h2 id="rp-fleet-title">Parc</h2>
          <dl class="kv">
            <dt>Déploiements actifs</dt><dd>{{ report.fleet.deployments }}</dd>
            <dt>Services en échec</dt><dd :class="{ 'bad-text': report.fleet.failed_services }">{{ report.fleet.failed_services }}</dd>
            <dt>Écarts de configuration</dt><dd>{{ report.fleet.drift }}</dd>
            <dt>Mises à jour disponibles</dt><dd>{{ report.fleet.updates }}</dd>
            <dt>Accompagnement IA</dt>
            <dd>{{ report.assistant.turns }} conseil(s)<template v-if="report.assistant.acceptance_rate !== null">, {{ report.assistant.acceptance_rate }} % des suggestions retenues</template></dd>
          </dl>
          <NuxtLink :to="report.links.fleet" class="small">Ouvrir l'état et les mises à jour</NuxtLink>
        </section>
        <section class="card" aria-labelledby="rp-next-title" data-testid="report-next">
          <h2 id="rp-next-title">La semaine suivante</h2>
          <ul v-if="report.next_week.freezes.length" class="plain">
            <li v-for="f in report.next_week.freezes" :key="f.from">
              <span class="badge warn">gel</span> {{ f.environment }} : {{ fmtDay(f.from) }} → {{ fmtDay(f.to) }} <span class="muted">({{ f.reason }})</span>
            </li>
          </ul>
          <p v-else class="small muted">Aucun gel prévu.</p>
          <p class="small">{{ report.next_week.leases_expiring }} bail(s) arrivent à échéance dans les deux semaines.</p>
          <NuxtLink :to="`/projets/${slug}/calendrier`" class="small">Ouvrir le calendrier</NuxtLink>
        </section>
      </div>
    </template>
  </div>
</template>

<style scoped>
.check { display: flex; gap: 0.5rem; align-items: center; }
.sub { font-size: 0.78rem; margin: 1rem 0 0.35rem; }
.weeks { list-style: none; margin: 0; padding: 0; }
.weeks li { display: flex; gap: 0.6rem; align-items: baseline; padding: 0.3rem 0; border-top: 1px solid var(--border); flex-wrap: wrap; }
.weeks a, .weeks .link { color: var(--text); text-decoration: none; }
.weeks .link { background: none; border: 0; padding: 0; font: inherit; cursor: pointer; }
.weeks .on { color: var(--primary-text); font-weight: 600; }
.highlights { margin: 0.25rem 0 0.75rem; padding-left: 1.1rem; }
.highlights li { margin: 0.15rem 0; }
.badge.warn { margin-left: 0.35rem; }
.kv { display: grid; grid-template-columns: max-content 1fr; gap: 0.3rem 1rem; margin: 0 0 0.6rem; }
.kv dt { color: var(--muted); }
.kv dd { margin: 0; }
.plain { list-style: none; padding: 0; margin: 0 0 0.5rem; }
.plain li { padding: 0.2rem 0; }
.bad-text { color: var(--bad); }
</style>
