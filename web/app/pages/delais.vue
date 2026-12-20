<script setup lang="ts">
// Délais de bout en bout (ADR-0023, vague 5a, évolution 16) : demandes abouties de la période, par étape,
// calculés sur l'historique des états. Lecture seule. T03 : réussites réelles et demandes terminées en simulation
// ont chacune leurs chiffres ; rien n'est mélangé.
const route = useRoute()
const router = useRouter()
const api = useApi()
const data = ref<any | null>(null)
const error = ref<string | null>(null)
const days = ref(Number(route.query.jours) || 30)
const project = ref(typeof route.query.projet === 'string' ? route.query.projet : '')
const projects = ref<any[]>([])

async function load() {
  error.value = null
  try {
    const q = new URLSearchParams({ days: String(days.value) })
    if (project.value) q.set('project', project.value)
    data.value = await api.get(`/insights/lead-times?${q}`)
    router.replace({ query: { jours: String(days.value), ...(project.value ? { projet: project.value } : {}) } })
  } catch (e) {
    error.value = errorText(e)
  }
}
onMounted(async () => {
  try {
    projects.value = await api.get('/projects')
  } catch { /* la liste n'est qu'un filtre */ }
  await load()
})
watch([days, project], load)
const observed = computed(() => (data.value?.summary.bottleneck_key ? [`bottleneck_${data.value.summary.bottleneck_key}`] : []))
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs"><NuxtLink to="/tableau-de-bord">Tableau de bord</NuxtLink> › Délais</div>
        <h1>Délais de bout en bout</h1>
        <p class="small muted">{{ data?.note || 'Demandes abouties de la période, de la création à la fin de l’exécution.' }}</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>

    <section class="card question" aria-labelledby="lt-title">
      <div class="q-main">
        <h2 id="lt-title">Vue d’ensemble</h2>
        <div class="filters">
          <fieldset class="periods">
            <legend class="sr-only">Période</legend>
            <label v-for="d in [7, 30, 90]" :key="d" :class="{ on: days === d }">
              <input v-model.number="days" type="radio" :value="d" class="sr-only" :data-testid="`lt-days-${d}`">{{ d }} jours
            </label>
          </fieldset>
          <label class="sr-only" for="lt-project">Projet</label>
          <select id="lt-project" v-model="project" data-testid="lt-project">
            <option value="">Tous mes projets</option>
            <option v-for="p in projects" :key="p.slug" :value="p.slug">{{ p.name }}</option>
          </select>
        </div>
        <template v-if="data">
          <h3 class="cat" data-testid="lt-real-title">Réussites réelles</h3>
          <div class="sum" data-testid="lt-summary">
            <div class="sum-item" data-testid="lt-real"><span class="n">{{ data.summary.count }}</span><span class="l">demande(s) réellement réussie(s)</span></div>
            <div class="sum-item"><span class="n">{{ data.summary.median_label }}</span><span class="l">médiane</span></div>
            <div class="sum-item"><span class="n">{{ data.summary.p90_label }}</span><span class="l">9 demandes sur 10 en moins de</span></div>
            <div v-if="data.trend" class="sum-item" :class="data.trend.delta_percent > 0 ? 'warn' : 'ok'">
              <span class="n">{{ data.trend.delta_percent > 0 ? '+' : '' }}{{ data.trend.delta_percent }} %</span>
              <span class="l">{{ data.trend.label }} que la période précédente ({{ data.trend.previous_median_label }})</span>
            </div>
          </div>
          <template v-if="data.summary.count">
            <div class="stage-bar" role="img" :aria-label="data.summary.stages.map((s: any) => `${s.label} ${s.median_label}`).join(', ')" data-testid="lt-stages">
              <span v-for="s in data.summary.stages" :key="s.key" :class="`stage-${s.key}`" :style="{ width: `${s.share}%` }" />
            </div>
            <ul class="legend">
              <li v-for="s in data.summary.stages" :key="s.key" :class="{ strong: s.key === data.summary.bottleneck_key }">
                <span class="stage-dot" :class="`stage-${s.key}`" />{{ s.label }} : {{ s.median_label }} <span class="muted">({{ s.share }} %)</span>
              </li>
            </ul>
            <p v-if="data.summary.bottleneck" class="small">Étape la plus longue : <strong>{{ data.summary.bottleneck }}</strong>.</p>
          </template>
          <p v-else class="empty">Aucune demande réellement réussie sur la période.</p>

          <template v-if="data.summary.simulated_count">
            <h3 class="cat" data-testid="lt-simulated-title">Terminées en simulation <span class="badge sim">Simulé</span></h3>
            <div class="sum" data-testid="lt-simulated-summary">
              <div class="sum-item" data-testid="lt-simulated"><span class="n">{{ data.summary.simulated_count }}</span><span class="l">demande(s) terminée(s) en simulation</span></div>
              <div class="sum-item"><span class="n">{{ data.summary.simulated.median_label }}</span><span class="l">médiane</span></div>
              <div class="sum-item"><span class="n">{{ data.summary.simulated.p90_label }}</span><span class="l">9 demandes sur 10 en moins de</span></div>
            </div>
            <div class="stage-bar" role="img" :aria-label="data.summary.simulated.stages.map((s: any) => `${s.label} ${s.median_label}`).join(', ')" data-testid="lt-simulated-stages">
              <span v-for="s in data.summary.simulated.stages" :key="s.key" :class="`stage-${s.key}`" :style="{ width: `${s.share}%` }" />
            </div>
            <ul class="legend">
              <li v-for="s in data.summary.simulated.stages" :key="s.key">
                <span class="stage-dot" :class="`stage-${s.key}`" />{{ s.label }} : {{ s.median_label }} <span class="muted">({{ s.share }} %)</span>
              </li>
            </ul>
            <p class="small muted" data-testid="lt-simulated-note">{{ data.simulated_note }}</p>
          </template>
        </template>
      </div>
      <StepCoach wizard="delais" step="lecture" title="Lire les délais" :values="{}" :observed="observed" />
    </section>

    <section v-if="data?.scopes.length" class="card" aria-labelledby="lt-scopes-title" data-testid="lt-scopes">
      <h2 id="lt-scopes-title">Par projet et environnement</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Projet</th><th scope="col">Réussites réelles</th><th scope="col">Médiane</th><th scope="col">9 sur 10</th><th scope="col">Répartition</th><th scope="col">Étape la plus longue</th></tr></thead>
          <tbody>
            <tr v-for="s in data.scopes" :key="`${s.project}-${s.environment}`">
              <th scope="row">{{ s.project_name }}<div class="small muted">{{ s.environment_name || '—' }}<span v-if="s.is_production" class="badge warn prod-badge">Production</span></div></th>
              <td>{{ s.count }}<span v-if="s.simulated_count" class="badge sim" style="margin-left: 0.35rem">{{ s.simulated_count }} simulée(s)</span></td>
              <td>{{ s.median_label }}<div v-if="s.simulated_count" class="small muted">simulées : {{ s.simulated.median_label }}</div></td>
              <td>{{ s.p90_label }}<div v-if="s.simulated_count" class="small muted">simulées : {{ s.simulated.p90_label }}</div></td>
              <td class="bar-cell"><div class="stage-bar"><span v-for="x in s.stages" :key="x.key" :class="`stage-${x.key}`" :style="{ width: `${x.share}%` }" /></div></td>
              <td class="small">{{ s.bottleneck || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="data?.slowest.length" class="card" aria-labelledby="lt-slow-title" data-testid="lt-slowest">
      <h2 id="lt-slow-title">Les plus longues</h2>
      <ul class="slow">
        <li v-for="c in data.slowest" :key="c.change_id">
          <NuxtLink :to="`/demandes/${c.change_id}`"><span class="muted">{{ c.ref }}</span> {{ c.title }}</NuxtLink>
          <span v-if="c.simulated" class="badge sim">{{ c.outcome_label }}</span>
          <span class="small muted">{{ c.project }} · {{ c.environment_name }} · {{ c.total_label }} · surtout « {{ c.longest.toLowerCase() }} »</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.filters { display: flex; gap: 0.75rem; align-items: center; flex-wrap: wrap; margin: 0.25rem 0 0.75rem; }
.periods { border: 0; margin: 0; padding: 0; display: inline-flex; border: 1px solid var(--border-strong); border-radius: 999px; overflow: hidden; }
.periods label { padding: 0.3rem 0.8rem; font-size: 0.72rem; cursor: pointer; color: var(--muted); }
.periods label.on { background: var(--primary-soft); color: var(--primary-text); }
.periods label:focus-within { outline: 2px solid var(--primary-hover); outline-offset: -2px; }
.legend { list-style: none; padding: 0; margin: 0.6rem 0; display: flex; flex-wrap: wrap; gap: 0.35rem 1rem; font-size: 0.72rem; }
.legend .strong { font-weight: 600; }
.cat { font-size: 0.8rem; margin: 0.9rem 0 0.4rem; display: flex; align-items: center; gap: 0.4rem; }
.bar-cell { min-width: 8rem; }
.badge.warn { margin-left: 0.35rem; }
.slow { list-style: none; margin: 0; padding: 0; }
.slow li { display: flex; flex-direction: column; gap: 0.15rem; padding: 0.5rem 0; border-top: 1px solid var(--border); }
.slow li .badge { align-self: flex-start; }
.slow a { color: var(--text); text-decoration: none; }
.slow a:hover { color: var(--primary-text); }
</style>
