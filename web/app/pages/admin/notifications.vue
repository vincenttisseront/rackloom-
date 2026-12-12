<script setup lang="ts">
// Canaux de notification (ADR-0023, vague 6a) : Teams, Slack, e-mail. L'adresse du webhook ou le mot de passe
// SMTP est scellé et jamais réaffiché ; la destination devient un endpoint approuvé du relais de sortie.
// Un canal simulé n'envoie rien (badge « Simulé ») et le profil production le refuse.
import { StepUpCancelled } from '~/composables/useStepUp'

const api = useApi()
const { guarded } = useStepUp()
const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref<'type' | 'reglages'>('type')
const STEPS = [{ id: 'type', title: 'Type et nom' }, { id: 'reglages', title: 'Destination et essai' }]
const form = reactive({ kind: 'teams', title: '', mode: 'simulated' })
const selected = ref<any | null>(null)
const secret = ref('')
const smtp = reactive({ smtp_host: '', smtp_port: 587, security: 'starttls', from_address: '', username: '' })

async function load() {
  data.value = await api.get('/admin/notification-channels')
  if (selected.value) selected.value = data.value.channels.find((c: any) => c.id === selected.value.id) || null
}
onMounted(async () => {
  try {
    await load()
    if (data.value.profile === 'production') form.mode = 'real'
  } catch (e) {
    error.value = errorText(e)
  }
})
async function run(fn: () => Promise<any>, done: (o: any) => string) {
  busy.value = true
  error.value = null
  notice.value = null
  try {
    const out = await fn()
    notice.value = done(out)
    await load()
    return out
  } catch (e) {
    error.value = e instanceof StepUpCancelled ? e.message : errorText(e)
  } finally {
    busy.value = false
  }
}
async function create() {
  const out = await run(() => api.post('/admin/notification-channels', { kind: form.kind, title: form.title, mode: form.mode }),
    (o) => `Canal « ${o.title} » créé${o.simulated ? ' (simulé)' : ''}. Saisissez maintenant sa destination.`)
  if (out) choose(out)
}
function choose(c: any) {
  selected.value = c
  step.value = 'reglages'
  secret.value = ''
  if (c.email) Object.assign(smtp, { smtp_host: c.email.smtp_host || '', smtp_port: c.email.smtp_port || 587, security: c.email.security || 'starttls', from_address: c.email.from_address || '', username: c.email.username || '' })
}
function saveSecret() {
  const c = selected.value
  const value = secret.value
  return run(() => guarded('sceller le secret du canal', () => api.put(`/admin/notification-channels/${c.id}/secret`, { value })), (o: any) => {
    secret.value = ''
    return `Secret scellé${o.destination ? ` ; destination approuvée : ${o.destination}` : ''}. Il ne sera jamais réaffiché.`
  })
}
function saveSmtp() {
  const c = selected.value
  return run(() => api.put(`/admin/notification-channels/${c.id}`, { ...smtp, smtp_port: Number(smtp.smtp_port), username: smtp.username || null }),
    () => 'Relais SMTP enregistré.')
}
function toggle(c: any) {
  return run(() => api.put(`/admin/notification-channels/${c.id}`, { enabled: !c.enabled }), (o) => `Canal ${o.enabled ? 'activé' : 'désactivé'}.`)
}
function test(c: any) {
  return run(() => api.post(`/admin/notification-channels/${c.id}/test`, {}), (o) =>
    o.simulated ? 'Message d’essai en file : noté « simulé », rien ne part.' : 'Message d’essai en file : le worker l’expédie dans la minute.')
}
const observed = computed(() => {
  const c = selected.value
  if (!c) return []
  const out: string[] = []
  if (c.simulated) out.push('channel_simulated')
  if (c.kind !== 'email' && c.secret !== 'défini') out.push('channel_secret_missing')
  return out
})
const STATUS: Record<string, string> = { pending: 'en attente', sending: 'en cours', delivered: 'envoyés', simulated: 'simulés', failed: 'en échec', abandoned: 'abandonnés' }
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Notifications</h1>
        <p class="small muted">{{ data?.note || 'Teams, Slack et e-mail : un titre, le projet et un lien vers Rackloom.' }}</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="ch-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="ch-notice">{{ notice }}</div>

    <section class="card question" aria-labelledby="ch-wizard-title">
      <div class="q-main">
        <WizardSteps :steps="STEPS" :current="step === 'type' ? 0 : 1" label="Étapes du canal" @go="(i: number) => (step = i === 0 ? 'type' : 'reglages')" />
        <template v-if="step === 'type'">
          <h2 id="ch-wizard-title">Nouveau canal</h2>
          <fieldset class="kinds">
            <legend class="sr-only">Type de canal</legend>
            <label v-for="k in data?.kinds || []" :key="k.key" class="choice" :class="{ on: form.kind === k.key }">
              <input v-model="form.kind" type="radio" :value="k.key" class="sr-only" :data-testid="`ch-kind-${k.key}`">{{ k.label }}
            </label>
          </fieldset>
          <label for="ch-title" class="q-label">Nom (qui lit ce canal)</label>
          <input id="ch-title" v-model="form.title" type="text" maxlength="120" placeholder="Exploitation, astreinte…" data-testid="ch-title">
          <label class="check">
            <input v-model="form.mode" type="checkbox" true-value="simulated" false-value="real" :disabled="data?.profile === 'production'" data-testid="ch-simulated">
            Simulé (rien ne part ; refusé par le profil production)
          </label>
          <div class="actions">
            <button type="button" class="primary" :disabled="busy || !form.title.trim()" data-testid="ch-create" @click="create">Créer le canal</button>
          </div>
        </template>
        <template v-else>
          <h2 id="ch-wizard-title">{{ selected ? selected.title : 'Choisissez un canal ci-dessous' }}</h2>
          <template v-if="selected">
            <p class="small">
              {{ selected.kind_label }} · <span class="badge" :class="selected.simulated ? 'sim' : 'info'">{{ selected.simulated ? 'Simulé' : 'Réel' }}</span>
              · secret <strong>{{ selected.secret }}</strong>
              <template v-if="selected.destination"> · destination {{ selected.destination }}</template>
            </p>
            <div v-if="selected.kind === 'email'" class="smtp" data-testid="ch-smtp">
              <label>Relais SMTP<input v-model="smtp.smtp_host" type="text" placeholder="smtp.exemple.invalid" data-testid="ch-smtp-host"></label>
              <label>Port<input v-model.number="smtp.smtp_port" type="number" min="1" max="65535"></label>
              <label>Chiffrement
                <select v-model="smtp.security"><option value="starttls">STARTTLS</option><option value="tls">TLS implicite</option></select>
              </label>
              <label>Expéditeur<input v-model="smtp.from_address" type="email" placeholder="rackloom@exemple.invalid" data-testid="ch-smtp-from"></label>
              <label>Identifiant (facultatif)<input v-model="smtp.username" type="text" autocomplete="off"></label>
              <div class="actions"><button type="button" :disabled="busy" data-testid="ch-smtp-save" @click="saveSmtp">Enregistrer le relais</button></div>
            </div>
            <label for="ch-secret" class="q-label">{{ selected.kind === 'email' ? 'Mot de passe SMTP (facultatif)' : 'Adresse du webhook (https)' }}</label>
            <input id="ch-secret" v-model="secret" type="password" autocomplete="off" maxlength="2048" data-testid="ch-secret">
            <p class="small muted">Scellé dès l’enregistrement, jamais réaffiché ni journalisé. Réauthentification demandée.</p>
            <div class="actions">
              <button type="button" :disabled="busy || !secret" data-testid="ch-secret-save" @click="saveSecret">Sceller</button>
              <button type="button" class="primary" :disabled="busy || !selected.ready" data-testid="ch-test" @click="test(selected)">Envoyer un essai</button>
            </div>
          </template>
        </template>
      </div>
      <StepCoach wizard="canal" :step="step" :title="step === 'type' ? 'Type et nom' : 'Destination et essai'" :values="step === 'type' ? { title: form.title } : {}" :observed="observed" />
    </section>

    <section class="card" aria-labelledby="ch-list-title" data-testid="ch-list">
      <h2 id="ch-list-title">Canaux</h2>
      <div v-if="data?.channels.length" class="table-scroll">
        <table>
          <thead><tr><th scope="col">Canal</th><th scope="col">Mode</th><th scope="col">Destination</th><th scope="col">7 derniers jours</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
          <tbody>
            <tr v-for="c in data.channels" :key="c.id" :data-testid="`ch-row-${c.slug}`">
              <th scope="row">{{ c.title }}<div class="small muted">{{ c.kind_label }}<template v-if="!c.enabled"> · désactivé</template></div></th>
              <td><span class="badge" :class="c.simulated ? 'sim' : 'info'">{{ c.simulated ? 'Simulé' : 'Réel' }}</span></td>
              <td class="small">{{ c.destination || '—' }}<div class="muted">secret {{ c.secret }}</div></td>
              <td class="small">
                <template v-if="Object.keys(c.deliveries).length">
                  <span v-for="(n, s) in c.deliveries" :key="s" class="badge" :class="s === 'failed' ? 'bad' : s === 'delivered' ? 'ok' : 'neutral'">{{ n }} {{ STATUS[s] || s }}</span>
                </template>
                <span v-else class="muted">aucun envoi</span>
              </td>
              <td class="row-actions">
                <button type="button" class="link" @click="choose(c)">Régler</button>
                <button type="button" class="link" @click="toggle(c)">{{ c.enabled ? 'Désactiver' : 'Activer' }}</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="empty">Aucun canal. Les messages restent dans Rackloom.</p>
    </section>
    <StepUpDialog />
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
.q-main { min-width: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.kinds { border: 0; padding: 0; margin: 0; display: flex; gap: 0.5rem; flex-wrap: wrap; }
.choice { border: 1px solid var(--border-strong); border-radius: var(--radius); padding: 0.45rem 0.8rem; cursor: pointer; font-size: 0.75rem; }
.choice.on { border-color: var(--primary); background: var(--primary-soft); color: var(--primary-text); }
.choice:focus-within { outline: 2px solid var(--primary-hover); outline-offset: 2px; }
.check { display: flex; gap: 0.5rem; align-items: center; font-size: 0.75rem; }
.actions { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.25rem; }
.smtp { display: grid; grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr)); gap: 0.5rem 0.75rem; }
.smtp label { display: flex; flex-direction: column; gap: 0.2rem; font-size: 0.7rem; color: var(--muted); }
.smtp .actions { grid-column: 1 / -1; }
.table-scroll { overflow-x: auto; }
.row-actions { white-space: nowrap; display: flex; gap: 0.75rem; }
.badge + .badge { margin-left: 0.25rem; }
@media (max-width: 720px) { .question { grid-template-columns: minmax(0, 1fr); } }
</style>
