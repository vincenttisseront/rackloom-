<script setup lang="ts">
// Qualité de l'IA (ADR-0023, vague 5b, évolution 15) : ce que Rackloom consigne déjà sur l'assistant,
// agrégé en comptes. Aucune saisie, aucun conseil, aucune donnée de projet ne sort de cet écran.
const route = useRoute()
const router = useRouter()
const api = useApi()
const data = ref<any | null>(null)
const error = ref<string | null>(null)
const days = ref(Number(route.query.jours) || 30)

const OUTCOMES: Record<string, string> = { ok: 'revalidée', rejected: 'refusée', non_revalidé: 'sans revalidation' }

async function load() {
  error.value = null
  try {
    data.value = await api.get(`/insights/ai-quality?days=${days.value}`)
    router.replace({ query: { jours: String(days.value) } })
  } catch (e) {
    data.value = null
    error.value = errorText(e)
  }
}
onMounted(load)
watch(days, load)
const pct = (v: number | null) => (v === null || v === undefined ? '—' : `${v} %`)
const observed = computed(() => {
  const out: string[] = []
  if (data.value?.watch.length) out.push('rejection_high')
  const a = data.value?.coach.suggestions.acceptance_rate
  if (a !== null && a !== undefined && a < 40) out.push('acceptance_low')
  return out
})
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Qualité de l’IA</h1>
        <p class="small muted">{{ data?.note || 'Comptes seulement : aucune saisie ni aucun conseil ne sort de cet écran.' }}</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="aiq-error">{{ error }}</div>

    <section class="card question" aria-labelledby="aiq-title">
      <div class="q-main">
        <h2 id="aiq-title">Accompagnement des étapes</h2>
        <fieldset class="periods">
          <legend class="sr-only">Période</legend>
          <label v-for="d in [7, 30, 90]" :key="d" :class="{ on: days === d }">
            <input v-model.number="days" type="radio" :value="d" class="sr-only" :data-testid="`aiq-days-${d}`">{{ d }} jours
          </label>
        </fieldset>
        <template v-if="data">
          <div class="sum" data-testid="aiq-summary">
            <div class="sum-item"><span class="n">{{ data.coach.turns }}</span><span class="l">conseil(s) demandés</span></div>
            <div class="sum-item ok"><span class="n">{{ pct(data.coach.suggestions.acceptance_rate) }}</span><span class="l">des suggestions décidées sont retenues</span></div>
            <div class="sum-item" :class="{ warn: (data.coach.rejection_rate || 0) >= 20 }"><span class="n">{{ pct(data.coach.rejection_rate) }}</span><span class="l">refusés par le serveur</span></div>
            <div class="sum-item"><span class="n">{{ pct(data.coach.unavailable_rate) }}</span><span class="l">assistant indisponible</span></div>
          </div>
          <p class="small">
            {{ data.coach.suggestions.offered }} suggestion(s) proposée(s) : {{ data.coach.suggestions.applied }} appliquée(s),
            {{ data.coach.suggestions.dismissed }} écartée(s), {{ data.coach.suggestions.undecided }} sans décision.
            <span v-if="data.coach.simulated_share" class="badge sim">Simulé : {{ data.coach.simulated_share }} % par l’assistant fictif</span>
          </p>
          <p v-if="data.trend" class="small muted">
            Contre la période précédente : suggestions retenues {{ data.trend.acceptance_delta >= 0 ? '+' : '' }}{{ data.trend.acceptance_delta }} points,
            refus {{ data.trend.rejection_delta >= 0 ? '+' : '' }}{{ data.trend.rejection_delta }} points.
          </p>
          <div v-if="data.coach.rejection_codes.length" data-testid="aiq-codes">
            <h3 class="sub">Motifs de refus</h3>
            <ul class="codes">
              <li v-for="c in data.coach.rejection_codes" :key="c.code"><span class="badge warn">{{ c.count }}</span> {{ c.label }}</li>
            </ul>
          </div>
        </template>
      </div>
      <StepCoach wizard="qualite" step="lecture" title="Lire la qualité de l’IA" :values="{}" :observed="observed" />
    </section>

    <section v-if="data?.coach.steps.length" class="card" aria-labelledby="aiq-steps-title" data-testid="aiq-steps">
      <h2 id="aiq-steps-title">Par étape</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Assistant</th><th scope="col">Étape</th><th scope="col">Conseils</th><th scope="col">Refus du serveur</th><th scope="col">Suggestions</th><th scope="col">Retenues</th></tr></thead>
          <tbody>
            <tr v-for="s in data.coach.steps" :key="`${s.wizard}/${s.step}`">
              <th scope="row">{{ s.wizard_label }}</th>
              <td>{{ s.step_label }}</td>
              <td>{{ s.turns }}</td>
              <td><span :class="{ 'badge warn': (s.rejection_rate || 0) >= 20 }">{{ pct(s.rejection_rate) }}</span></td>
              <td>{{ s.offered }}</td>
              <td>{{ pct(s.acceptance_rate) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="data.watch.length" class="small">À revoir dans la suite d’accompagnement : <strong v-for="(w, i) in data.watch" :key="`${w.wizard}/${w.step}`">{{ i ? ', ' : '' }}{{ w.label }}</strong>. <NuxtLink to="/admin/suites">Ouvrir les suites</NuxtLink></p>
    </section>

    <div v-if="data" class="grid-2">
      <section class="card" aria-labelledby="aiq-asm-title" data-testid="aiq-assembly">
        <h2 id="aiq-asm-title">Phrase → parcours</h2>
        <dl class="kv">
          <dt>Propositions</dt><dd>{{ data.assembly.proposals }}</dd>
          <dt>Revalidées</dt><dd>{{ data.assembly.ok }}</dd>
          <dt>Refusées</dt><dd>{{ pct(data.assembly.rejection_rate) }}</dd>
        </dl>
        <p class="small muted">Réponses du chat : {{ data.chat.answers }}<template v-for="o in data.chat.outcomes" :key="o.outcome"> · {{ OUTCOMES[o.outcome] || o.outcome }} {{ o.share }} %</template></p>
      </section>
      <section class="card" aria-labelledby="aiq-eval-title" data-testid="aiq-eval">
        <h2 id="aiq-eval-title">Banc d’évaluation</h2>
        <ul v-if="data.eval.length" class="plain">
          <li v-for="e in data.eval" :key="`${e.adapter}-${e.model}-${e.prompt}`">
            <span class="badge" :class="e.verdict === 'passed' ? 'ok' : 'bad'">{{ e.verdict === 'passed' ? 'réussi' : 'échoué' }}</span>
            {{ e.model }} <span class="muted">· {{ e.prompt }}</span>
            <span v-if="e.simulated" class="badge sim">Simulé</span>
          </li>
        </ul>
        <p v-else class="small muted">Aucun passage du banc pour l’instant. <NuxtLink to="/admin/connecteurs">Lancer le banc</NuxtLink></p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
.q-main { min-width: 0; }
.periods { border: 0; margin: 0.25rem 0 0.75rem; padding: 0; display: inline-flex; border: 1px solid var(--border-strong); border-radius: 999px; overflow: hidden; }
.periods label { padding: 0.3rem 0.8rem; font-size: 0.72rem; cursor: pointer; color: var(--muted); }
.periods label.on { background: var(--primary-soft); color: var(--primary-text); }
.periods label:focus-within { outline: 2px solid var(--primary-hover); outline-offset: -2px; }
.sub { font-size: 0.78rem; margin: 0.9rem 0 0.35rem; }
.codes, .plain { list-style: none; padding: 0; margin: 0; }
.codes li, .plain li { padding: 0.2rem 0; }
.table-scroll { overflow-x: auto; }
.kv { display: grid; grid-template-columns: max-content 1fr; gap: 0.3rem 1rem; margin: 0 0 0.6rem; }
.kv dt { color: var(--muted); }
.kv dd { margin: 0; }
@media (max-width: 720px) {
  .question { grid-template-columns: minmax(0, 1fr); }
}
</style>
