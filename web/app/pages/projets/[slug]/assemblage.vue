<script setup lang="ts">
// Plan d'assemblage depuis une phrase (ADR-0022, vague 5, DP06). L'assistant propose un brouillon
// d'éléments de besoin ; le serveur le revalide comme une saisie. La personne garde, corrige, compare
// avec l'instantané et publie le plan. Publier ne crée rien : chaque élément ouvre ensuite son
// assistant habituel, prérempli, avec sa propre comparaison avant publication.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const sentence = ref('')
const proposal = ref<any | null>(null)
const proposalNotice = ref<string | null>(null)
const statuses = ref<Record<string, any>>({})
const rows = ref<any[]>([])
const addKind = ref('design')
const preview = ref<any | null>(null)
const reason = ref('')
const detail = ref<any | null>(null)
const restoring = ref<any | null>(null)

const schema = computed<any>(() => data.value?.schema || { kinds: [], environments: [], steps: [], app_exposures: {}, app_kinds: {}, fiche_exposures: {}, dependencies: {} })
const steps = computed(() => schema.value.steps.map((s: any) => ({ id: s.id, title: s.title })))
const stepId = computed(() => steps.value[step.value]?.id || 'phrase')
const kindLabel = (k: string) => schema.value.kinds.find((x: any) => x.id === k)?.label || k
const FIELD_ORDER = ['name', 'title', 'subject', 'summary', 'purpose', 'app_kind', 'exposure', 'dependencies', 'app', 'repository', 'environment', 'confirm_production']
const kindFields = (k: string): string[] =>
  [...(schema.value.kinds.find((x: any) => x.id === k)?.fields || [])].sort((a, b) => FIELD_ORDER.indexOf(a) - FIELD_ORDER.indexOf(b))
const envKind = (s: string) => schema.value.environments.find((e: any) => e.slug === s)?.kind
const kept = computed(() => rows.value.filter(r => r.keep))

const STATUS: Record<string, { label: string; tone: string }> = {
  done: { label: 'En place', tone: 'ok' },
  todo: { label: 'À faire', tone: 'info' },
  blocked: { label: 'Bloqué', tone: 'warn' },
  unavailable: { label: 'Non disponible', tone: 'neutral' },
  design: { label: 'À concevoir', tone: 'neutral' },
}
const FIELD_LABELS: Record<string, string> = {
  purpose: 'Finalité', app_kind: 'Type', exposure: 'Exposition', dependencies: 'Dépendances', environment: 'Environnement',
  name: 'Nom', title: 'Titre', app: 'Application', repository: 'Dépôt', subject: 'Sujet', summary: 'Résumé',
}

function needText(e: any): string {
  const n = e.need || {}
  return Object.keys(n)
    .filter(k => k !== 'confirm_production')
    .map(k => `${FIELD_LABELS[k] || k} : ${Array.isArray(n[k]) ? n[k].join(', ') : valueLabel(e.kind, k, n[k])}`)
    .join(' · ')
}
function valueLabel(kind: string, key: string, v: any): string {
  if (key === 'exposure') return (kind === 'fiche' ? schema.value.fiche_exposures : schema.value.app_exposures)[v] || v
  if (key === 'app_kind') return schema.value.app_kinds[v] || v
  return String(v)
}

