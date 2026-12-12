<script setup lang="ts">
// Assistant de cadrage (ADR-0022) : la suite de questions versionnée guide la saisie de la fiche
// projet, étape par étape. Avant toute publication, l'état courant est figé et comparé à la saisie
// (instantané avant modification). Le serveur revalide tout et refuse toute valeur technique.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const error = ref<string | null>(null)
const errorField = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const data = ref<any | null>(null)
const grids = ref<any[]>([])
const form = reactive<Record<string, any>>({})
const step = ref(0)
const preview = ref<any | null>(null)
const reason = ref('')
const detail = ref<any | null>(null)
const restoring = ref<any | null>(null)
const prefillFrom = ref<string | null>(null)

const suiteSteps = computed<any[]>(() => data.value?.suite?.steps || [])
const steps = computed(() => [
  ...suiteSteps.value.map((s: any) => ({ id: s.id, title: s.title })),
  { id: 'verifier', title: 'Vérifier et publier' },
])
const isReview = computed(() => step.value === steps.value.length - 1)
const fieldsByKey = computed<Record<string, any>>(() =>
  Object.fromEntries((data.value?.fields || []).map((f: any) => [f.field, f])),
)
const current = computed(() => data.value?.current)
const coachStep = computed(() => steps.value[step.value]?.id || 'verifier')
const KINDS: Record<string, string> = { email: 'email', date: 'date', repository: 'repository', text: 'text500' }

const draft = useDraft({
  wizard: 'cadrage',
  project: () => slug.value,
  step,
  snapshot: () => ({ ...form }),
  restore: (d, st) => {
    fillForm(d)
    step.value = Math.min(st, Math.max(0, steps.value.length - 2))
  },
  title: () => 'Fiche de contexte',
  enabled: () => !!data.value?.can_edit,
})

function applyCoach(field: string, value: any) {
  if (!(field in form)) return
  const f = fieldsByKey.value[field]
  form[field] = f?.type === 'multi' ? [...(Array.isArray(value) ? value : [value])] : value
}

function fillForm(ctx: Record<string, any> | null) {
  for (const f of data.value?.fields || []) {
    const v = ctx?.[f.field]
    form[f.field] = f.type === 'multi' ? [...(v || [])] : v ?? (f.type === 'bool' ? null : '')
  }
}

async function load() {
  const [ctx, ready] = await Promise.all([
    api.get(`/projects/${slug.value}/context`),
    api.get(`/projects/${slug.value}/readiness`),
  ])
  data.value = ctx
  grids.value = ready.environments
  fillForm(ctx.current?.context || null)
}

