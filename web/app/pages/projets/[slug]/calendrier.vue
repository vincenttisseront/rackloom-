<script setup lang="ts">
// Calendrier du projet (ADR-0023, vague 4a, évolution 8). Une semaine de fenêtres et de gels par
// environnement, les demandes qui attendent leur heure, et un assistant qui calcule l'impact d'une
// fenêtre ou d'un gel avant de l'enregistrer. L'enregistrement exige le droit d'approbateur.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const cal = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const impact = ref<any | null>(null)
const steps = [
  { id: 'type', title: 'Fenêtre ou gel' },
  { id: 'quand', title: 'Quand' },
  { id: 'verifier', title: 'Vérifier l’impact' },
]
const DAYS = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche']
const form = reactive<{ environment: string; kind: 'window' | 'freeze'; weekdays: number[]; start_local: string; end_local: string; label: string; starts_at: string; ends_at: string; reason: string }>({
  environment: '', kind: 'window', weekdays: [1, 3], start_local: '20:00', end_local: '23:00', label: '',
  starts_at: '', ends_at: '', reason: '',
})
const stepId = computed(() => steps[step.value]!.id)
const env = computed(() => (cal.value?.environments || []).find((e: any) => e.slug === form.environment) || null)
const canSave = computed(() => !!env.value?.can_manage)
const anyManage = computed(() => (cal.value?.environments || []).some((e: any) => e.can_manage))

