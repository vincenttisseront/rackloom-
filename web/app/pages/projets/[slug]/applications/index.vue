<script setup lang="ts">
// Applications conteneurisées d'un projet (ADR-0022, vague 2) : une ligne par application, la
// version en vigueur et ce qui tourne dans chaque environnement. Les valeurs techniques (réseaux,
// routes, nom d'hôte) sont choisies par le serveur ; cette page ne fait qu'afficher.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))
const data = ref<any | null>(null)
const error = ref<string | null>(null)

const exposureLabels: Record<string, string> = {
  none: 'Aucune', internal: 'Interne', partner: 'Partenaires', public: 'Internet',
}
const sizeLabels: Record<string, string> = { small: 'Petite', medium: 'Moyenne', large: 'Grande' }

onMounted(async () => {
  try {
    data.value = await api.get(`/projects/${slug.value}/apps`)
  } catch (e) {
    error.value = errorText(e)
  }
})
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Applications
        </div>
        <h1>Applications conteneurisées</h1>
        <p class="small muted">
          Vous décrivez l’application (image, port, exposition souhaitée) ; Rackloom choisit les réseaux, les volumes,
          les limites, le nom d’hôte et la route Traefik, puis chaque livraison passe par un plan et une approbation.
        </p>
      </div>
      <div class="actions">
        <NuxtLink
          v-if="data?.can_edit" class="button primary" :to="`/projets/${slug}/applications/nouvelle`"
          data-testid="new-app"
        >Nouvelle application</NuxtLink>
      </div>
    </div>

    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>

    <section class="card" aria-labelledby="hosts-title" data-testid="app-hosts">
      <h2 id="hosts-title">Hôtes d’applications par environnement</h2>
      <div v-if="data" class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Environnement</th>
              <th scope="col">Hôtes d’applications</th>
              <th scope="col">Que faire</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in data.environments" :key="e.slug" :data-testid="`app-hosts-${e.slug}`">
              <th scope="row">{{ e.name }} <span class="small muted">({{ e.kind }})</span></th>
              <td>
                <span class="badge" :class="e.hosts ? 'ok' : 'neutral'">{{ e.hosts }}</span>
              </td>
              <td class="small">
                <template v-if="e.hosts">Les livraisons de cet environnement visent cet hôte.</template>
                <template v-else-if="data.host_template">
                  Demandez d’abord un service
                  <NuxtLink :to="`/projets/${slug}/nouvelle?template=docker-host`">« Hôte d’applications conteneurisées »</NuxtLink>.
                </template>
                <template v-else>
                  Non disponible : le template « Hôte d’applications conteneurisées » n’est pas encore publié.
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" aria-labelledby="apps-title" data-testid="apps-table">
      <h2 id="apps-title">Applications</h2>
      <p v-if="data && !data.apps.length" class="empty">
        Aucune application déclarée.
        <template v-if="data.can_edit">L’assistant « Nouvelle application » vous guide étape par étape.</template>
      </p>
      <div v-else-if="data" class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Application</th>
              <th scope="col">Version</th>
              <th scope="col">Image</th>
              <th scope="col">Exposition</th>
              <th scope="col">Taille</th>
              <th v-for="e in data.environments" :key="e.slug" scope="col">{{ e.name }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="a in data.apps" :key="a.slug" :data-testid="`app-row-${a.slug}`">
              <th scope="row">
                <NuxtLink :to="`/projets/${slug}/applications/${a.slug}`">{{ a.title }}</NuxtLink>
                <div class="small muted mono">{{ a.slug }}</div>
              </th>
              <td>v{{ a.version }}</td>
              <td class="mono small">{{ a.image }}</td>
              <td>{{ exposureLabels[a.exposure] || a.exposure }}</td>
              <td>{{ sizeLabels[a.size] || a.size }}</td>
              <td v-for="e in a.environments" :key="e.environment" class="small">
                <template v-if="e.deployed_version">
                  <span class="badge ok">v{{ e.deployed_version }}</span> <SimBadge />
                  <div v-if="e.hostname" class="mono">{{ e.hostname }}</div>
                </template>
                <span v-else class="muted">Non déployée</span>
                <div v-if="e.pending_version">
                  <NuxtLink :to="`/demandes/${e.pending_change_id}`">v{{ e.pending_version }} en demande</NuxtLink>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
td { overflow-wrap: anywhere; }
</style>