async function load() {
  data.value = await api.get(`/projects/${slug.value}/assembly`)
}
// ADR-0023 : la phrase et les éléments en cours de relecture sont repris sur un autre appareil.
const draft = useDraft({
  wizard: 'assembly',
  project: () => slug.value,
  step,
  snapshot: () => ({ sentence: sentence.value, rows: JSON.parse(JSON.stringify(rows.value)) }),
  restore: (d, st) => {
    sentence.value = d.sentence || ''
    rows.value = Array.isArray(d.rows) ? d.rows : []
    step.value = rows.value.length ? Math.min(st, 1) : 0
  },
  title: () => sentence.value.slice(0, 60) || 'Plan d’assemblage',
  enabled: () => !!data.value?.can_edit,
})
const prefillFrom = ref<string | null>(null)
onMounted(async () => {
  try {
    await load()
    // ADR-0023 : un modèle de projet préremplit le plan ; la personne relit, compare et publie.
    const pre = takePrefill('assembly', slug.value)
    if (pre?.values?.elements?.length && data.value?.can_edit) {
      sentence.value = pre.values.sentence || ''
      proposal.value = null
      toRows(pre.values.elements)
      step.value = 1
      prefillFrom.value = pre.from || 'un modèle de projet'
      return
    }
    // ADR-0023 (vague 6a) : une phrase tapée dans la recherche ⌘K devient le point de départ.
    if (pre?.values?.sentence && data.value?.can_edit) {
      sentence.value = String(pre.values.sentence).slice(0, 500)
      prefillFrom.value = pre.from || 'la recherche'
      return
    }
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function toRows(elements: any[]) {
  rows.value = elements.map((e: any) => ({
    keep: true,
    kind: e.kind,
    why: e.why || '',
    id: e.id,
    need: {
      ...e.need,
      ...(kindFields(e.kind).includes('dependencies') ? { dependencies: [...(e.need.dependencies || [])] } : {}),
    },
  }))
}

async function propose() {
  busy.value = true
  error.value = null
  proposalNotice.value = null
  try {
    const out = await api.post(`/projects/${slug.value}/assembly/propose`, { sentence: sentence.value })
    proposal.value = out.proposal
    proposalNotice.value = out.notice
    statuses.value = out.statuses || {}
    if (out.proposal.outcome === 'ok') {
      toRows(out.proposal.elements)
      step.value = 1
    }
    data.value.proposals = [out.proposal, ...(data.value.proposals || [])]
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

function go(i: number) {
  if (i < step.value) step.value = i
}

function startManual() {
  proposal.value = null
  statuses.value = {}
  toRows(data.value?.current?.plan?.elements || [])
  step.value = 1
}
function addRow() {
  const env = schema.value.environments.find((e: any) => e.kind !== 'prod')?.slug || ''
  const need: any = {}
  for (const f of kindFields(addKind.value)) {
    if (f === 'environment') need.environment = env
    else if (f === 'exposure') need.exposure = addKind.value === 'fiche' ? 'internal' : 'none'
    else if (f === 'dependencies') need.dependencies = []
    else if (f !== 'confirm_production' && f !== 'app_kind') need[f] = ''
  }
  rows.value.push({ keep: true, kind: addKind.value, why: '', need })
}

function cleanNeed(r: any) {
  const out: any = {}
  for (const [k, v] of Object.entries(r.need)) {
    if (v === undefined || v === null || v === '') continue
    if (Array.isArray(v) && !v.length) continue
    if (k === 'confirm_production' && envKind(r.need.environment) !== 'prod') continue
    out[k] = v
  }
  return out
}
function plan() {
  return {
    sentence: proposal.value?.sentence || sentence.value || data.value?.current?.plan?.sentence || '',
    elements: kept.value.map(r => ({ kind: r.kind, need: cleanNeed(r), ...(r.why ? { why: r.why } : {}) })),
  }
}

async function toReview() {
  busy.value = true
  error.value = null
  try {
    preview.value = await api.post(`/projects/${slug.value}/assembly/preview`, { plan: plan() })
    step.value = 2
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function publish() {
  if (!preview.value) return
  busy.value = true
  error.value = null
  try {
    const row = await api.post(`/projects/${slug.value}/assembly`, {
      plan: plan(), reason: reason.value, expected_version: preview.value.snapshot?.version ?? 0,
      ...(proposal.value?.outcome === 'ok' ? { proposal_id: proposal.value.id } : {}),
    })
    notice.value = row.previous_version
      ? `Version ${row.version} du plan publiée. L’instantané de la version ${row.previous_version} reste consultable.`
      : `Version ${row.version} du plan publiée. Ouvrez chaque élément dans son assistant, dans l’ordre.`
    reason.value = ''
    preview.value = null
    proposal.value = null
    rows.value = []
    step.value = 0
    sentence.value = ''
    prefillFrom.value = null
    await draft.clear()
    await load()
  } catch (e: any) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

function openStep(s: any) {
  if (!s.action) return
  if (s.action.prefill) putPrefill(s.action.prefill.kind as PrefillKind, slug.value, { from: 'plan d’assemblage', values: s.action.prefill.values })
  navigateTo(s.action.page)
}

async function openVersion(v: number) {
  try {
    detail.value = await api.get(`/projects/${slug.value}/assembly/versions/${v}`)
  } catch (e) {
    error.value = errorText(e)
  }
}
async function prepareRestore(v: number) {
  try {
    const old = await api.get(`/projects/${slug.value}/assembly/versions/${v}`)
    const pv = await api.post(`/projects/${slug.value}/assembly/preview`, { plan: old.plan })
    restoring.value = { version: v, preview: pv, reason: '' }
  } catch (e) {
    error.value = errorText(e)
  }
}
async function confirmRestore() {
  busy.value = true
  try {
    const row = await api.post(`/projects/${slug.value}/assembly/restore`, {
      version: restoring.value.version, reason: restoring.value.reason, expected_version: restoring.value.preview.snapshot?.version ?? 0,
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
const OUTCOME: Record<string, string> = { ok: 'Retenue pour relecture', rejected: 'Refusée par le serveur', unavailable: 'Assistant indisponible' }
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Plan d’assemblage
        </div>
        <h1>Plan d’assemblage</h1>
        <p class="small muted">
          Une phrase devient un plan ordonné : fiche, hôte d’applications, application, comptes, nom interne, dépôt et
          confiance CI. Chaque élément reste un besoin, revalidé par le serveur ; rien n’est créé sans passer par
          l’assistant habituel et son approbation.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="asm-error">{{ error }}</div>
    <DraftBanner :draft="draft" :steps="steps" />
    <div v-if="prefillFrom" class="banner info" role="status" data-testid="prefill-banner">
      Prérempli depuis {{ prefillFrom }} : relisez chaque élément, corrigez les noms, puis comparez avec l’instantané avant
      de publier. Rien n’est créé à la publication du plan.
    </div>
    <div v-if="notice" class="banner ok" role="status" data-testid="asm-notice">{{ notice }}</div>

    <section class="card" aria-labelledby="plan-title" data-testid="asm-current">
      <h2 id="plan-title">Plan en vigueur</h2>
      <p v-if="!data?.current" class="empty">
        Aucun plan publié. Décrivez votre besoin en une phrase ci-dessous, ou
        <NuxtLink :to="`/projets/${slug}/modeles`" data-testid="asm-from-blueprint">partez d’un modèle de projet</NuxtLink>.
      </p>
      <template v-else>
        <p class="small muted">
          Version {{ data.current.version }} · {{ dateTime(data.current.created_at) }} · {{ data.current.author || '—' }} ·
          {{ data.current.reason }} · <strong>{{ data.done }} / {{ data.steps.length }}</strong> en place
        </p>
        <p v-if="data.current.plan.sentence" class="quote">« {{ data.current.plan.sentence }} »</p>
        <p class="actions">
          <NuxtLink class="button primary" :to="`/projets/${slug}/parcours`" data-testid="asm-journey">Suivre le parcours guidé</NuxtLink>
        </p>
        <div class="table-scroll">
          <table data-testid="asm-steps">
            <thead>
              <tr>
                <th scope="col">N°</th><th scope="col">Élément</th><th scope="col">Besoin</th><th scope="col">Après</th>
                <th scope="col">État</th><th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in data.steps" :key="s.id" :data-testid="`asm-step-${s.kind}`">
                <td class="mono">{{ s.id }}</td>
                <th scope="row">{{ s.kind_label }}</th>
                <td class="small">{{ needText(s) }}</td>
                <td class="mono small">{{ s.after.join(', ') || '—' }}</td>
                <td>
                  <span class="badge" :class="STATUS[s.status]?.tone">{{ STATUS[s.status]?.label }}</span>
                  <div class="small muted">{{ s.label }}</div>
                </td>
                <td>
                  <button v-if="s.action && data.can_edit" type="button" :data-testid="`asm-open-${s.kind}`" @click="openStep(s)">{{ s.action.label }}</button>
                  <span v-else class="small muted">—</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>

    <section v-if="data?.can_edit" class="card" aria-labelledby="wiz-title" data-testid="asm-wizard">
      <h2 id="wiz-title">{{ data?.current ? 'Modifier le plan' : 'Composer un plan' }}</h2>
      <WizardSteps :steps="steps" :current="step" label="Étapes du plan" @go="go" />
      <div class="question" :class="{ wide: stepId === 'elements' }" :data-testid="`asm-step-${stepId}`">
        <div class="q-main">
          <template v-if="stepId === 'phrase'">
            <label for="asm-sentence" class="q-label">Décrivez ce que vous voulez obtenir</label>
            <textarea id="asm-sentence" v-model="sentence" rows="3" maxlength="500" data-testid="asm-sentence"
              placeholder="Ex. : je veux l’appli agenda en recette, accessible sur un nom interne, avec un dépôt GitHub" />
            <p class="small muted">
              Assistant : {{ data.assistant.adapter === 'ollama' ? 'Ollama sur site' : data.assistant.adapter === 'disabled' ? 'désactivé' : 'fictif' }}
              <span v-if="data.assistant.simulated" class="badge warn">Simulé</span>
            </p>
            <div v-if="proposalNotice" class="banner warn" role="status" data-testid="asm-proposal-notice">{{ proposalNotice }}</div>
            <div class="actions">
              <button type="button" class="primary" :disabled="busy || !sentence.trim()" data-testid="asm-propose" @click="propose">Proposer un plan</button>
              <button type="button" :disabled="busy" data-testid="asm-manual" @click="startManual">{{ data.current ? 'Partir du plan en vigueur' : 'Composer à la main' }}</button>
            </div>
          </template>

          <template v-else-if="stepId === 'elements'">
            <ul v-if="proposal?.questions?.length" class="questions" data-testid="asm-questions">
              <li v-for="(q, i) in proposal.questions" :key="i"><span class="badge info">Question</span> {{ q }}</li>
            </ul>
            <div class="table-scroll">
              <table class="edit-table" data-testid="asm-elements">
                <thead>
                  <tr>
                    <th scope="col"><span class="sr-only">Garder</span></th><th scope="col">Élément</th><th scope="col">Besoin</th>
                    <th scope="col">Pourquoi</th><th scope="col">État</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(r, i) in rows" :key="i" :class="{ dropped: !r.keep }" :data-testid="`asm-el-${i}`">
                    <td><input v-model="r.keep" type="checkbox" :aria-label="`Garder ${kindLabel(r.kind)}`" :data-testid="`asm-keep-${i}`"></td>
                    <th scope="row">{{ kindLabel(r.kind) }}</th>
                    <td class="fields">
                      <template v-for="f in kindFields(r.kind)" :key="f">
                        <label v-if="f === 'environment'" class="field">{{ FIELD_LABELS[f] }}
                          <select v-model="r.need.environment" :data-testid="`asm-env-${i}`">
                            <option v-for="e in schema.environments" :key="e.slug" :value="e.slug">{{ e.name }}</option>
                          </select>
                        </label>
                        <label v-else-if="f === 'confirm_production'" v-show="envKind(r.need.environment) === 'prod'" class="field check">
                          <input v-model="r.need.confirm_production" type="checkbox" :data-testid="`asm-prod-${i}`"> Je demande la production
                        </label>
                        <label v-else-if="f === 'exposure'" class="field">{{ FIELD_LABELS[f] }}
                          <select v-model="r.need.exposure">
                            <option v-for="(label, k) in (r.kind === 'fiche' ? schema.fiche_exposures : schema.app_exposures)" :key="k" :value="k">{{ label }}</option>
                          </select>
                        </label>
                        <label v-else-if="f === 'app_kind'" class="field">{{ FIELD_LABELS[f] }}
                          <select v-model="r.need.app_kind">
                            <option :value="undefined">—</option>
                            <option v-for="(label, k) in schema.app_kinds" :key="k" :value="k">{{ label }}</option>
                          </select>
                        </label>
                        <fieldset v-else-if="f === 'dependencies'" class="field deps">
                          <legend>{{ FIELD_LABELS[f] }}</legend>
                          <label v-for="(label, k) in schema.dependencies" :key="k" class="check">
                            <input v-model="r.need.dependencies" type="checkbox" :value="k"> {{ label }}
                          </label>
                        </fieldset>
                        <label v-else class="field">{{ FIELD_LABELS[f] || f }}
                          <input v-model="r.need[f]" type="text" :maxlength="f === 'summary' ? 300 : 120" :data-testid="`asm-${f}-${i}`">
                        </label>
                      </template>
                    </td>
                    <td class="small">{{ r.why || '—' }}</td>
                    <td>
                      <template v-if="r.id && statuses[r.id]">
                        <span class="badge" :class="STATUS[statuses[r.id].status]?.tone">{{ STATUS[statuses[r.id].status]?.label }}</span>
                        <div class="small muted">{{ statuses[r.id].label }}</div>
                      </template>
                      <span v-else class="small muted">—</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="actions add-row">
              <label for="asm-add-kind" class="sr-only">Type d’élément à ajouter</label>
              <select id="asm-add-kind" v-model="addKind" data-testid="asm-add-kind">
                <option v-for="k in schema.kinds" :key="k.id" :value="k.id">{{ k.label }}</option>
              </select>
              <button type="button" data-testid="asm-add" @click="addRow">Ajouter un élément</button>
            </div>
          </template>

          <template v-else>
            <template v-if="preview">
              <div class="banner info" data-testid="asm-snapshot-banner">
                <template v-if="preview.snapshot">
                  Instantané avant modification : version {{ preview.snapshot.version }} du {{ dateTime(preview.snapshot.created_at) }},
                  empreinte <span class="mono">{{ preview.snapshot.digest.slice(0, 12) }}</span>. Elle reste consultable et rétablissable.
                </template>
                <template v-else>Premier plan : aucun instantané antérieur.</template>
              </div>
              <p><strong>{{ preview.changed }}</strong> ligne(s) modifiée(s). Publier ne crée rien.</p>
              <CompareTable :rows="preview.rows" testid="asm-compare" />
              <h3>Ordre et état</h3>
              <div class="table-scroll">
                <table data-testid="asm-preview-steps">
                  <thead><tr><th scope="col">N°</th><th scope="col">Élément</th><th scope="col">Après</th><th scope="col">État</th></tr></thead>
                  <tbody>
                    <tr v-for="e in preview.plan.elements" :key="e.id">
                      <td class="mono">{{ e.id }}</td><th scope="row">{{ kindLabel(e.kind) }}</th>
                      <td class="mono small">{{ e.after.join(', ') || '—' }}</td>
                      <td><span class="badge" :class="STATUS[preview.statuses[e.id].status]?.tone">{{ STATUS[preview.statuses[e.id].status]?.label }}</span>
                        <div class="small muted">{{ preview.statuses[e.id].label }}</div></td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <label for="asm-reason" class="q-label">Motif</label>
              <input id="asm-reason" v-model="reason" type="text" maxlength="500" placeholder="Ex. : plan de l’agenda" data-testid="asm-reason">
            </template>
          </template>
        </div>
        <StepCoach
          wizard="assembly" :step="stepId" :title="steps[step]?.title" :project="slug"
          :help="schema.steps[step]?.help" :values="{ sentence }" :readonly="!data?.can_edit"
          :observed="proposal?.code ? [proposal.code] : []"
          @apply="(f: string, v: any) => { if (f === 'sentence') sentence = v }"
        />
      </div>
      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button v-if="stepId === 'elements'" type="button" class="primary" :disabled="busy || !kept.length" data-testid="asm-next" @click="toReview">Comparer avec l’instantané</button>
        <button v-if="stepId === 'verifier'" type="button" class="primary" :disabled="busy || !preview || !reason.trim() || preview.changed === 0" data-testid="asm-publish" @click="publish">Publier le plan</button>
      </div>
    </section>

    <section class="card" aria-labelledby="hist-title" data-testid="asm-history">
      <h2 id="hist-title">Historique</h2>
      <h3>Versions du plan</h3>
      <p v-if="!data?.versions?.length" class="empty">Aucune version.</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">Version</th><th scope="col">Date</th><th scope="col">Auteur</th><th scope="col">Éléments</th><th scope="col">Motif</th><th scope="col">Action</th></tr></thead>
          <tbody>
            <tr v-for="v in data.versions" :key="v.version" :data-testid="`asm-version-${v.version}`">
              <td>{{ v.version }}<span v-if="v.restored_from" class="small muted"> (retour à {{ v.restored_from }})</span></td>
              <td class="small">{{ dateTime(v.created_at) }}</td>
              <td>{{ v.author || '—' }}</td>
              <td>{{ v.plan.elements.length }}</td>
              <td>{{ v.reason }}</td>
              <td class="actions">
                <button type="button" @click="openVersion(v.version)">Voir les changements</button>
                <button v-if="data.can_edit && v.version !== data.current?.version" type="button" @click="prepareRestore(v.version)">Revenir à cette version</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="detail" class="sub" data-testid="asm-version-detail">
        <h3>Version {{ detail.version }} : changements par rapport à l’instantané précédent</h3>
        <CompareTable :rows="detail.rows" only-changed testid="asm-version-compare" />
        <button type="button" @click="detail = null">Fermer</button>
      </div>
      <div v-if="restoring" class="sub" data-testid="asm-restore-preview">
        <h3>Revenir à la version {{ restoring.version }}</h3>
        <p class="small muted">Instantané avant modification : version {{ restoring.preview.snapshot?.version }}. Le retour crée une nouvelle version.</p>
        <CompareTable :rows="restoring.preview.rows" only-changed testid="asm-restore-compare" />
        <label for="asm-restore-reason" class="q-label">Motif</label>
        <input id="asm-restore-reason" v-model="restoring.reason" type="text" maxlength="500">
        <div class="actions">
          <button type="button" @click="restoring = null">Annuler</button>
          <button type="button" class="primary" :disabled="busy || !restoring.reason.trim() || restoring.preview.changed === 0" @click="confirmRestore">Confirmer le retour</button>
        </div>
      </div>
      <h3>Propositions de l’assistant</h3>
      <p v-if="!data?.proposals?.length" class="empty">Aucune proposition.</p>
      <div v-else class="table-scroll">
        <table data-testid="asm-proposals">
          <thead><tr><th scope="col">Date</th><th scope="col">Phrase</th><th scope="col">Assistant</th><th scope="col">Résultat</th><th scope="col">Éléments</th></tr></thead>
          <tbody>
            <tr v-for="p in data.proposals" :key="p.id">
              <td class="small nowrap">{{ dateTime(p.created_at) }}</td>
              <td class="small">{{ p.sentence }}</td>
              <td>{{ p.adapter }} <span v-if="p.simulated" class="badge warn">Simulé</span></td>
              <td>
                <span class="badge" :class="p.outcome === 'ok' ? 'ok' : p.outcome === 'rejected' ? 'bad' : 'neutral'">{{ OUTCOME[p.outcome] }}</span>
                <span v-if="p.code" class="mono small"> {{ p.code }}</span>
              </td>
              <td>{{ p.elements.length }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; padding: 0.85rem 0; border-top: 1px solid var(--border); }
.question.wide { grid-template-columns: minmax(0, 1fr); }
.question.wide .q-help { order: -1; }
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-main { min-width: 0; overflow-x: auto; }
.q-help { background: var(--surface-2); border-radius: var(--radius); padding: 0.6rem 0.8rem; align-self: start; }
.q-help p { margin: 0 0 0.4rem; }
textarea { width: 100%; }
.quote { font-style: italic; color: var(--text-muted); }
.questions { list-style: none; padding: 0; margin: 0 0 0.75rem; display: grid; gap: 0.35rem; }
.fields { display: flex; flex-wrap: wrap; gap: 0.4rem 0.75rem; }
.field { display: inline-flex; flex-direction: column; gap: 0.2rem; font-size: 0.9em; }
.field input[type='text'], .field select { min-width: 8rem; }
.field.check, .check { flex-direction: row; align-items: center; gap: 0.3rem; }
.deps { border: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 0.2rem 0.6rem; }
.deps legend { font-size: 0.9em; padding: 0; }
tr.dropped > * { background: var(--surface-2); }
.add-row { margin-top: 0.5rem; display: flex; gap: 0.5rem; }
.add-row select { width: auto; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
td { overflow-wrap: anywhere; }
td button { white-space: nowrap; }
thead th { white-space: nowrap; }
.nowrap { white-space: nowrap; }
.table-scroll { overflow-x: auto; }
@media (max-width: 760px) {
  .question { grid-template-columns: minmax(0, 1fr); }
  .card { overflow-x: auto; }
  table { min-width: 34rem; }
  td { overflow-wrap: normal; }
}
</style>