onMounted(async () => {
  try {
    await load()
    const pre = takePrefill('fiche', slug.value)
    if (pre?.values && data.value?.can_edit) {
      fillForm(pre.values)
      prefillFrom.value = pre.from || 'la lecture du dépôt'
    }
    if (!pre?.values) await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function payload(): Record<string, any> {
  const out: Record<string, any> = {}
  for (const f of data.value?.fields || []) {
    const v = form[f.field]
    if (v === '' || v === null || (Array.isArray(v) && !v.length)) continue
    out[f.field] = v
  }
  return out
}

function stepOfField(field: string | undefined): number {
  const key = (field || '').replace('/context/', '')
  const i = suiteSteps.value.findIndex((s: any) => s.questions.some((q: any) => q.field === key))
  return i < 0 ? step.value : i
}

async function next() {
  error.value = null
  errorField.value = null
  if (step.value < steps.value.length - 2) {
    step.value += 1
    return
  }
  busy.value = true
  try {
    preview.value = await api.post(`/projects/${slug.value}/context/preview`, { context: payload() })
    step.value = steps.value.length - 1
  } catch (e: any) {
    error.value = errorText(e)
    errorField.value = e?.field || null
    step.value = stepOfField(e?.field)
  } finally {
    busy.value = false
  }
}

async function publish() {
  if (!preview.value) return
  busy.value = true
  error.value = null
  try {
    const suite = data.value?.suite ? { slug: data.value.suite.slug, version: data.value.suite.version } : undefined
    const row = await api.post(`/projects/${slug.value}/context`, {
      context: payload(),
      reason: reason.value,
      expected_version: preview.value.snapshot?.version ?? 0,
      ...(suite ? { suite } : {}),
    })
    notice.value = row.previous_version
      ? `Fiche publiée en version ${row.version}. L’instantané de la version ${row.previous_version} reste consultable et rétablissable dans l’historique.`
      : `Fiche publiée en version ${row.version}.`
    reason.value = ''
    preview.value = null
    step.value = 0
    await draft.clear()
    await load()
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot') {
      preview.value = await api.post(`/projects/${slug.value}/context/preview`, { context: payload() }).catch(() => null)
    }
  } finally {
    busy.value = false
  }
}

async function openVersion(v: number) {
  error.value = null
  try {
    detail.value = await api.get(`/projects/${slug.value}/context/versions/${v}`)
  } catch (e) {
    error.value = errorText(e)
  }
}

async function prepareRestore(v: number) {
  error.value = null
  try {
    const old = await api.get(`/projects/${slug.value}/context/versions/${v}`)
    const cmp = await api.post(`/projects/${slug.value}/context/preview`, { context: old.version.context })
    restoring.value = { version: v, preview: cmp, reason: '' }
  } catch (e) {
    error.value = errorText(e)
  }
}

async function confirmRestore() {
  if (!restoring.value) return
  busy.value = true
  error.value = null
  try {
    const row = await api.post(`/projects/${slug.value}/context/restore`, {
      version: restoring.value.version,
      reason: restoring.value.reason,
      expected_version: restoring.value.preview.snapshot?.version ?? 0,
    })
    notice.value = `Version ${restoring.value.version} rétablie : nouvelle version ${row.version}.`
    restoring.value = null
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Cadrage
        </div>
        <h1>Cadrage du projet</h1>
        <p class="small muted">
          Décrivez le besoin, pas la technique : Rackloom choisit ensuite le réseau, la taille et l’emplacement.
          <template v-if="data?.suite">
            Questions de la suite <span class="mono">{{ data.suite.slug }}@{{ data.suite.version }}</span>
            ({{ data.suite.questions_count }} questions, évaluée au chargement).
          </template>
        </p>
      </div>
    </div>

    <div v-if="error" class="banner bad" role="alert" data-testid="cadrage-error">{{ error }}</div>
    <div v-if="notice" class="banner ok" role="status" data-testid="cadrage-notice">{{ notice }}</div>
    <DraftBanner :draft="draft" :steps="steps" />
    <div v-if="prefillFrom" class="banner info" role="status" data-testid="prefill-banner">
      Fiche préremplie depuis « {{ prefillFrom }} » (lecture du dépôt) : relisez chaque étape, puis comparez avec l’instantané avant de publier.
    </div>

    <div class="grid-main">
      <section class="card" aria-labelledby="wizard-title" data-testid="cadrage-wizard">
        <h2 id="wizard-title">Assistant de cadrage</h2>
        <p v-if="data && !data.can_edit" class="banner info">
          Lecture seule : le référent, les opérateurs et les administrateurs du projet modifient la fiche.
        </p>
        <template v-if="data?.suite && data.can_edit">
          <WizardSteps :steps="steps" :current="step" label="Étapes du cadrage" @go="i => (step = i)" />

          <div v-if="!isReview" :data-testid="`step-${suiteSteps[step]?.id}`">
            <p class="muted">{{ suiteSteps[step]?.intro }}</p>
            <div v-for="q in suiteSteps[step]?.questions || []" :key="q.field" class="question" :class="{ invalid: errorField === `/context/${q.field}` }">
              <div class="q-main">
                <label :for="`f-${q.field}`" class="q-label">
                  {{ q.text }}
                  <span v-if="fieldsByKey[q.field]?.required" class="small muted">(requis)</span>
                </label>
                <template v-if="fieldsByKey[q.field]?.type === 'enum'">
                  <select :id="`f-${q.field}`" v-model="form[q.field]" :data-testid="`field-${q.field}`">
                    <option value="">— Choisir —</option>
                    <option v-for="o in fieldsByKey[q.field].options" :key="o.value" :value="o.value">{{ o.label }}</option>
                  </select>
                </template>
                <fieldset v-else-if="fieldsByKey[q.field]?.type === 'multi'" :id="`f-${q.field}`" class="checks" :data-testid="`field-${q.field}`">
                  <legend class="sr-only">{{ q.text }}</legend>
                  <label v-for="o in fieldsByKey[q.field].options" :key="o.value" class="check">
                    <input v-model="form[q.field]" type="checkbox" :value="o.value"> {{ o.label }}
                  </label>
                </fieldset>
                <fieldset v-else-if="fieldsByKey[q.field]?.type === 'bool'" :id="`f-${q.field}`" class="checks" :data-testid="`field-${q.field}`">
                  <legend class="sr-only">{{ q.text }}</legend>
                  <label class="check"><input v-model="form[q.field]" type="radio" :value="true"> Oui</label>
                  <label class="check"><input v-model="form[q.field]" type="radio" :value="false"> Non</label>
                </fieldset>
                <textarea
                  v-else-if="fieldsByKey[q.field]?.type === 'text'"
                  :id="`f-${q.field}`" v-model="form[q.field]" rows="3"
                  :maxlength="fieldsByKey[q.field].max_length" :data-testid="`field-${q.field}`"
                />
                <input
                  v-else
                  :id="`f-${q.field}`" v-model="form[q.field]"
                  :type="fieldsByKey[q.field]?.type === 'email' ? 'email' : fieldsByKey[q.field]?.type === 'date' ? 'date' : 'url'"
                  :data-testid="`field-${q.field}`"
                >
                <FieldCheck
                  v-if="KINDS[fieldsByKey[q.field]?.type]"
                  :kind="KINDS[fieldsByKey[q.field]?.type]!"
                  :value="form[q.field]"
                  :testid="`live-${q.field}`"
                  @fix="v => (form[q.field] = v)"
                />
              </div>
              <aside class="q-help" :aria-label="`Accompagnement : ${q.text}`">
                <p class="small">{{ q.help }}</p>
                <p v-if="q.example" class="small muted">Exemple : « {{ q.example }} »</p>
              </aside>
            </div>
            <StepCoach
              wizard="cadrage" :step="coachStep" :title="steps[step]?.title" :project="slug"
              :values="payload()" class="step-coach-wide" @apply="applyCoach"
            />
          </div>

          <div v-else data-testid="step-verifier">
            <template v-if="preview">
              <div class="banner info" data-testid="snapshot-banner">
                <template v-if="preview.snapshot">
                  Instantané avant modification : version {{ preview.snapshot.version }}
                  du {{ dateTime(preview.snapshot.created_at) }}, empreinte <span class="mono">{{ preview.snapshot.digest.slice(0, 12) }}</span>.
                  Il reste consultable et rétablissable après la publication.
                </template>
                <template v-else>Première version de la fiche : aucun instantané antérieur.</template>
              </div>
              <p><strong>{{ preview.changed }}</strong> champ(s) modifié(s).</p>
              <CompareTable :rows="preview.rows" testid="cadrage-compare" />
              <label for="reason" class="q-label reason-label">Motif de la modification</label>
              <input id="reason" v-model="reason" type="text" maxlength="500" placeholder="Ex. : ouverture aux partenaires" data-testid="cadrage-reason">
            </template>
          </div>

          <StepCoach
            v-if="isReview" wizard="cadrage" step="verifier" title="Vérifier et publier" :project="slug"
            :values="payload()" class="step-coach-wide"
          />
          <div class="actions wizard-actions">
            <DraftStatus :draft="draft" />
            <button type="button" :disabled="step === 0 || busy" data-testid="wizard-prev" @click="step -= 1">Précédent</button>
            <button v-if="!isReview" type="button" class="primary" :disabled="busy" data-testid="wizard-next" @click="next">
              {{ step === steps.length - 2 ? 'Comparer avec la version actuelle' : 'Suivant' }}
            </button>
            <button
              v-else type="button" class="primary"
              :disabled="busy || !preview || !reason.trim() || preview.changed === 0"
              data-testid="cadrage-publish" @click="publish"
            >Publier la nouvelle version</button>
          </div>
        </template>
      </section>

      <div>
        <section class="card" aria-labelledby="current-title" data-testid="cadrage-current">
          <h2 id="current-title">Fiche en vigueur</h2>
          <p v-if="!current" class="empty">Aucune fiche publiée.</p>
          <template v-else>
            <p class="small muted">
              Version {{ current.version }} · {{ dateTime(current.created_at) }} · {{ current.author || '—' }}
            </p>
            <table>
              <tbody>
                <tr v-for="r in current.table" :key="r.field">
                  <th scope="row">{{ r.label }}</th>
                  <td>{{ r.value }}</td>
                </tr>
              </tbody>
            </table>
          </template>
        </section>
        <section class="card" aria-labelledby="ready-title" data-testid="cadrage-readiness">
          <h2 id="ready-title">Prêt à déployer ?</h2>
          <ReadinessGrid v-for="g in grids" :key="g.environment.slug" :grid="g" compact />
        </section>
      </div>
    </div>

    <section class="card" aria-labelledby="history-title" data-testid="cadrage-history">
      <h2 id="history-title">Historique des versions</h2>
      <p v-if="!data?.versions?.length" class="empty">Aucune version.</p>
      <table v-else>
        <thead>
          <tr>
            <th scope="col">Version</th>
            <th scope="col">Date</th>
            <th scope="col">Auteur</th>
            <th scope="col">Motif</th>
            <th scope="col">Empreinte</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="v in data.versions" :key="v.version" :data-testid="`version-${v.version}`">
            <td>{{ v.version }}<span v-if="v.restored_from" class="small muted"> (retour à {{ v.restored_from }})</span></td>
            <td class="small">{{ dateTime(v.created_at) }}</td>
            <td>{{ v.author || '—' }}</td>
            <td>{{ v.reason }}</td>
            <td class="mono small">{{ v.digest.slice(0, 12) }}</td>
            <td class="actions">
              <button type="button" :data-testid="`open-version-${v.version}`" @click="openVersion(v.version)">Voir les changements</button>
              <button
                v-if="data.can_edit && v.version !== current?.version" type="button"
                :data-testid="`restore-version-${v.version}`" @click="prepareRestore(v.version)"
              >Revenir à cette version</button>
            </td>
          </tr>
        </tbody>
      </table>

      <div v-if="detail" class="sub" data-testid="version-detail">
        <h3>Version {{ detail.version.version }} : changements par rapport à l’instantané précédent</h3>
        <CompareTable :rows="detail.rows" only-changed testid="version-compare" />
        <button type="button" @click="detail = null">Fermer</button>
      </div>

      <div v-if="restoring" class="sub" data-testid="restore-preview">
        <h3>Revenir à la version {{ restoring.version }}</h3>
        <p class="small muted">
          Instantané avant modification : version {{ restoring.preview.snapshot?.version }}. Le retour crée une
          nouvelle version ; aucune version n’est effacée.
        </p>
        <CompareTable :rows="restoring.preview.rows" only-changed testid="restore-compare" />
        <label for="restore-reason" class="q-label">Motif</label>
        <input id="restore-reason" v-model="restoring.reason" type="text" maxlength="500" data-testid="restore-reason">
        <div class="actions">
          <button type="button" @click="restoring = null">Annuler</button>
          <button
            type="button" class="primary" :disabled="busy || !restoring.reason.trim() || restoring.preview.changed === 0"
            data-testid="restore-confirm" @click="confirmRestore"
          >Confirmer le retour</button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; padding: 0.85rem 0; border-top: 1px solid var(--border); }
.question.invalid .q-main { border-left: 3px solid var(--bad); padding-left: 0.6rem; }
.q-label { display: block; font-weight: 500; margin-bottom: 0.35rem; }
.q-main textarea, .q-main input, .q-main select { width: 100%; }
.q-main input[type='checkbox'], .q-main input[type='radio'] { width: auto; margin: 0; }
.q-help { background: var(--surface-2); border-radius: var(--radius); padding: 0.6rem 0.8rem; align-self: start; }
.q-help p { margin: 0 0 0.3rem; }
.checks { border: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; }
.check { display: inline-flex; align-items: center; gap: 0.35rem; }
.reason-label { margin-top: 1rem; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
@media (max-width: 760px) { .question { grid-template-columns: 1fr; } }
</style>
