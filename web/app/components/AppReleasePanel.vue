<script setup lang="ts">
// Livraison d'application liée à la demande (ADR-0022) : rendu figé, empreinte engagée par
// l'approbation et instantané de ce qui tournait avant. Lecture seule.
const props = defineProps<{ changeId: string }>()
const api = useApi()
const release = ref<any | null>(null)
const error = ref<string | null>(null)
const openFile = ref<string | null>(null)

onMounted(async () => {
  try {
    release.value = await api.get(`/changes/${props.changeId}/app-release`)
  } catch (e) {
    error.value = errorText(e)
  }
})
const labels: Record<string, string> = { added: 'Ajouté', removed: 'Retiré', modified: 'Modifié', unchanged: 'Inchangé' }
const tone: Record<string, string> = { added: 'ok', removed: 'bad', modified: 'warn', unchanged: 'neutral' }
</script>

<template>
  <section class="card" aria-labelledby="app-release-title" data-testid="app-release-panel">
    <h2 id="app-release-title">Livraison d’application</h2>
    <p v-if="error" class="small muted">{{ error }}</p>
    <template v-else-if="release">
      <p class="small muted">Rendu calculé par Rackloom à partir de la version choisie, figé à l'ouverture de la demande et couvert par l'approbation.</p>
      <p class="small">
        <strong>{{ release.app }}</strong> version {{ release.app_version }} sur {{ release.host?.label }}
        · <span class="badge info">{{ release.state_label }}</span> <SimBadge v-if="release.simulated" />
      </p>
      <p v-if="release.hostname" class="small">Nom d’hôte : <span class="mono">{{ release.hostname }}</span> · DNS non disponible (ADR-0018)</p>
      <p class="small muted">
        <template v-if="release.snapshot">Instantané avant modification : version {{ release.snapshot.app_version }}.</template>
        <template v-else>Première livraison dans cet environnement.</template>
        Empreinte du rendu : <span class="mono">{{ release.rendered_digest.slice(0, 16) }}</span>
      </p>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Fichier</th><th scope="col">Changement</th><th scope="col"><span class="sr-only">Contenu</span></th></tr></thead>
          <tbody>
            <tr v-for="f in release.file_rows" :key="f.path">
              <th scope="row" class="mono small">{{ f.path }}</th>
              <td><span class="badge" :class="tone[f.change]">{{ labels[f.change] }}</span></td>
              <td><button type="button" @click="openFile = openFile === f.path ? null : f.path">{{ openFile === f.path ? 'Masquer' : 'Voir' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <pre v-if="openFile" class="file-view">{{ release.rendered.files.find((f: any) => f.path === openFile)?.content }}</pre>
      <NuxtLink v-if="release.app" :to="`/projets/${release.rendered.project}/applications/${release.app}`" class="small">Ouvrir l’application</NuxtLink>
    </template>
  </section>
</template>

<style scoped>
.file-view { max-height: 18rem; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; background: var(--surface-2); padding: 0.6rem; border-radius: var(--radius); font-size: 0.8em; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
