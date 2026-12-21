<script setup lang="ts">
// Brouillons d'assistant à reprendre (ADR-0023, évolution n° 1) : ceux de la personne seule, sur tout appareil.
const api = useApi()
const drafts = ref<any[]>([])
const PATHS: Record<string, (p: string | null, key: string) => string> = {
  cadrage: p => `/projets/${p}/cadrage`,
  app: (p, k) => `/projets/${p}/applications/${k === 'main' ? 'nouvelle' : k}`,
  access: p => `/projets/${p}/acces`,
  ci_trust: p => `/projets/${p}/ci`,
  repos: p => `/projets/${p}/depots`,
  repo_read: p => `/projets/${p}/depot`,
  assembly: p => `/projets/${p}/assemblage`,
  demande: p => `/projets/${p}/nouvelle`,
  awx_import: () => '/admin/import-awx',
  ci_issuer: () => '/admin/ci',
  deployer: () => '/deployer',
}
onMounted(async () => {
  try {
    drafts.value = (await api.get('/me/drafts')).drafts.filter((d: any) => PATHS[d.wizard])
  } catch {
    drafts.value = []
  }
})
</script>

<template>
  <section v-if="drafts.length" class="card" aria-labelledby="drafts-title" data-testid="drafts-card">
    <h2 id="drafts-title">Reprendre où vous en étiez</h2>
    <p class="small muted">Brouillons enregistrés automatiquement, visibles par vous seul et repris sur tous vos appareils. Ils n’ont aucune valeur tant qu’ils ne sont pas publiés.</p>
    <div class="table-scroll">
      <table>
        <thead><tr><th scope="col">Assistant</th><th scope="col">Projet</th><th scope="col">Dernière saisie</th><th scope="col"><span class="sr-only">Reprendre</span></th></tr></thead>
        <tbody>
          <tr v-for="d in drafts" :key="`${d.wizard}-${d.project}-${d.key}`" :data-testid="`draft-${d.wizard}`">
            <th scope="row">{{ d.wizard_label }}<div v-if="d.title" class="small muted">{{ d.title }}</div></th>
            <td>{{ d.project_name || (d.wizard === 'deployer' ? '—' : 'Administration') }}</td>
            <td class="small">{{ dateTime(d.updated_at) }}<span v-if="d.device" class="muted"> · {{ d.device }}</span></td>
            <td><NuxtLink class="button small-btn" :to="PATHS[d.wizard]!(d.project, d.key)">Reprendre</NuxtLink></td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
