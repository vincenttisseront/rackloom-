<script setup lang="ts">
// Mes notifications (ADR-0023, vague 6a) : les messages reçus dans Rackloom et ce qui part par e-mail.
// Un message n'est qu'un lien vers une page de Rackloom : y répondre n'approuve rien.
const api = useApi()
const inbox = ref<any[]>([])
const prefs = ref<any | null>(null)
const chosen = ref<string[]>([])
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)

async function load() {
  const [n, p] = await Promise.all([api.get('/notifications'), api.get('/me/notification-preferences')])
  inbox.value = n.items
  prefs.value = p
  chosen.value = [...p.email.categories]
}
onMounted(async () => {
  try {
    await load()
  } catch (e) {
    error.value = errorText(e)
  }
})
async function save() {
  busy.value = true
  error.value = null
  notice.value = null
  try {
    prefs.value = await api.put('/me/notification-preferences', { categories: chosen.value })
    chosen.value = [...prefs.value.email.categories]
    notice.value = chosen.value.length ? 'Envois par e-mail enregistrés.' : 'Plus aucun envoi par e-mail.'
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function markRead(n: any) {
  try {
    await api.post(`/notifications/${n.id}/read`, {})
    n.read_at = new Date().toISOString()
  } catch (e) {
    error.value = errorText(e)
  }
}
const fmt = (iso: string) => new Date(iso).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Mes notifications</h1>
        <p class="small muted">Les messages de vos projets dans Rackloom, et ceux que vous recevez par e-mail. Répondre à un message n’approuve rien.</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="mynotif-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="mynotif-notice">{{ notice }}</div>

    <section v-if="prefs" class="card" aria-labelledby="mail-title" data-testid="mynotif-email">
      <h2 id="mail-title">Par e-mail</h2>
      <template v-if="prefs.email.available">
        <p class="small">
          À votre adresse {{ prefs.email.address }}.
          <span v-if="prefs.email.simulated" class="badge sim">Simulé : rien ne part réellement</span>
        </p>
        <fieldset class="cats">
          <legend class="sr-only">Catégories reçues par e-mail</legend>
          <label v-for="c in prefs.categories" :key="c.key" class="check">
            <input v-model="chosen" type="checkbox" :value="c.key" :data-testid="`mynotif-${c.key}`"> {{ c.label }}
          </label>
        </fieldset>
        <p class="small muted">{{ prefs.note }}</p>
        <button type="button" class="primary" :disabled="busy" data-testid="mynotif-save" @click="save">Enregistrer</button>
      </template>
      <p v-else class="small"><span class="badge neutral">non disponible</span> {{ prefs.email.label.replace(/^non disponible : /, '') }}.</p>
    </section>

    <section class="card" aria-labelledby="inbox-title" data-testid="mynotif-inbox">
      <h2 id="inbox-title">Dans Rackloom</h2>
      <ul v-if="inbox.length" class="inbox">
        <li v-for="n in inbox" :key="n.id" :class="{ unread: !n.read_at }">
          <div class="inbox-main">
            <NuxtLink :to="n.href">{{ n.title }}</NuxtLink>
            <span class="small muted">{{ n.body }}</span>
          </div>
          <span class="small muted">{{ fmt(n.created_at) }}</span>
          <button v-if="!n.read_at" type="button" class="link small" @click="markRead(n)">Marquer comme lu</button>
        </li>
      </ul>
      <p v-else class="empty">Aucune notification.</p>
    </section>
  </div>
</template>

<style scoped>
.cats { border: 0; padding: 0; margin: 0.4rem 0 0.6rem; display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); gap: 0.35rem 1rem; }
.check { display: flex; gap: 0.5rem; align-items: center; }
.inbox { list-style: none; margin: 0; padding: 0; }
.inbox li { display: flex; gap: 0.75rem; align-items: center; padding: 0.55rem 0; border-top: 1px solid var(--border); flex-wrap: wrap; }
.inbox-main { flex: 1; min-width: 14rem; display: flex; flex-direction: column; gap: 0.15rem; }
.inbox a { color: var(--text); text-decoration: none; }
.inbox .unread a { font-weight: 600; }
.inbox a:hover { color: var(--primary-text); }
</style>
