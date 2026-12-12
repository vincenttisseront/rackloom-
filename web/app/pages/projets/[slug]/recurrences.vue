<script setup lang="ts">
// Récurrences (ADR-0023, vague 4a, évolution 10). À chaque échéance, Rackloom ouvre seul une campagne de
// correctifs en brouillon, au nom de la personne qui porte la récurrence ; relecture, dépôt et approbation
// restent humains. Une échéance impossible est ignorée et consignée.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const items = ref<any[]>([])
const deployments = ref<any[]>([])
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const preview = ref<any | null>(null)
const projectName = ref('')
const canEdit = ref(false)
const steps = [
  { id: 'cible', title: 'Machines' },
  { id: 'rythme', title: 'Rythme' },
  { id: 'verifier', title: 'Vérifier' },
]
const DAYS = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche']
const form = reactive({ deployment_id: '', cadence: 'monthly', weekday: 1, week_of_month: 1, time_local: '21:00', title: '', reason: '' })
const stepId = computed(() => steps[step.value]!.id)
const chosen = computed(() => deployments.value.find(d => d.id === form.deployment_id) || null)

async function load() {
  const [list, projects, deps] = await Promise.all([
    api.get(`/projects/${slug.value}/recurrences`),
    api.get('/projects'),
    api.get(`/projects/${slug.value}/deployments`),
  ])
  items.value = list.items
  const proj = projects.find((p: any) => p.slug === slug.value)
  projectName.value = proj?.name || slug.value
  canEdit.value = !!proj?.roles?.includes('operator')
  deployments.value = deps.filter((d: any) => d.status === 'active').map((d: any) => ({
    id: d.id,
    label: `${d.template.title} · ${(d.instances || []).map((i: any) => i.name).join(', ')}`,
    environment: d.environment.name,
  }))
}
const draft = useDraft({
  wizard: 'recurrence',
  project: () => slug.value,
  step,
  snapshot: () => ({ ...form }),
  restore: (d) => {
    Object.assign(form, d)
    step.value = 0
  },
  title: () => form.title || 'Récurrence',
  enabled: () => canEdit.value,
})
onMounted(async () => {
  try {
    await load()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function body() {
  const b: Record<string, any> = {
    deployment_id: form.deployment_id, kind: 'patch', cadence: form.cadence, weekday: Number(form.weekday),
    time_local: form.time_local, title: form.title, reason: form.reason,
  }
  if (form.cadence === 'monthly') b.week_of_month = Number(form.week_of_month)
  return b
}
async function next() {
  error.value = null
  if (stepId.value === 'rythme') {
    busy.value = true
    try {
      preview.value = await api.post(`/projects/${slug.value}/recurrences/preview`, body())
      step.value += 1
    } catch (e) {
      error.value = errorText(e)
    } finally {
      busy.value = false
    }
    return
  }
  step.value += 1
}
async function create() {
  busy.value = true
  error.value = null
  try {
    const made = await api.post(`/projects/${slug.value}/recurrences`, body())
    notice.value = `Récurrence « ${made.title} » créée : prochaine échéance le ${made.next_due}.`
    await draft.clear()
    preview.value = null
    step.value = 0
    Object.assign(form, { title: '', reason: '' })
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function act(r: any, action: 'pause' | 'resume' | 'revoke') {
  const reasons = { pause: 'Suspendue depuis l’écran des récurrences', resume: 'Reprise depuis l’écran des récurrences', revoke: 'Arrêtée depuis l’écran des récurrences' }
  busy.value = true
  error.value = null
  try {
    await api.post(`/recurrences/${r.id}/${action}`, { reason: reasons[action] })
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
const coachValues = computed(() => {
  const v: Record<string, any> = {}
  if (form.title) v.title = form.title
  if (form.reason) v.reason = form.reason
  return v
})
function applyCoach(field: string, value: any) {
  if (field === 'title') form.title = value
  if (field === 'reason') form.reason = value
}
const observed = computed(() => (preview.value?.blocked || []).map((b: any) => b.code) as string[])
const TONE: Record<string, string> = { active: 'ok', paused: 'warn', revoked: 'neutral' }
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ projectName || slug }}</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}/calendrier`">Calendrier</NuxtLink> › Récurrences
        </div>
        <h1>Récurrences</h1>
        <p class="small muted">
          À chaque échéance, Rackloom ouvre la campagne de correctifs en brouillon, au nom de la personne qui
          porte la récurrence. Relecture, dépôt et approbation restent humains ; rien ne s’exécute tout seul.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="rec-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="rec-notice">{{ notice }}</div>
    <DraftBanner :draft="draft" :steps="steps" />

    <section class="card" aria-labelledby="rec-list-title" data-testid="rec-list">
      <h2 id="rec-list-title">Récurrences du projet</h2>
      <p v-if="!items.length" class="empty">Aucune récurrence. L’assistant ci-dessous en crée une.</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">Récurrence</th><th scope="col">Rythme</th><th scope="col">Prochaine</th><th scope="col">État</th><th scope="col">Dernières échéances</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" :data-testid="`rec-${r.id}`">
              <th scope="row">{{ r.title }}<div class="small muted">{{ r.kind_label }} · {{ r.deployment.label }} · {{ r.environment }} · portée par {{ r.owner }}</div></th>
              <td class="small">{{ r.rhythm }}<div class="muted">{{ r.timezone }}</div></td>
              <td class="small">{{ r.next_due || '—' }}</td>
              <td><span class="badge" :class="TONE[r.state]">{{ r.state_label }}</span><div v-if="r.state_reason" class="small muted">{{ r.state_reason }}</div></td>
              <td class="small">
                <div v-for="x in r.runs.slice(0, 3)" :key="x.due_at">
                  {{ dateTime(x.due_at) }} · {{ x.outcome_label }}
                  <NuxtLink v-if="x.change_id" :to="`/demandes/${x.change_id}`">{{ x.change_ref }}</NuxtLink>
                  <span v-else class="muted">{{ x.reason }}</span>
                </div>
                <span v-if="!r.runs.length" class="muted">aucune encore</span>
              </td>
              <td class="actions-cell">
                <template v-if="r.can_manage && r.state !== 'revoked'">
                  <button v-if="r.state === 'active'" type="button" :disabled="busy" @click="act(r, 'pause')">Suspendre</button>
                  <button v-else type="button" :disabled="busy" @click="act(r, 'resume')">Reprendre</button>
                  <button type="button" :disabled="busy" @click="act(r, 'revoke')">Arrêter</button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" aria-labelledby="rec-wiz-title" data-testid="rec-wizard">
      <h2 id="rec-wiz-title">Nouvelle récurrence</h2>
      <WizardSteps :steps="steps" :current="step" label="Étapes de la récurrence" @go="i => { if (i < step) step = i }" />

      <div v-if="stepId === 'cible'" class="question" data-testid="rec-step-cible">
        <div class="q-main">
          <label for="rec-dep" class="q-label">Déploiement</label>
          <p v-if="!deployments.length" class="empty">Aucun déploiement actif dans ce projet.</p>
          <select v-else id="rec-dep" v-model="form.deployment_id" data-testid="rec-deployment">
            <option value="" disabled>Choisir…</option>
            <option v-for="d in deployments" :key="d.id" :value="d.id">{{ d.label }} ({{ d.environment }})</option>
          </select>
          <p class="small muted">La campagne de correctifs vise les machines enrôlées de ce déploiement.</p>
        </div>
        <StepCoach wizard="recurrence" step="cible" title="Machines" :project="slug" :values="{}" :readonly="!canEdit" />
      </div>

      <div v-else-if="stepId === 'rythme'" class="question" data-testid="rec-step-rythme">
        <div class="q-main">
          <fieldset class="choices">
            <legend class="q-label">Rythme</legend>
            <label><input v-model="form.cadence" type="radio" value="weekly" data-testid="rec-weekly"> Chaque semaine</label>
            <label><input v-model="form.cadence" type="radio" value="monthly" data-testid="rec-monthly"> Chaque mois</label>
          </fieldset>
          <div class="row3">
            <div v-if="form.cadence === 'monthly'">
              <label for="rec-week" class="q-label">Semaine</label>
              <select id="rec-week" v-model.number="form.week_of_month" data-testid="rec-week">
                <option :value="1">1re</option><option :value="2">2e</option><option :value="3">3e</option><option :value="4">4e</option>
              </select>
            </div>
            <div>
              <label for="rec-day" class="q-label">Jour</label>
              <select id="rec-day" v-model.number="form.weekday" data-testid="rec-day">
                <option v-for="(d, i) in DAYS" :key="d" :value="i">{{ d }}</option>
              </select>
            </div>
            <div>
              <label for="rec-time" class="q-label">Heure</label>
              <input id="rec-time" v-model="form.time_local" type="time" data-testid="rec-time">
            </div>
          </div>
          <label for="rec-title" class="q-label">Titre</label>
          <input id="rec-title" v-model="form.title" type="text" maxlength="120" placeholder="Correctifs mensuels" data-testid="rec-title">
          <label for="rec-reason" class="q-label">Motif <span class="small muted">(requis)</span></label>
          <input id="rec-reason" v-model="form.reason" type="text" maxlength="500" placeholder="Correctifs de sécurité du mois" data-testid="rec-reason">
        </div>
        <StepCoach wizard="recurrence" step="rythme" title="Rythme" :project="slug" :values="coachValues" :readonly="!canEdit" @apply="applyCoach" />
      </div>

      <div v-else class="question" data-testid="rec-step-verifier">
        <div v-if="preview" class="q-main">
          <h3>{{ preview.title }}</h3>
          <ul><li v-for="l in preview.lines" :key="l">{{ l }}</li></ul>
          <dl class="kv">
            <dt>Prochaines échéances</dt><dd data-testid="rec-next">{{ preview.next.join(' · ') }} <span class="small muted">({{ preview.timezone }})</span></dd>
            <dt>Machines</dt><dd>{{ preview.hosts.join(', ') || '—' }}</dd>
            <dt>Environnement</dt><dd>{{ preview.environment }}<span v-if="preview.is_production" class="badge warn">production</span></dd>
          </dl>
          <div v-if="preview.blocked.length" class="banner bad">{{ preview.blocked.map((b: any) => b.message).join(' ; ') }}</div>
        </div>
        <StepCoach wizard="recurrence" step="verifier" title="Vérifier" :project="slug" :values="{}" :observed="observed" :readonly="!canEdit" />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button
          v-if="stepId !== 'verifier'" type="button" class="primary"
          :disabled="busy || (stepId === 'cible' && !form.deployment_id) || (stepId === 'rythme' && form.reason.trim().length < 3)"
          data-testid="rec-next-step" @click="next"
        >{{ stepId === 'rythme' ? 'Voir les échéances' : 'Suivant' }}</button>
        <button v-else type="button" class="primary" :disabled="busy || !preview || preview.blocked.length > 0" data-testid="rec-create" @click="create">Créer la récurrence</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; padding: 0.85rem 0; border-top: 1px solid var(--border); }
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-main { min-width: 0; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
.table-scroll { overflow-x: auto; }
.choices { border: 0; padding: 0; margin: 0; display: flex; gap: 1rem; }
.row3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.75rem; }
.actions-cell { white-space: nowrap; }
.actions-cell button + button { margin-left: 0.35rem; }
.badge.warn { margin-left: 0.35rem; }
@media (max-width: 720px) {
  .question, .row3 { grid-template-columns: minmax(0, 1fr); }
}
</style>
