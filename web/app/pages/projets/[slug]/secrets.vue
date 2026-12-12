<script setup lang="ts">
// Secrets du projet (ADR-0023, vague 6b) : secrets d'applications et identifiants de comptes de service.
// Une nouvelle valeur est une nouvelle version : chaque environnement garde l'ancienne jusqu'à ce qu'une
// demande ordinaire, approuvée comme les autres, livre la nouvelle. L'ancienne ne se retire que lorsque plus
// rien ne l'utilise. Aucune valeur n'est jamais affichée.
import { StepUpCancelled } from '~/composables/useStepUp'

const route = useRoute()
const api = useApi()
const { guarded } = useStepUp()
const slug = computed(() => String(route.params.slug))
const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
type Step = 'choisir' | 'valeur' | 'livraison' | 'retrait'
const STEPS: { id: Step; title: string }[] = [
  { id: 'choisir', title: 'Choisir le secret' },
  { id: 'valeur', title: 'Nouvelle valeur' },
  { id: 'livraison', title: 'Livrer la nouvelle valeur' },
  { id: 'retrait', title: 'Retirer l’ancienne' },
]
const step = ref<Step>('choisir')
const selectedKey = ref<string | null>(null)
const form = reactive({ value: '', reason: '', delivery: '' })
const opened = ref<any | null>(null)
const policyForm = reactive({ max_age_days: 90, reason: '' })
const selected = computed(() => data.value?.items.find((i: any) => i.key === selectedKey.value) || null)

