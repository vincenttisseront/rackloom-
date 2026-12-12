<script setup lang="ts">
// Diffusion du projet (ADR-0023, vague 6a) : quelles catégories partent vers quel canal Teams ou Slack.
// Un message ne porte qu'un titre, le projet et un lien vers Rackloom ; y répondre n'approuve rien.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))
const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const form = reactive<{ channel: string; categories: string[] }>({ channel: '', categories: ['approvals', 'failures'] })

async function load() {
  data.value = await api.get(`/projects/${slug.value}/notifications`)
  if (!form.channel) form.channel = data.value.channels.find((c: any) => !data.value.routes.some((r: any) => r.channel.slug === c.slug))?.slug || ''
}
onMounted(async () => {
  try {
    await load()
  } catch (e) {
    error.value = errorText(e)
  }
})
async function run(fn: () => Promise<any>, done: string) {
  busy.value = true
  error.value = null
  notice.value = null
  try {
    data.value = await fn()
    notice.value = done
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
function add() {
  const label = data.value.channels.find((c: any) => c.slug === form.channel)?.title || form.channel
  return run(() => api.post(`/projects/${slug.value}/notifications/routes`, { channel: form.channel, categories: form.categories }),
    `Les messages choisis partiront vers « ${label} ».`).then(() => { form.channel = free.value[0]?.slug || '' })
}
function revoke(r: any) {
  return run(() => api.post(`/projects/${slug.value}/notifications/routes/${r.id}/revoke`, {}), `Règle vers « ${r.channel.title} » retirée.`)
}
const free = computed(() => (data.value?.channels || []).filter((c: any) => !data.value.routes.some((r: any) => r.channel.slug === c.slug)))
const STATUS: Record<string, string> = { pending: 'en attente', sending: 'en cours', delivered: 'envoyé', simulated: 'simulé', failed: 'en échec', abandoned: 'abandonné' }
const fmt = (iso: string) => new Date(iso).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project.name || slug }}</NuxtLink> › Notifications
        </div>
        <h1>Notifications du projet</h1>
        <p class="small muted">Ce qui part vers Teams ou Slack. Chaque personne règle ses propres e-mails dans <NuxtLink to="/mes-notifications">Mes notifications</NuxtLink>.</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="diff-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="diff-notice">{{ notice }}</div>

    <section v-if="data" class="card question" aria-labelledby="diff-title">
      <div class="q-main">
        <h2 id="diff-title">Règles de diffusion</h2>
        <ul v-if="data.routes.length" class="routes" data-testid="diff-routes">
          <li v-for="r in data.routes" :key="r.id">
            <div>
              <strong>{{ r.channel.title }}</strong> <span class="small muted">{{ r.channel.kind_label }}</span>
              <div class="tags"><span v-for="c in r.categories" :key="c.key" class="badge neutral">{{ c.label }}</span></div>
              <span class="small muted">par {{ r.by }}</span>
            </div>
            <button v-if="data.can_edit" type="button" class="link" @click="revoke(r)">Retirer</button>
          </li>
        </ul>
        <p v-else class="empty">Aucune règle : les messages restent dans Rackloom.</p>

        <template v-if="data.can_edit">
          <h3 class="sub">Ajouter une règle</h3>
          <p v-if="!data.channels.length" class="small"><span class="badge neutral">non disponible</span> aucun canal Teams ou Slack configuré par l’administrateur.</p>
          <template v-else-if="free.length">
            <label for="diff-channel" class="q-label">Canal</label>
            <select id="diff-channel" v-model="form.channel" data-testid="diff-channel">
              <option v-for="c in free" :key="c.slug" :value="c.slug">{{ c.title }} ({{ c.kind_label }}{{ c.simulated ? ', simulé' : '' }})</option>
            </select>
            <fieldset class="cats">
              <legend class="q-label">Catégories</legend>
              <label v-for="c in data.categories" :key="c.key" class="check">
                <input v-model="form.categories" type="checkbox" :value="c.key" :data-testid="`diff-cat-${c.key}`"> {{ c.label }}
              </label>
            </fieldset>
            <button type="button" class="primary" :disabled="busy || !form.channel || !form.categories.length" data-testid="diff-add" @click="add">Ajouter</button>
          </template>
          <p v-else class="small muted">Chaque canal reçoit déjà les messages du projet.</p>
        </template>
      </div>
      <StepCoach wizard="diffusion" step="regles" title="Ce qui part vers Teams ou Slack" :project="slug" :values="{}" :observed="data.channels.some((c: any) => c.simulated) ? ['channel_simulated'] : []" />
    </section>

    <section v-if="data?.deliveries.length" class="card" aria-labelledby="diff-sent-title" data-testid="diff-deliveries">
      <h2 id="diff-sent-title">Derniers messages</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Message</th><th scope="col">Canal</th><th scope="col">État</th><th scope="col">Quand</th></tr></thead>
          <tbody>
            <tr v-for="(d, i) in data.deliveries" :key="i">
              <th scope="row">{{ d.title }}<div class="small muted">{{ d.category }}</div></th>
              <td class="small">{{ d.channel }}</td>
              <td><span class="badge" :class="d.status === 'failed' ? 'bad' : d.status === 'delivered' ? 'ok' : d.status === 'simulated' ? 'sim' : 'neutral'">{{ STATUS[d.status] || d.status }}</span></td>
              <td class="small muted">{{ fmt(d.created_at) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
.q-main { min-width: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.routes { list-style: none; margin: 0; padding: 0; }
.routes li { display: flex; justify-content: space-between; gap: 1rem; align-items: flex-start; padding: 0.6rem 0; border-top: 1px solid var(--border); }
.tags { display: flex; flex-wrap: wrap; gap: 0.3rem; margin: 0.3rem 0; }
.sub { font-size: 0.78rem; margin: 0.75rem 0 0; }
.cats { border: 0; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); gap: 0.35rem 1rem; }
.check { display: flex; gap: 0.5rem; align-items: center; font-size: 0.75rem; }
.table-scroll { overflow-x: auto; }
@media (max-width: 720px) { .question { grid-template-columns: minmax(0, 1fr); } }
</style>