async function load() {
  cal.value = await api.get(`/projects/${slug.value}/calendar`)
  if (!form.environment && cal.value.environments.length) {
    const managed = cal.value.environments.find((e: any) => e.can_manage)
    form.environment = (managed || cal.value.environments[0]).slug
  }
}
function localInput(d: Date) {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
const draft = useDraft({
  wizard: 'calendrier',
  project: () => slug.value,
  step,
  snapshot: () => ({ ...form, weekdays: [...form.weekdays] }),
  restore: (d) => {
    Object.assign(form, d)
    step.value = 0
  },
  title: () => form.kind === 'window' ? `Fenêtre ${form.environment}` : `Gel ${form.environment}`,
  enabled: () => anyManage.value,
})
onMounted(async () => {
  const now = new Date()
  form.starts_at = localInput(new Date(now.getTime() + 24 * 3600_000))
  form.ends_at = localInput(new Date(now.getTime() + 4 * 24 * 3600_000))
  try {
    await load()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function body() {
  const base: Record<string, any> = { environment: form.environment, kind: form.kind }
  if (form.kind === 'window') {
    return { ...base, weekdays: [...form.weekdays].sort(), start_local: form.start_local, end_local: form.end_local, label: form.label }
  }
  // Heures locales de l'environnement : le serveur les interprète dans son fuseau.
  return { ...base, starts_at: form.starts_at, ends_at: form.ends_at, reason: form.reason }
}
const whenReady = computed(() => form.kind === 'window'
  ? form.weekdays.length > 0 && !!form.start_local && !!form.end_local && form.start_local !== form.end_local
  : !!form.starts_at && !!form.ends_at && form.reason.trim().length >= 3)

async function next() {
  error.value = null
  if (stepId.value === 'quand') {
    busy.value = true
    try {
      impact.value = await api.post(`/projects/${slug.value}/calendar/impact`, body())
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
async function save() {
  if (!env.value) return
  busy.value = true
  error.value = null
  try {
    if (form.kind === 'window') {
      await api.post(`/environments/${env.value.id}/calendar/windows`, {
        weekdays: [...form.weekdays].sort(), start_local: form.start_local, end_local: form.end_local, label: form.label,
      })
      notice.value = `Fenêtre enregistrée pour ${env.value.name}.`
    } else {
      await api.post(`/environments/${env.value.id}/calendar/freezes`, {
        starts_at: form.starts_at, ends_at: form.ends_at, reason: form.reason, timezone: env.value.timezone,
      })
      notice.value = `Gel planifié enregistré pour ${env.value.name}.`
    }
    await draft.clear()
    impact.value = null
    step.value = 0
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function revokeWindow(e: any, w: any) {
  busy.value = true
  error.value = null
  try {
    await api.post(`/environments/${e.id}/calendar/windows/${w.id}/revoke`, {})
    notice.value = 'Fenêtre retirée.'
    await load()
  } catch (err) {
    error.value = errorText(err)
  } finally {
    busy.value = false
  }
}
async function cancelFreeze(e: any, f: any) {
  busy.value = true
  error.value = null
  try {
    await api.post(`/environments/${e.id}/calendar/freezes/${f.id}/cancel`, { reason: 'Gel planifié levé depuis le calendrier' })
    notice.value = 'Gel planifié levé.'
    await load()
  } catch (err) {
    error.value = errorText(err)
  } finally {
    busy.value = false
  }
}
function toggleDay(d: number) {
  form.weekdays = form.weekdays.includes(d) ? form.weekdays.filter(x => x !== d) : [...form.weekdays, d]
}
const coachValues = computed(() => {
  const v: Record<string, any> = {}
  if (form.label) v.label = form.label
  if (form.reason) v.reason = form.reason
  return v
})
function applyCoach(field: string, value: any) {
  if (field === 'label') form.label = value
  if (field === 'reason') form.reason = value
}
const TONE: Record<string, string> = { frozen: 'bad', calendar_frozen: 'bad', outside_change_window: 'warn', in_window: 'ok', open: 'ok' }
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ cal?.project?.name || slug }}</NuxtLink> › Calendrier
        </div>
        <h1>Calendrier</h1>
        <p class="small muted">
          Quand les écritures approuvées peuvent démarrer, environnement par environnement. Une fenêtre ou un gel
          retarde un démarrage ; rien n’est annulé ni relancé, et l’admission revérifie tout au démarrage réel.
        </p>
      </div>
      <div class="actions">
        <NuxtLink class="button" :to="`/projets/${slug}/recurrences`" data-testid="open-recurrences">Récurrences</NuxtLink>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="cal-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status" data-testid="cal-notice">{{ notice }}</div>
    <DraftBanner :draft="draft" :steps="steps" />

    <section v-if="cal" class="card" aria-labelledby="cal-week-title" data-testid="cal-week">
      <h2 id="cal-week-title">Les sept prochains jours</h2>
      <div class="table-scroll">
        <table class="week">
          <thead>
            <tr>
              <th scope="col">Environnement</th>
              <th v-for="d in cal.environments[0]?.week || []" :key="d.date" scope="col">{{ d.label }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in cal.environments" :key="e.id" :data-testid="`cal-row-${e.slug}`">
              <th scope="row">
                {{ e.name }}<span v-if="e.is_production" class="badge warn">production</span>
                <div><span class="badge" :class="TONE[e.state.code]" :data-testid="`cal-state-${e.slug}`">{{ e.state.label }}</span></div>
                <div v-if="e.state.next_open && !e.state.writable" class="small muted">ouvre {{ dateTime(e.state.next_open) }}</div>
              </th>
              <td v-for="d in e.week" :key="d.date" class="small">
                <div v-for="s in d.open" :key="s" class="slot">{{ s }}</div>
                <div v-for="f in d.frozen" :key="f.from + f.to" class="slot frozen" :title="f.reason">Gel {{ f.from }}–{{ f.to }}</div>
                <div v-if="!d.open.length && !d.frozen.length" class="muted">fermé</div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="small muted">Heures locales de chaque environnement ({{ [...new Set(cal.environments.map((e: any) => e.timezone))].join(', ') }}).</p>
    </section>

    <section v-for="e in cal?.environments || []" :key="e.id" class="card" :aria-labelledby="`cal-env-${e.slug}`" :data-testid="`cal-env-${e.slug}`">
      <h2 :id="`cal-env-${e.slug}`">{{ e.name }} <span class="small muted">· {{ e.timezone }}</span></h2>
      <p class="small"><strong>{{ e.state.label }}</strong> : {{ e.state.reason }}<template v-if="e.state.immediate_freeze"> (depuis {{ dateTime(e.state.immediate_freeze.frozen_at) }})</template></p>
      <div class="cols">
        <div>
          <h3>Fenêtres</h3>
          <p v-if="!e.windows.length" class="small muted">Aucune fenêtre : les écritures peuvent démarrer à toute heure.</p>
          <ul class="plain">
            <li v-for="w in e.windows" :key="w.id">
              {{ w.weekdays_label }} · {{ w.start_local.slice(0, 5) }}–{{ w.end_local.slice(0, 5) }}<span v-if="w.label" class="small muted"> · {{ w.label }}</span>
              <button v-if="e.can_manage" type="button" class="link" :disabled="busy" @click="revokeWindow(e, w)">Retirer</button>
            </li>
          </ul>
          <h3>Gels planifiés</h3>
          <p v-if="!e.calendar_freezes.length" class="small muted">Aucun gel à venir.</p>
          <ul class="plain">
            <li v-for="f in e.calendar_freezes" :key="f.id">
              {{ dateTime(f.starts_at) }} → {{ dateTime(f.ends_at) }} · {{ f.reason }}<span v-if="f.active" class="badge warn">en cours</span>
              <button v-if="e.can_manage" type="button" class="link" :disabled="busy" @click="cancelFreeze(e, f)">Lever</button>
            </li>
          </ul>
        </div>
        <div>
          <h3>Demandes qui attendent</h3>
          <p v-if="!e.waiting.length && !e.scheduled.length" class="small muted">Aucune demande en attente d’heure.</p>
          <table v-else class="small" :data-testid="`cal-waiting-${e.slug}`">
            <thead><tr><th scope="col">Demande</th><th scope="col">Démarrage</th><th scope="col">Pourquoi</th></tr></thead>
            <tbody>
              <tr v-for="w in e.waiting" :key="w.change_id">
                <td><NuxtLink :to="`/demandes/${w.change_id}`">{{ w.ref }}</NuxtLink> {{ w.title }}</td>
                <td>{{ dateTime(w.run_after) }}</td><td>approuvée · {{ w.because }}</td>
              </tr>
              <tr v-for="s in e.scheduled" :key="s.change_id">
                <td><NuxtLink :to="`/demandes/${s.change_id}`">{{ s.ref }}</NuxtLink> {{ s.title }}</td>
                <td>pas avant {{ dateTime(s.not_before) }}</td><td>pas encore approuvée</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <section v-if="cal" class="card" aria-labelledby="cal-wiz-title" data-testid="cal-wizard">
      <h2 id="cal-wiz-title">Ajouter une fenêtre ou un gel</h2>
      <p v-if="!anyManage" class="banner info">Lecture seule : les approbateurs de l’environnement enregistrent fenêtres et gels. Vous pouvez calculer l’impact.</p>
      <WizardSteps :steps="steps" :current="step" label="Étapes du calendrier" @go="i => { if (i < step) step = i }" />

      <div v-if="stepId === 'type'" class="question" data-testid="cal-step-type">
        <div class="q-main">
          <label for="cal-env" class="q-label">Environnement</label>
          <select id="cal-env" v-model="form.environment" data-testid="cal-environment">
            <option v-for="e in cal.environments" :key="e.slug" :value="e.slug">{{ e.name }}{{ e.can_manage ? '' : ' (lecture seule)' }}</option>
          </select>
          <fieldset class="choices">
            <legend class="q-label">Type</legend>
            <label><input v-model="form.kind" type="radio" value="window" data-testid="cal-kind-window"> Fenêtre de déploiement <span class="small muted">: les écritures ne démarrent qu’à ces heures, chaque semaine</span></label>
            <label><input v-model="form.kind" type="radio" value="freeze" data-testid="cal-kind-freeze"> Gel planifié <span class="small muted">: aucune écriture ne démarre pendant une période</span></label>
          </fieldset>
        </div>
        <StepCoach wizard="calendrier" step="type" title="Fenêtre ou gel" :project="slug" :values="{}" :readonly="!anyManage" />
      </div>

      <div v-else-if="stepId === 'quand'" class="question" data-testid="cal-step-quand">
        <div class="q-main">
          <template v-if="form.kind === 'window'">
            <fieldset class="days">
              <legend class="q-label">Jours</legend>
              <label v-for="(d, i) in DAYS" :key="d"><input type="checkbox" :checked="form.weekdays.includes(i)" :data-testid="`cal-day-${i}`" @change="toggleDay(i)"> {{ d }}</label>
            </fieldset>
            <div class="row2">
              <div><label for="cal-start" class="q-label">De</label><input id="cal-start" v-model="form.start_local" type="time" data-testid="cal-start"></div>
              <div><label for="cal-end" class="q-label">À</label><input id="cal-end" v-model="form.end_local" type="time" data-testid="cal-end"></div>
            </div>
            <p class="small muted">Une fin avant le début couvre la nuit (ex. 22:00 → 02:00). Heures de {{ env?.timezone }}.</p>
            <label for="cal-label" class="q-label">Nom <span class="small muted">(facultatif)</span></label>
            <input id="cal-label" v-model="form.label" type="text" maxlength="120" placeholder="Soirées de maintenance" data-testid="cal-label">
          </template>
          <template v-else>
            <div class="row2">
              <div><label for="cal-from" class="q-label">Début</label><input id="cal-from" v-model="form.starts_at" type="datetime-local" data-testid="cal-from"></div>
              <div><label for="cal-to" class="q-label">Fin</label><input id="cal-to" v-model="form.ends_at" type="datetime-local" data-testid="cal-to"></div>
            </div>
            <p class="small muted">Heures de {{ env?.timezone }}.</p>
            <label for="cal-reason" class="q-label">Motif <span class="small muted">(requis, affiché sur les demandes retardées)</span></label>
            <input id="cal-reason" v-model="form.reason" type="text" maxlength="500" placeholder="Gel de fin d’année" data-testid="cal-reason">
          </template>
        </div>
        <StepCoach wizard="calendrier" step="quand" title="Quand" :project="slug" :values="coachValues" :readonly="!anyManage" @apply="applyCoach" />
      </div>

      <div v-else class="question" data-testid="cal-step-verifier">
        <div v-if="impact" class="q-main">
          <h3>{{ impact.title }} · {{ impact.environment.name }}</h3>
          <ul data-testid="cal-impact-lines">
            <li v-for="l in impact.lines" :key="l">{{ l }}</li>
          </ul>
          <table v-if="impact.affected.length" class="small" data-testid="cal-impact-affected">
            <thead><tr><th scope="col">Demande</th><th scope="col">Prévue</th><th scope="col">Effet</th></tr></thead>
            <tbody>
              <tr v-for="a in impact.affected" :key="a.change_id">
                <td><NuxtLink :to="`/demandes/${a.change_id}`">{{ a.ref }}</NuxtLink> {{ a.title }}</td>
                <td>{{ dateTime(a.at) }}</td>
                <td>{{ a.why }}<template v-if="a.moved_to"> : démarrera après {{ dateTime(a.moved_to) }}</template></td>
              </tr>
            </tbody>
          </table>
          <p v-if="!canSave" class="banner info">L’enregistrement exige le droit d’approbateur sur {{ impact.environment.name }}.</p>
        </div>
        <StepCoach wizard="calendrier" step="verifier" title="Vérifier l’impact" :project="slug" :values="{}" :readonly="!anyManage" />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button v-if="stepId !== 'verifier'" type="button" class="primary" :disabled="busy || (stepId === 'quand' && !whenReady)" data-testid="cal-next" @click="next">
          {{ stepId === 'quand' ? 'Calculer l’impact' : 'Suivant' }}
        </button>
        <button v-else type="button" class="primary" :disabled="busy || !canSave" data-testid="cal-save" @click="save">
          {{ form.kind === 'window' ? 'Enregistrer la fenêtre' : 'Enregistrer le gel' }}
        </button>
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
.week th[scope='row'] { min-width: 10rem; }
.week td { vertical-align: top; min-width: 6.5rem; }
.slot { white-space: nowrap; }
.slot.frozen { color: var(--bad); }
.cols { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 1.25rem; }
.plain { list-style: none; padding: 0; margin: 0.25rem 0 0.75rem; display: grid; gap: 0.3rem; }
.choices, .days { border: 0; padding: 0; margin: 0; display: grid; gap: 0.35rem; }
.days { grid-template-columns: repeat(auto-fill, minmax(7rem, 1fr)); }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }
.badge.warn { margin-left: 0.35rem; }
button.link { margin-left: 0.5rem; }
@media (max-width: 720px) {
  .question, .cols { grid-template-columns: minmax(0, 1fr); }
}
</style>