async function load() {
  data.value = await api.get(`/projects/${slug.value}/secrets`)
  policyForm.max_age_days = data.value.policy.max_age_days
}
onMounted(async () => {
  try {
    await load()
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
const ident = (i: any) => ({ kind: i.kind, owner: i.owner, name: i.name })
function choose(i: any) {
  selectedKey.value = i.key
  opened.value = null
  form.value = ''
  step.value = i.stale ? 'livraison' : i.old_versions.some((o: any) => o.retirable) ? 'retrait' : 'valeur'
}
function rotate() {
  const i = selected.value
  const body = { ...ident(i), value: form.value, reason: form.reason }
  return run(() => guarded('sceller la nouvelle valeur', () => api.post(`/projects/${slug.value}/secrets/rotate`, body)), (o: any) => {
    form.value = ''
    form.delivery = form.delivery || form.reason
    step.value = 'livraison'
    return `Nouvelle valeur scellée (${o.current}). Ce qui tourne garde l’ancienne : livrez-la maintenant.`
  })
}
function rollOut() {
  const i = selected.value
  return run(() => api.post(`/projects/${slug.value}/secrets/roll-out`, { ...ident(i), reason: form.delivery }), (o: any) => {
    opened.value = o
    const n = o.opened.length
    return n ? `${n} demande${n > 1 ? 's' : ''} ouverte${n > 1 ? 's' : ''} : à déposer puis approuver comme les autres.` : 'Aucune demande ouverte.'
  })
}
function retire(o: any) {
  const i = selected.value
  return run(() => guarded('retirer l’ancienne valeur', () => api.post(`/projects/${slug.value}/secrets/retire`, { ...ident(i), version: o.version })),
    () => `${o.label[0]!.toUpperCase()}${o.label.slice(1)} effacée ; la trace reste.`)
}
function savePolicy() {
  return run(() => api.put(`/projects/${slug.value}/secrets/policy`, { max_age_days: Number(policyForm.max_age_days), reason: policyForm.reason }), (o: any) => {
    policyForm.reason = ''
    return `Âge maximal du projet : ${o.max_age_days} jours.`
  })
}
const stepIndex = computed(() => STEPS.findIndex(s => s.id === step.value))
function go(i: number) {
  const target = STEPS[i]!.id
  if (target !== 'choisir' && !selected.value) return
  step.value = target
}
const observed = computed(() => {
  const i = selected.value
  const out: string[] = []
  if (i?.state.status === 'overdue') out.push('secret_overdue')
  if (i?.stale) out.push('stale_in_service')
  if (i?.old_versions.some((o: any) => !o.retirable)) out.push('in_use')
  return out
})
const coachValues = computed(() => (step.value === 'valeur' ? { reason: form.reason } : step.value === 'livraison' ? { reason: form.delivery } : {}))
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project.name || slug }}</NuxtLink> › Secrets
        </div>
        <h1>Secrets du projet</h1>
        <p class="small muted">Âge, échéance et valeur en service par environnement ; aucune valeur n’est jamais affichée.</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="psec-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="psec-notice">{{ notice }}</div>

    <template v-if="data">
      <div class="sum" data-testid="psec-summary">
        <div class="sum-item"><span class="n">{{ data.summary.total }}</span><span class="l">secrets</span></div>
        <div class="sum-item" :class="{ bad: data.summary.overdue }"><span class="n">{{ data.summary.overdue }}</span><span class="l">à renouveler</span></div>
        <div class="sum-item" :class="{ warn: data.summary.soon }"><span class="n">{{ data.summary.soon }}</span><span class="l">sous 14 jours</span></div>
        <div class="sum-item" :class="{ warn: data.summary.in_progress }"><span class="n">{{ data.summary.in_progress }}</span><span class="l">ancienne valeur en service</span></div>
        <div class="sum-item"><span class="n">{{ data.policy.max_age_days }} j</span><span class="l">âge maximal</span></div>
      </div>

      <section v-if="data.can_edit" class="card question" aria-labelledby="psec-wizard-title">
        <div class="q-main">
          <WizardSteps :steps="STEPS" :current="stepIndex" label="Étapes du renouvellement" @go="go" />
          <template v-if="step === 'choisir' || !selected">
            <h2 id="psec-wizard-title">Choisir le secret à renouveler</h2>
            <p class="small">Choisissez « Renouveler » ou « Livrer » dans la liste ci-dessous.</p>
          </template>
          <template v-else>
            <h2 id="psec-wizard-title">{{ selected.title }} · {{ selected.secret_label }}</h2>
            <p class="small">Valeur courante : <strong>{{ selected.current || 'à saisir' }}</strong> · <span class="badge" :class="selected.state.badge">{{ selected.state.label }}</span></p>
            <template v-if="step === 'valeur'">
              <label for="psec-value" class="q-label">Nouvelle valeur</label>
              <input id="psec-value" v-model="form.value" type="password" autocomplete="off" maxlength="4096" data-testid="psec-value">
              <label for="psec-reason" class="q-label">Motif</label>
              <input id="psec-reason" v-model="form.reason" type="text" maxlength="500" placeholder="Échéance, départ d’une personne, fuite suspectée…" data-testid="psec-reason">
              <p class="small muted">Scellée dès l’envoi, jamais réaffichée ; réauthentification demandée. Rien de ce qui tourne ne change.</p>
              <div class="actions"><button type="button" class="primary" :disabled="busy || !form.value || !form.reason.trim()" data-testid="psec-rotate" @click="rotate">Sceller la nouvelle valeur</button></div>
            </template>
            <template v-else-if="step === 'livraison'">
              <ul class="places" data-testid="psec-places">
                <li v-for="p in selected.places" :key="p.key">
                  <span>{{ p.label }}</span>
                  <span class="badge" :class="p.badge">{{ p.status }}</span>
                  <span v-if="p.in_service" class="small muted">en service : {{ p.in_service }}</span>
                  <NuxtLink v-if="p.pending_change" :to="`/demandes/${p.pending_change.id}`" class="small">{{ p.pending_change.ref }}</NuxtLink>
                </li>
                <li v-if="!selected.places.length" class="small muted">Pas encore livré nulle part : la prochaine livraison emportera la valeur courante.</li>
              </ul>
              <template v-if="selected.stale">
                <label for="psec-delivery" class="q-label">Motif des demandes</label>
                <input id="psec-delivery" v-model="form.delivery" type="text" maxlength="500" placeholder="Livrer le nouveau secret" data-testid="psec-delivery">
                <div class="actions"><button type="button" class="primary" :disabled="busy || !form.delivery.trim()" data-testid="psec-rollout" @click="rollOut">Livrer la nouvelle valeur</button></div>
              </template>
              <p v-else-if="selected.places.some((p: any) => p.badge === 'info')" class="small">Livraison en attente : déposez puis faites approuver la demande ; l’ancienne valeur reste en service jusque-là.</p>
              <p v-else class="small">Aucun environnement ne garde l’ancienne valeur.</p>
              <div v-if="opened" class="small" data-testid="psec-opened">
                <p v-for="o in opened.opened" :key="o.change.id">Demande ouverte : <NuxtLink :to="`/demandes/${o.change.id}`">{{ o.change.ref }}</NuxtLink> ({{ o.label }})</p>
                <p v-for="b in opened.blocked" :key="b.label"><span class="badge bad">bloqué</span> {{ b.label }} : {{ b.message }}</p>
                <p v-for="s in opened.skipped" :key="s.label"><span class="badge neutral">déjà en attente</span> {{ s.label }}</p>
              </div>
            </template>
            <template v-else>
              <ul v-if="selected.old_versions.length" class="places" data-testid="psec-old">
                <li v-for="o in selected.old_versions" :key="o.version">
                  <span>{{ o.label }}</span>
                  <span class="badge" :class="o.retirable ? 'ok' : 'warn'">{{ o.retirable ? 'plus utilisée' : 'encore utilisée' }}</span>
                  <button type="button" :disabled="busy || !o.retirable" :data-testid="`psec-retire-${o.version}`" @click="retire(o)">Retirer</button>
                </li>
              </ul>
              <p v-else class="small">Aucune ancienne valeur conservée.</p>
            </template>
          </template>
        </div>
        <StepCoach wizard="secrets_projet" :step="step" :title="STEPS[stepIndex]!.title" :values="coachValues" :observed="observed" :project="slug" />
      </section>

      <section class="card" aria-labelledby="psec-list-title" data-testid="psec-list">
        <h2 id="psec-list-title">Secrets</h2>
        <div v-if="data.items.length" class="table-scroll">
          <table>
            <thead><tr><th scope="col">Secret</th><th scope="col">État</th><th scope="col">Valeur courante</th><th scope="col">En service</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
            <tbody>
              <tr v-for="i in data.items" :key="i.key" :data-testid="`psec-row-${i.owner}-${i.name}`">
                <th scope="row">{{ i.secret_label }}<div class="small muted">{{ i.title }}</div></th>
                <td><span class="badge" :class="i.state.badge">{{ i.state.label }}</span><div v-if="i.state.due_on" class="small muted">échéance {{ day(i.state.due_on) }}</div></td>
                <td class="small">{{ i.current || '—' }}</td>
                <td class="small">
                  <div v-for="p in i.places" :key="p.key"><span class="badge" :class="p.badge">{{ p.status }}</span> {{ p.label }}</div>
                  <span v-if="!i.places.length" class="muted">pas encore livré</span>
                </td>
                <td class="row-actions">
                  <button v-if="data.can_edit && i.current" type="button" class="link" @click="choose(i)">{{ i.stale ? 'Livrer' : 'Renouveler' }}</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="empty">Aucun secret déclaré : les applications et les comptes de service en déclarent dans leurs assistants.</p>
      </section>

      <section class="card" aria-labelledby="psec-policy-title">
        <h2 id="psec-policy-title">Âge maximal</h2>
        <p class="small">
          {{ data.policy.max_age_days }} jours
          <template v-if="data.policy.inherited || data.policy.default"> (valeur de la plateforme)</template>
          <template v-else-if="data.policy.by"> (fixé par {{ data.policy.by }})</template>.
          Un rappel part 14 jours avant l’échéance vers le référent, les administrateurs et les opérateurs du projet ; rien n’est renouvelé sans vous.
        </p>
        <div v-if="data.can_set_policy" class="policy">
          <label>Âge maximal
            <select v-model.number="policyForm.max_age_days" data-testid="psec-age">
              <option v-for="d in data.policy.choices" :key="d" :value="d">{{ d }} jours</option>
            </select>
          </label>
          <label>Motif<input v-model="policyForm.reason" type="text" maxlength="500"></label>
          <button type="button" :disabled="busy || !policyForm.reason.trim()" @click="savePolicy">Enregistrer</button>
        </div>
      </section>
    </template>
    <StepUpDialog />
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
.q-main { min-width: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.actions { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.25rem; }
.places { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 0.4rem; }
.places li { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; font-size: 0.78rem; }
.table-scroll { overflow-x: auto; }
.row-actions { white-space: nowrap; }
.policy { display: flex; gap: 0.75rem; align-items: flex-end; flex-wrap: wrap; }
.policy label { display: flex; flex-direction: column; gap: 0.2rem; font-size: 0.7rem; color: var(--muted); }
@media (max-width: 720px) { .question { grid-template-columns: minmax(0, 1fr); } }
</style>
