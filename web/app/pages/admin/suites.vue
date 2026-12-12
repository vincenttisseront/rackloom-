<script setup lang="ts">
// Suites de questions versionnées (ADR-0022) : chargées depuis catalog/prompts, immuables,
// évaluées au chargement par leurs scénarios. Lecture seule : une nouvelle version passe par le dépôt.
const api = useApi()
const suites = ref<any[]>([])
const selected = ref<any | null>(null)
const error = ref<string | null>(null)
const targets: Record<string, string> = { project_context: 'Fiche projet', need: 'Demande de déploiement', wizard_coach: 'Accompagnement des étapes' }

onMounted(async () => {
  try {
    suites.value = await api.get('/prompt-suites')
  } catch (e) {
    error.value = errorText(e)
  }
})

async function open(s: any) {
  try {
    selected.value = await api.get(`/prompt-suites/${s.slug}/${s.version}`)
  } catch (e) {
    error.value = errorText(e)
  }
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Suites de questions</h1>
        <p class="small muted">
          Questions et accompagnements utilisés par l’assistant de cadrage et le formulaire de demande. Une version
          chargée ne change plus ; ses scénarios d’évaluation sont rejoués à chaque chargement.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
    <section class="card" aria-label="Suites chargées" data-testid="suites-list">
      <p v-if="!suites.length && !error" class="empty">Aucune suite chargée.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Suite</th><th scope="col">Version</th><th scope="col">Cible</th><th scope="col">Étapes</th>
              <th scope="col">Questions</th><th scope="col">Évaluation</th><th scope="col">Empreinte</th><th scope="col">Chargée le</th><th scope="col" />
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in suites" :key="`${s.slug}@${s.version}`" :data-testid="`suite-${s.slug}`">
              <td>{{ s.title }}<div class="mono small muted">{{ s.slug }}</div></td>
              <td>{{ s.version }}</td>
              <td>{{ targets[s.target] || s.target }}</td>
              <td>{{ s.steps_count }}</td>
              <td>{{ s.questions_count }}</td>
              <td>
                <span v-if="s.evaluation.length" class="badge ok">{{ s.evaluation.length }} scénario(s) conformes</span>
                <span v-else class="badge neutral">sans scénario</span>
              </td>
              <td class="mono small">{{ s.digest.slice(0, 12) }}</td>
              <td class="small">{{ dateTime(s.loaded_at) }}</td>
              <td><button type="button" @click="open(s)">Voir</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <section v-if="selected" class="card" :aria-label="selected.title" data-testid="suite-detail">
      <h2>{{ selected.title }} <span class="small muted mono">{{ selected.slug }}@{{ selected.version }}</span></h2>
      <p class="small muted">{{ selected.description }}</p>
      <div v-if="selected.target === 'wizard_coach'" class="table-scroll">
        <table data-testid="suite-coach-steps">
          <thead><tr><th scope="col">Assistant / étape</th><th scope="col">Étape</th><th scope="col">Ce que l’assistant accompagne</th></tr></thead>
          <tbody>
            <tr v-for="st in (selected.steps as any[])" :key="st.id">
              <td class="mono small">{{ st.id }}</td><td>{{ st.title }}</td><td class="small">{{ st.guidance }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-for="(st, i) in (selected.target === 'wizard_coach' ? [] : (selected.steps as any[]))" :key="st.id">
        <h3>Étape {{ Number(i) + 1 }} · {{ st.title }}</h3>
        <p v-if="st.intro" class="small muted">{{ st.intro }}</p>
        <div class="table-scroll">
          <table>
            <thead><tr><th scope="col">Champ</th><th scope="col">Question</th><th scope="col">Accompagnement</th></tr></thead>
            <tbody>
              <tr v-for="q in st.questions" :key="q.field">
                <td class="mono small">{{ q.field }}</td>
                <td>{{ q.text }}</td>
                <td class="small">{{ q.help }}<div v-if="q.example" class="muted">Exemple : « {{ q.example }} »</div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <template v-if="selected.evaluation.length">
        <h3>Scénarios d’évaluation</h3>
        <div class="table-scroll">
          <table>
            <thead><tr><th scope="col">Scénario</th><th scope="col">Attendu</th><th scope="col">Obtenu</th></tr></thead>
            <tbody>
              <tr v-for="ev in selected.evaluation" :key="ev.name">
                <td>{{ ev.name }}</td><td class="mono small">{{ ev.expect }}</td>
                <td><span class="badge ok">{{ ev.result }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>
  </div>
</template>
