<script setup lang="ts">
// Rotation guidée des identifiants de connecteurs (ADR-0023, vague 6b) : âge et échéance de chaque secret,
// jamais sa valeur. Nouvelle valeur scellée, contrôle propre au type, bascule, vérification, retour possible
// à l'ancienne valeur tant qu'elle n'est pas retirée, puis retrait qui l'efface. Rien ne bascule sans clic.
import { StepUpCancelled } from '~/composables/useStepUp'

const api = useApi()
const { guarded } = useStepUp()
const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
type Step = 'choisir' | 'valeur' | 'bascule' | 'retrait'
const STEPS: { id: Step; title: string }[] = [
  { id: 'choisir', title: 'Choisir l’identifiant' },
  { id: 'valeur', title: 'Nouvelle valeur' },
  { id: 'bascule', title: 'Basculer et vérifier' },
  { id: 'retrait', title: 'Retirer l’ancienne' },
]
const step = ref<Step>('choisir')
const selectedKey = ref<string | null>(null)
const value = ref('')
const verified = ref(false)
const policyForm = reactive({ max_age_days: 90, reason: '' })

const selected = computed(() => data.value?.items.find((i: any) => i.key === selectedKey.value) || null)
const rotation = computed(() => selected.value?.rotation || null)

async function load() {
  data.value = await api.get('/admin/secrets')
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
function choose(item: any) {
  selectedKey.value = item.key
  value.value = ''
  verified.value = false
  const r = item.rotation
  step.value = r ? 'bascule' : 'valeur'
}
function propose() {
  const it = selected.value
  const v = value.value
  return run(() => guarded('sceller la nouvelle valeur', () => api.post('/admin/secrets/rotations', { connector_id: it.connector_id, secret_name: it.secret_name, value: v })), (o: any) => {
    value.value = ''
    step.value = 'bascule'
    return o.test_result?.status === 'ok'
      ? `Nouvelle valeur scellée et contrôlée${o.test_result.simulated ? ' (simulé)' : ''}. Rien n’a encore basculé.`
      : 'Nouvelle valeur scellée. Aucun essai n’est possible avant la bascule : la vérification suit.'
  })
}
function cutover() {
  const r = rotation.value
  return run(() => guarded('basculer vers la nouvelle valeur', () => api.post(`/admin/secrets/rotations/${r.id}/cutover`, {})),
    () => 'Bascule faite : les nouveaux jobs utilisent la nouvelle valeur. Vérifiez maintenant ; l’ancienne reste disponible pour un retour.')
}
function verify() {
  const it = selected.value
  return run(() => api.post(`/admin/notification-channels/${it.verify.channel_id}/test`, {}), (o: any) => {
    verified.value = true
    return o.simulated ? 'Essai en file : noté « simulé », rien ne part.' : 'Essai en file avec la nouvelle valeur : le worker l’expédie dans la minute.'
  })
}
function revert() {
  const r = rotation.value
  return run(() => guarded('revenir à l’ancienne valeur', () => api.post(`/admin/secrets/rotations/${r.id}/revert`, {})), () => {
    step.value = 'choisir'
    return 'Retour à l’ancienne valeur ; la valeur candidate est effacée.'
  })
}
function retire() {
  const r = rotation.value
  return run(() => guarded('retirer l’ancienne valeur', () => api.post(`/admin/secrets/rotations/${r.id}/retire`, {})), () => {
    step.value = 'choisir'
    return 'Ancienne valeur effacée. Pensez à la révoquer chez le fournisseur.'
  })
}
function savePolicy() {
  return run(() => api.put('/admin/secrets/policy', { max_age_days: Number(policyForm.max_age_days), reason: policyForm.reason }), (o: any) => {
    policyForm.reason = ''
    return `Âge maximal : ${o.max_age_days} jours.`
  })
}
const stepIndex = computed(() => STEPS.findIndex(s => s.id === step.value))
function go(i: number) {
  const target = STEPS[i]!.id
  if (target !== 'choisir' && !selected.value) return
  step.value = target
}
const observed = computed(() => {
  const it = selected.value
  const out: string[] = []
  if (it?.state.status === 'overdue') out.push('secret_overdue')
  if (it?.simulated) out.push('channel_simulated')
  return out
})
const ROT: Record<string, string> = { proposed: 'nouvelle valeur scellée', validated: 'contrôlée', cutover: 'basculé, à vérifier' }
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Secrets</h1>
        <p class="small muted">Âge et échéance des identifiants des connecteurs ; aucune valeur n’est jamais affichée.</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="sec-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="sec-notice">{{ notice }}</div>

    <template v-if="data">
      <div class="sum" data-testid="sec-summary">
        <div class="sum-item"><span class="n">{{ data.summary.total }}</span><span class="l">identifiants</span></div>
        <div class="sum-item" :class="{ bad: data.summary.overdue }"><span class="n">{{ data.summary.overdue }}</span><span class="l">à renouveler</span></div>
        <div class="sum-item" :class="{ warn: data.summary.soon }"><span class="n">{{ data.summary.soon }}</span><span class="l">sous {{ 14 }} jours</span></div>
        <div class="sum-item"><span class="n">{{ data.summary.in_progress }}</span><span class="l">en cours</span></div>
        <div class="sum-item"><span class="n">{{ data.policy.max_age_days }} j</span><span class="l">âge maximal</span></div>
      </div>

      <section v-if="data.can_edit" class="card question" aria-labelledby="sec-wizard-title">
        <div class="q-main">
          <WizardSteps :steps="STEPS" :current="stepIndex" label="Étapes du renouvellement" @go="go" />
          <template v-if="step === 'choisir'">
            <h2 id="sec-wizard-title">Choisir l’identifiant à renouveler</h2>
            <p class="small">Choisissez « Renouveler » dans la liste ci-dessous. Commencez par ceux « à renouveler ».</p>
          </template>
          <template v-else-if="selected">
            <h2 id="sec-wizard-title">{{ selected.domain }} · {{ selected.title }}</h2>
            <p class="small">
              {{ selected.secret_label }} · <span class="badge" :class="selected.state.badge">{{ selected.state.label }}</span>
              <template v-if="selected.simulated"> · <span class="badge sim">Simulé</span></template>
            </p>
            <template v-if="step === 'valeur'">
              <p v-if="rotation" class="small">Un renouvellement est déjà en cours : passez à l’étape suivante.</p>
              <template v-else>
                <label for="sec-value" class="q-label">Nouvelle valeur</label>
                <input id="sec-value" v-model="value" type="password" autocomplete="off" maxlength="4096" data-testid="sec-value">
                <p class="small muted">Créez-la d’abord chez le fournisseur sans supprimer l’ancienne. Scellée dès l’envoi, jamais réaffichée ; réauthentification demandée.</p>
                <div class="actions"><button type="button" class="primary" :disabled="busy || !value" data-testid="sec-propose" @click="propose">Sceller la nouvelle valeur</button></div>
              </template>
            </template>
            <template v-else-if="step === 'bascule'">
              <template v-if="rotation">
                <p class="small" data-testid="sec-rotation">
                  État : <strong>{{ ROT[rotation.status] || rotation.status }}</strong>
                  <template v-if="rotation.test.message"> · {{ rotation.test.message }}</template>
                  <template v-if="rotation.test.host"> · destination {{ rotation.test.host }}</template>
                </p>
                <div class="actions">
                  <button v-if="rotation.status !== 'cutover'" type="button" class="primary" :disabled="busy" data-testid="sec-cutover" @click="cutover">Basculer</button>
                  <template v-else>
                    <button v-if="selected.verify?.channel_id" type="button" class="primary" :disabled="busy" data-testid="sec-verify" @click="verify">{{ selected.verify.label }}</button>
                    <NuxtLink v-else-if="selected.verify?.href" :to="selected.verify.href" class="button">{{ selected.verify.label }}</NuxtLink>
                    <button type="button" :disabled="busy" data-testid="sec-revert" @click="revert">Revenir à l’ancienne valeur</button>
                    <button type="button" :disabled="busy" data-testid="sec-next" @click="step = 'retrait'">Vérification faite</button>
                  </template>
                </div>
              </template>
              <p v-else class="small">Aucun renouvellement en cours : scellez d’abord une nouvelle valeur.</p>
            </template>
            <template v-else>
              <p class="small">L’ancienne valeur est effacée (pas seulement délaissée) une fois les jobs en cours terminés. Ensuite, révoquez-la chez le fournisseur.</p>
              <div class="actions">
                <button type="button" class="primary" :disabled="busy || rotation?.status !== 'cutover'" data-testid="sec-retire" @click="retire">Retirer l’ancienne valeur</button>
              </div>
            </template>
          </template>
        </div>
        <StepCoach wizard="secrets" :step="step" :title="STEPS[stepIndex]!.title" :values="{}" :observed="observed" />
      </section>

      <section class="card" aria-labelledby="sec-list-title" data-testid="sec-list">
        <h2 id="sec-list-title">Identifiants des connecteurs</h2>
        <div v-if="data.items.length" class="table-scroll">
          <table>
            <thead><tr><th scope="col">Connecteur</th><th scope="col">Secret</th><th scope="col">État</th><th scope="col">Échéance</th><th scope="col">Dernier renouvellement</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
            <tbody>
              <tr v-for="i in data.items" :key="i.key" :data-testid="`sec-row-${i.secret_name}-${i.title}`">
                <th scope="row">{{ i.title }}<div class="small muted">{{ i.domain }}<template v-if="i.simulated"> · simulé</template></div></th>
                <td>{{ i.secret_label }}</td>
                <td>
                  <span class="badge" :class="i.state.badge">{{ i.state.label }}</span>
                  <span v-if="i.rotation" class="badge info">{{ ROT[i.rotation.status] || i.rotation.status }}</span>
                </td>
                <td class="small">{{ i.state.due_on ? day(i.state.due_on) : '—' }}<div v-if="i.state.age_days !== null" class="muted">{{ i.state.age_days }} j d’âge</div></td>
                <td class="small">{{ i.rotated_at ? day(i.rotated_at) : 'jamais' }}</td>
                <td class="row-actions"><button v-if="data.can_edit" type="button" class="link" @click="choose(i)">{{ i.rotation ? 'Reprendre' : 'Renouveler' }}</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="empty">Aucun identifiant de connecteur scellé pour l’instant.</p>
      </section>

      <div class="grid-2">
        <section class="card" aria-labelledby="sec-policy-title">
          <h2 id="sec-policy-title">Âge maximal</h2>
          <p class="small">{{ data.policy.default ? 'Valeur par défaut' : `Fixé par ${data.policy.by}` }} : {{ data.policy.max_age_days }} jours. Un rappel part 14 jours avant l’échéance, puis à l’échéance ; rien n’est renouvelé sans vous.</p>
          <template v-if="data.can_edit">
            <label for="sec-age" class="q-label">Nouvel âge maximal</label>
            <select id="sec-age" v-model.number="policyForm.max_age_days" data-testid="sec-age">
              <option v-for="d in data.policy.choices" :key="d" :value="d">{{ d }} jours</option>
            </select>
            <label for="sec-reason" class="q-label">Motif</label>
            <input id="sec-reason" v-model="policyForm.reason" type="text" maxlength="500" placeholder="Exigence de l’audit…">
            <div class="actions"><button type="button" :disabled="busy || !policyForm.reason.trim()" data-testid="sec-policy-save" @click="savePolicy">Enregistrer</button></div>
          </template>
        </section>
        <section class="card" aria-labelledby="sec-others-title">
          <h2 id="sec-others-title">Autres secrets</h2>
          <ul class="others">
            <li v-for="o in data.others" :key="o.title">
              <strong>{{ o.title }}</strong> <span class="badge neutral">non disponible</span>
              <div class="small muted">{{ o.note }} <NuxtLink v-if="o.href" :to="o.href">Ouvrir</NuxtLink></div>
            </li>
          </ul>
        </section>
      </div>
    </template>
    <StepUpDialog />
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
.q-main { min-width: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.actions { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.25rem; }
.table-scroll { overflow-x: auto; }
.row-actions { white-space: nowrap; }
.badge + .badge { margin-left: 0.25rem; }
.others { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 0.6rem; }
@media (max-width: 720px) { .question { grid-template-columns: minmax(0, 1fr); } }
</style>
