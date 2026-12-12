<script setup lang="ts">
// Accès Linux liés à la demande (ADR-0022, vague 3) : comptes figés, empreinte engagée par
// l'approbation et instantané de ce qui était posé avant. Lecture seule.
const props = defineProps<{ changeId: string }>()
const api = useApi()
const row = ref<any | null>(null)
const error = ref<string | null>(null)
const openFile = ref<string | null>(null)

onMounted(async () => {
  try {
    row.value = await api.get(`/changes/${props.changeId}/access-apply`)
  } catch (e) {
    error.value = errorText(e)
  }
})
const labels: Record<string, string> = {
  added: 'Ajouté', removed: 'Retiré', modified: 'Modifié', unchanged: 'Inchangé', locked: 'Verrouillé', unlocked: 'Déverrouillé',
}
const tone: Record<string, string> = { added: 'ok', removed: 'bad', modified: 'warn', unchanged: 'neutral', locked: 'bad', unlocked: 'ok' }
</script>

<template>
  <section class="card" aria-labelledby="access-apply-title" data-testid="access-apply-panel">
    <h2 id="access-apply-title">Accès Linux</h2>
    <p v-if="error" class="small muted">{{ error }}</p>
    <template v-else-if="row">
      <p class="small">
        Version {{ row.access_version }} sur <span class="mono">{{ row.host?.label }}</span>
        · <span class="badge info">{{ row.state_label }}</span> <SimBadge v-if="row.simulated" />
      </p>
      <p class="small muted">
        <template v-if="row.snapshot">Instantané avant modification : version {{ row.snapshot.access_version }}.</template>
        <template v-else>Première application sur cette machine.</template>
        Aucun compte supprimé : un compte sans accès est verrouillé. Empreinte : <span class="mono">{{ row.rendered_digest.slice(0, 16) }}</span>
      </p>
      <div class="table-scroll">
        <table data-testid="access-apply-accounts">
          <thead><tr><th scope="col">Identifiant</th><th scope="col">Personne ou usage</th><th scope="col">Avant</th><th scope="col">Après</th><th scope="col">Changement</th></tr></thead>
          <tbody>
            <tr v-for="a in row.account_rows" :key="a.login">
              <th scope="row" class="mono">{{ a.login }}</th>
              <td>{{ a.display }}</td>
              <td>{{ a.before }}</td>
              <td>{{ a.after }}</td>
              <td><span class="badge" :class="tone[a.change]">{{ labels[a.change] }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Fichier</th><th scope="col">Changement</th><th scope="col"><span class="sr-only">Contenu</span></th></tr></thead>
          <tbody>
            <tr v-for="f in row.file_rows" :key="f.path">
              <th scope="row" class="mono small">{{ f.path }}</th>
              <td><span class="badge" :class="tone[f.change]">{{ labels[f.change] }}</span></td>
              <td><button type="button" @click="openFile = openFile === f.path ? null : f.path">{{ openFile === f.path ? 'Masquer' : 'Voir' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <pre v-if="openFile" class="file-view">{{ row.rendered.files.find((f: any) => f.path === openFile)?.content }}</pre>
      <NuxtLink :to="`/projets/${row.rendered.project}/acces`" class="small">Ouvrir les accès du projet</NuxtLink>
    </template>
  </section>
</template>

<style scoped>
.file-view { max-height: 18rem; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; background: var(--surface-2); padding: 0.6rem; border-radius: var(--radius); font-size: 0.8em; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
