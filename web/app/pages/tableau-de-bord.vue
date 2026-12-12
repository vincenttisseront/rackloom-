<script setup lang="ts">
// Tableau de bord (ADR-0023, vague 5a, évolution 13). Lecture seule, limitée aux projets de la personne :
// chaque chiffre mène à la page où l'on agit.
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
const SERVICE: Record<string, [string, string]> = {
  ready: ['prêt(s)', 'ok'], created_not_ready: ['pas encore prêt(s)', 'warn'], failed: ['en échec', 'bad'],
  unknown: ['inconnu(s)', 'neutral'], verification_unavailable: ['vérification indisponible', 'warn'],
}
const observed = computed(() => {
  const t = data.value?.totals
  if (!t) return []
  const codes: string[] = []
  if (t.drift) codes.push('drift')
  if (t.updates) codes.push('update_available')
  return codes
})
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

    <template v-if="data">
      <section class="card question" aria-labelledby="db-sum-title">
        <div class="q-main">
          <h2 id="db-sum-title">En bref</h2>
          <div class="sum" data-testid="db-summary">
            <NuxtLink to="/" class="sum-item" :class="{ warn: data.mine.actions }"><span class="n">{{ data.mine.actions }}</span><span class="l">action(s) pour vous</span></NuxtLink>
            <div class="sum-item" :class="{ warn: data.totals.to_approve }"><span class="n">{{ data.totals.to_approve }}</span><span class="l">demande(s) à approuver</span></div>
            <div class="sum-item"><span class="n">{{ data.totals.deployments }}</span><span class="l">déploiement(s) actif(s)</span></div>
            <div class="sum-item" :class="{ bad: data.totals.failed_services }"><span class="n">{{ data.totals.failed_services }}</span><span class="l">service(s) en échec</span></div>
            <div class="sum-item" :class="{ bad: data.totals.drift }"><span class="n">{{ data.totals.drift }}</span><span class="l">écart(s) de configuration</span></div>
            <div class="sum-item" :class="{ warn: data.totals.updates }"><span class="n">{{ data.totals.updates }}</span><span class="l">mise(s) à jour disponible(s)</span></div>
            <div class="sum-item ok"><span class="n">{{ data.totals.week_succeeded }}</span><span class="l">réussie(s) sur 7 jours</span></div>
            <div class="sum-item" :class="{ bad: data.totals.week_failed }"><span class="n">{{ data.totals.week_failed }}</span><span class="l">échec(s) sur 7 jours</span></div>
            <NuxtLink to="/delais" class="sum-item" data-testid="db-lead-time">
              <span class="n">{{ data.lead_time.median_label }}</span>
              <span class="l">délai médian, 30 jours<template v-if="data.lead_time.trend"> · {{ data.lead_time.trend.label }}</template></span>
            </NuxtLink>
          </div>
          <p v-if="data.lead_time.bottleneck" class="small muted">Étape la plus longue en médiane : {{ data.lead_time.bottleneck.toLowerCase() }}.</p>
        </div>
        <StepCoach wizard="tableau" step="lecture" title="Lire le tableau de bord" :values="{}" :observed="observed" />
      </section>

      <p v-if="!data.projects.length" class="empty-state" data-testid="db-empty">Aucun projet dans votre périmètre.</p>
      <div class="cards">
        <section v-for="p in data.projects" :key="p.slug" class="card project" :aria-labelledby="`db-${p.slug}`" :data-testid="`db-project-${p.slug}`">
          <header class="project-head">
            <h2 :id="`db-${p.slug}`"><NuxtLink :to="`/projets/${p.slug}`">{{ p.name }}</NuxtLink></h2>
            <div class="envs">
              <span v-for="e in p.environments" :key="e.slug" class="badge" :class="e.writable ? 'ok' : 'warn'" :title="e.label">{{ e.name }}<template v-if="!e.writable"> · {{ e.label.toLowerCase() }}</template></span>
            </div>
          </header>
          <dl class="groups">
            <div v-for="g in p.groups" :key="g.key" :class="{ dim: !g.count }"><dt>{{ g.label }}</dt><dd>{{ g.count }}</dd></div>
          </dl>
          <p class="small muted">
            {{ p.deployments }} déploiement(s)<template v-for="(n, s) in p.service" :key="s"> · {{ n }} {{ SERVICE[s]?.[0] || s }}</template>
            · 7 jours : {{ p.week.succeeded }} réussie(s), {{ p.week.failed }} échec(s)
            · délai médian {{ p.lead_time.median_label }}
          </p>
          <ul v-if="p.attention.length" class="attention" :data-testid="`db-attention-${p.slug}`">
            <li v-for="a in p.attention" :key="a.label"><span class="badge" :class="a.tone">!</span> <NuxtLink :to="a.href">{{ a.label }}</NuxtLink></li>
          </ul>
          <p v-else class="small ok-line">Rien à signaler.</p>
          <nav class="links" :aria-label="`Raccourcis ${p.name}`">
            <NuxtLink :to="`/projets/${p.slug}/etat`">État et mises à jour</NuxtLink>
            <NuxtLink :to="`/projets/${p.slug}/calendrier`">Calendrier</NuxtLink>
            <NuxtLink :to="`/delais?projet=${p.slug}`">Délais</NuxtLink>
          </nav>
        </section>
      </div>
    </template>
    <p v-else-if="!error" class="muted">Chargement…</p>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
.q-main { min-width: 0; }
.head-links { display: flex; gap: 1rem; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(22rem, 1fr)); gap: 1rem; }
.project-head { display: flex; justify-content: space-between; gap: 0.75rem; align-items: flex-start; flex-wrap: wrap; }
.project-head h2 { margin: 0; }
.project-head h2 a { color: var(--text); text-decoration: none; }
.project-head h2 a:hover { color: var(--primary-text); }
.envs { display: flex; gap: 0.3rem; flex-wrap: wrap; }
.groups { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0.4rem; margin: 0.85rem 0 0.6rem; }
.groups div { border: 1px solid var(--border); border-radius: var(--radius); padding: 0.4rem 0.5rem; }
.groups dt { font-size: 0.6rem; color: var(--muted); line-height: 1.25; }
.groups dd { margin: 0.15rem 0 0; font-weight: 600; font-variant-numeric: tabular-nums; }
.groups .dim { border-style: dashed; }
.groups .dim dd { color: var(--faint); font-weight: 500; }
.attention { list-style: none; margin: 0.5rem 0; padding: 0; }
.attention li { padding: 0.3rem 0; border-top: 1px solid var(--border); font-size: 0.72rem; }
.ok-line { color: var(--ok); }
.links { display: flex; gap: 0.9rem; flex-wrap: wrap; margin-top: 0.6rem; font-size: 0.72rem; }
.empty-state { border: 1px dashed var(--border-strong); border-radius: var(--radius-lg); padding: 1.25rem 1.35rem; }
@media (max-width: 720px) {
  .question { grid-template-columns: minmax(0, 1fr); }
  .groups { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .cards { grid-template-columns: minmax(0, 1fr); }
}
</style>
