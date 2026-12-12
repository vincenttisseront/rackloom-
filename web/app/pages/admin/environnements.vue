<script setup lang="ts">
const api = useApi()
const { guarded } = useStepUp()
const environments = ref<any[]>([])
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const reasons = reactive<Record<string, string>>({})

async function toggleReadiness(env: any) {
  busy.value = true
  error.value = null
  notice.value = null
  try {
    const required = !env.readiness_required
    const r: any = await guarded('modifier la politique de l’environnement', () =>
      api.post(`/admin/environments/${env.id}/readiness`, { required, reason: reasons[env.id] || '' }))
    envChanged({ id: env.id, readiness_required: r.readiness.required })
    reasons[env.id] = ''
    notice.value = `Politique de ${env.project?.name || ''} / ${env.name} : version ${r.policy_version}, grille ${r.readiness.required ? 'exigée' : 'indicative'}.`
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  try {
    environments.value = await api.get('/admin/environments')
  } catch (e) {
    error.value = errorText(e)
  }
})

function envChanged(updated: any) {
  environments.value = environments.value.map(e => (e.id === updated.id ? { ...e, ...updated } : e))
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Environnements</h1>
        <p class="small muted">Gel d'urgence : suspend le démarrage de tout job d'écriture d'un environnement, avec un motif audité.</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
    <div v-if="notice" class="banner ok" role="status" data-testid="readiness-policy-notice">{{ notice }}</div>
    <section class="card" aria-label="Environnements de tous les projets">
      <p v-if="!environments.length && !error" class="empty">Aucun environnement.</p>
      <EnvironmentTable v-else :environments="environments" show-project @changed="envChanged" />
    </section>
    <section class="card" aria-labelledby="readiness-policy-title" data-testid="readiness-policy">
      <h2 id="readiness-policy-title">Grille « prêt à déployer »</h2>
      <p class="small muted">
        Exigée : une demande de déploiement n’est pas soumise tant qu’un point bloquant de la fiche projet manque.
        Indicative : la grille est affichée sans bloquer. Chaque changement crée une version de la politique.
      </p>
      <div class="table-scroll">
        <table>
          <thead>
            <tr><th scope="col">Projet</th><th scope="col">Environnement</th><th scope="col">Grille</th><th scope="col">Motif</th><th scope="col">Action</th></tr>
          </thead>
          <tbody>
            <tr v-for="e in environments" :key="`ready-${e.id}`" :data-testid="`readiness-policy-${e.project?.slug}-${e.slug}`">
              <td>{{ e.project?.name }}</td>
              <td>{{ e.name }} <span v-if="e.is_production" class="badge warn prod-badge">Production</span></td>
              <td><span class="badge" :class="e.readiness_required ? 'ok' : 'neutral'">{{ e.readiness_required ? 'Exigée' : 'Indicative' }}</span></td>
              <td><input v-model="reasons[e.id]" type="text" maxlength="500" :aria-label="`Motif pour ${e.name}`" placeholder="Motif"></td>
              <td>
                <button type="button" :disabled="busy || !(reasons[e.id] || '').trim()" :data-testid="`toggle-readiness-${e.project?.slug}-${e.slug}`" @click="toggleReadiness(e)">
                  {{ e.readiness_required ? 'Rendre indicative' : 'Exiger' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
