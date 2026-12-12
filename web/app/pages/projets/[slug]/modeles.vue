<script setup lang="ts">
// Modèles de projets prêts à l'emploi (ADR-0023, vague 2, évolution 2). Un modèle préremplit le plan
// d'assemblage, la fiche et l'application ; il ne crée rien. La personne choisit, ajuste le nom et
// l'environnement (la production se confirme), relit, puis relit encore le plan prérempli avant de le publier.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const preview = ref<any | null>(null)
const form = reactive<{ blueprint: string; name: string; title: string; environment: string; confirm_production: boolean; skip: string[] }>({
  blueprint: '', name: '', title: '', environment: '', confirm_production: false, skip: [],
})

const steps = [
  { id: 'modele', title: 'Modèle' },
  { id: 'ajuster', title: 'Ajuster' },
  { id: 'verifier', title: 'Vérifier' },
]
const stepId = computed(() => steps[step.value]!.id)
const chosen = computed(() => data.value?.blueprints.find((b: any) => b.slug === form.blueprint) || null)
const envOf = (s: string) => data.value?.environments.find((e: any) => e.slug === s)
const isProd = computed(() => !!envOf(form.environment)?.is_production)
const LABELS: Record<string, Record<string, string>> = {
  app_kind: { web: 'Application web', api: 'API', worker: 'Tâche de fond', batch: 'Traitement planifié', static: 'Site statique' },
  exposure: { internal: 'Interne', partner: 'Partenaires', public: 'Internet', none: 'Aucune route' },
  criticality: { low: 'Faible', medium: 'Moyenne', high: 'Élevée' },
  backup: { none: 'Aucune', daily: 'Quotidienne', hourly: 'Toutes les heures' },
  maintenance_window: { business_hours: 'Heures ouvrées', night: 'La nuit', weekend: 'Le week-end', any: 'À tout moment' },
  size: { small: 'Petite', medium: 'Moyenne', large: 'Grande' },
}
const FIELDS: Record<string, string> = {
  app_kind: 'Type', exposure: 'Exposition', personal_data: 'Données personnelles', criticality: 'Criticité', backup: 'Sauvegarde',
  maintenance_window: 'Fenêtre d’intervention', dependencies: 'Dépendances', container_port: 'Port d’écoute', health_path: 'Chemin de santé', size: 'Taille',
  environment: 'Environnement', name: 'Nom court', title: 'Nom affiché', app: 'Application', repository: 'Dépôt', subject: 'Compte',
  quantity: 'Nombre', summary: 'Résumé',
}
function show(key: string, v: any): string {
  if (typeof v === 'boolean') return v ? 'Oui' : 'Non'
  if (Array.isArray(v)) return v.length ? v.join(', ') : 'Aucune'
  if (key === 'environment') return envOf(v)?.name || String(v)
  return LABELS[key]?.[v] || String(v)
}
const kinds = computed<{ kind: string; kind_label: string }[]>(() => {
  const seen = new Set<string>()
  return (chosen.value?.elements || []).filter((e: any) => !seen.has(e.kind) && seen.add(e.kind))
})

async function load() {
  data.value = await api.get(`/projects/${slug.value}/blueprints`)
  if (!form.environment) form.environment = data.value.environments.find((e: any) => !e.is_production)?.slug || ''
}
const draft = useDraft({
  wizard: 'blueprint',
  project: () => slug.value,
  step,
  snapshot: () => JSON.parse(JSON.stringify(form)),
  restore: (d, st) => {
    Object.assign(form, d)
    step.value = Math.min(st, 1)
  },
  title: () => (chosen.value ? `Modèle « ${chosen.value.title} »` : 'Modèle de projet'),
  enabled: () => !!data.value?.can_edit,
})
onMounted(async () => {
  try {
    await load()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function pick(b: any) {
  form.blueprint = b.slug
  form.skip = []
  if (!form.name) form.name = slug.value
  if (!form.title) form.title = data.value?.project?.name || ''
  step.value = 1
}
function body() {
  return {
    blueprint: form.blueprint, name: form.name.trim(), title: form.title.trim() || undefined, environment: form.environment,
    ...(isProd.value ? { confirm_production: form.confirm_production } : {}), skip: form.skip,
  }
}
async function next() {
  error.value = null
  if (stepId.value === 'modele') {
    if (!form.blueprint) error.value = 'Choisissez un modèle.'
    else step.value = 1
    return
  }
  busy.value = true
  try {
    preview.value = await api.post(`/projects/${slug.value}/blueprints/preview`, body())
    step.value = 2
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function useIt() {
  busy.value = true
  error.value = null
  try {
    const out = await api.post(`/projects/${slug.value}/blueprints/use`, body())
    await draft.clear()
    putPrefill('assembly', slug.value, {
      from: `le modèle « ${out.blueprint.title} »`,
      values: { sentence: out.plan.sentence, elements: out.plan.elements },
    })
    await navigateTo(`/projets/${slug.value}/assemblage`)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
const coachValues = computed(() => {
  const v: Record<string, any> = {}
  if (form.name) v.name = form.name
  if (form.title) v.title = form.title
  if (form.environment && (!isProd.value || form.confirm_production)) v.environment = form.environment
  return v
})
function applyCoach(field: string, value: any) {
  if (field === 'name') form.name = value
  else if (field === 'title') form.title = value
  else if (field === 'environment') form.environment = value
}
function toggleSkip(kind: string, keep: boolean) {
  form.skip = keep ? form.skip.filter(k => k !== kind) : [...new Set([...form.skip, kind])]
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Modèles de projets
        </div>
        <h1>Partir d’un modèle</h1>
        <p class="small muted">
          Un modèle préremplit la fiche, le plan d’assemblage et l’application d’un cas courant. Il ne contient que du
          besoin : Rackloom choisit ensuite la technique. Rien n’est créé tant que vous ne publiez pas chaque étape.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="bp-error">{{ error }}</div>
    <DraftBanner :draft="draft" :steps="steps" />

    <section v-if="data" class="card" aria-labelledby="bp-wiz-title" data-testid="bp-wizard">
      <h2 id="bp-wiz-title">Assistant du modèle</h2>
      <p v-if="!data.can_edit" class="banner info">Lecture seule : les opérateurs et le référent du projet utilisent un modèle.</p>
      <WizardSteps :steps="steps" :current="step" label="Étapes du modèle" @go="i => { if (i < step) step = i }" />

      <div v-if="stepId === 'modele'" class="question wide" data-testid="bp-step-modele">
        <div class="q-main">
          <ul class="bp-list" aria-label="Modèles disponibles">
            <li v-for="b in data.blueprints" :key="b.slug" class="bp-item" :class="{ selected: form.blueprint === b.slug }" :data-testid="`bp-${b.slug}`">
              <div class="bp-head">
                <h3>{{ b.title }}</h3>
                <span class="small muted mono">{{ b.slug }}@{{ b.version }}</span>
              </div>
              <p class="small">{{ b.summary }}</p>
              <p v-if="b.audience" class="small muted">{{ b.audience }}</p>
              <p class="bp-kinds">
                <span v-for="e in b.elements" :key="e.kind" class="badge neutral">{{ e.kind_label }}</span>
              </p>
              <button type="button" :class="{ primary: form.blueprint !== b.slug }" :disabled="!data.can_edit" :data-testid="`bp-pick-${b.slug}`" @click="pick(b)">
                {{ form.blueprint === b.slug ? 'Choisi' : 'Choisir ce modèle' }}
              </button>
            </li>
          </ul>
        </div>
        <StepCoach wizard="blueprint" step="modele" title="Modèle" :project="slug" :values="{}" :readonly="!data.can_edit" />
      </div>

      <div v-else-if="stepId === 'ajuster'" class="question" data-testid="bp-step-ajuster">
        <div class="q-main">
          <p class="small muted">Modèle « {{ chosen?.title }} ». Le nom court sert à l’application, au dépôt et à la confiance CI.</p>
          <label for="bp-name" class="q-label">Nom court <span class="small muted">(requis)</span></label>
          <input id="bp-name" v-model="form.name" type="text" maxlength="31" placeholder="agenda" data-testid="bp-name">
          <FieldCheck kind="app_name" :value="form.name" testid="live-bp-name" @fix="v => (form.name = v)" />
          <label for="bp-title" class="q-label">Nom affiché</label>
          <input id="bp-title" v-model="form.title" type="text" maxlength="80" data-testid="bp-title">
          <label for="bp-env" class="q-label">Environnement de départ</label>
          <select id="bp-env" v-model="form.environment" data-testid="bp-env">
            <option v-for="e in data.environments" :key="e.slug" :value="e.slug">{{ e.name }}{{ e.is_production ? ' (production)' : '' }}</option>
          </select>
          <label v-if="isProd" class="check prod-confirm">
            <input v-model="form.confirm_production" type="checkbox" data-testid="bp-confirm-prod">
            Je demande explicitement la production pour ce modèle.
          </label>
          <fieldset class="checks">
            <legend class="q-label">Éléments à préremplir</legend>
            <label v-for="k in kinds" :key="k.kind" class="check">
              <input type="checkbox" :checked="!form.skip.includes(k.kind)" :data-testid="`bp-keep-${k.kind}`" @change="toggleSkip(k.kind, ($event.target as HTMLInputElement).checked)">
              {{ k.kind_label }}
            </label>
          </fieldset>
        </div>
        <StepCoach
          wizard="blueprint" step="ajuster" title="Ajuster" :project="slug" :values="coachValues"
          :readonly="!data.can_edit" @apply="applyCoach"
        />
      </div>

      <div v-else class="question wide" data-testid="bp-step-verifier">
        <div v-if="preview" class="q-main">
          <div class="banner info" data-testid="bp-snapshot">
            <template v-if="preview.snapshot">Plan en vigueur : version {{ preview.snapshot.version }}. Le modèle préremplit un nouveau plan, comparé à celui-ci avant publication.</template>
            <template v-else>Aucun plan publié : le modèle préremplit le premier.</template>
          </div>
          <h3>Plan prérempli</h3>
          <div class="table-scroll">
            <table data-testid="bp-plan">
              <thead><tr><th scope="col">N°</th><th scope="col">Élément</th><th scope="col">Besoin</th><th scope="col">Pourquoi</th></tr></thead>
              <tbody>
                <tr v-for="e in preview.plan.elements" :key="e.id">
                  <td class="mono">{{ e.id }}</td>
                  <th scope="row">{{ data.blueprints.find((b: any) => b.slug === form.blueprint)?.elements.find((x: any) => x.kind === e.kind)?.kind_label || e.kind }}</th>
                  <td class="small">{{ Object.entries(e.need).filter(([k]) => k !== 'confirm_production').map(([k, v]) => `${FIELDS[k] || k} : ${show(k, v)}`).join(' · ') }}</td>
                  <td class="small muted">{{ e.why || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="bp-grid">
            <div>
              <h3>Fiche préremplie</h3>
              <table data-testid="bp-context">
                <tbody>
                  <tr v-for="(v, k) in preview.context" :key="k"><th scope="row">{{ FIELDS[k] || k }}</th><td>{{ show(String(k), v) }}</td></tr>
                </tbody>
              </table>
            </div>
            <div>
              <h3>Application préremplie</h3>
              <table data-testid="bp-app">
                <tbody>
                  <tr v-for="(v, k) in preview.app" :key="k"><th scope="row">{{ FIELDS[k] || k }}</th><td>{{ show(String(k), v) }}</td></tr>
                </tbody>
              </table>
              <p class="small muted">L’image, épinglée par empreinte, reste à indiquer dans l’assistant de l’application.</p>
            </div>
          </div>
          <template v-if="preview.blueprint.questions.length">
            <h3>Ce qui restera à décider</h3>
            <ul class="small" data-testid="bp-questions"><li v-for="q in preview.blueprint.questions" :key="q">{{ q }}</li></ul>
          </template>
          <h3>Comparaison avec le plan en vigueur</h3>
          <CompareTable :rows="preview.compare" testid="bp-compare" />
        </div>
        <StepCoach wizard="blueprint" step="verifier" title="Vérifier" :project="slug" :values="{}" class="step-coach-wide" :readonly="!data.can_edit" />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button v-if="stepId !== 'verifier'" type="button" class="primary" :disabled="busy || !data.can_edit" data-testid="bp-next" @click="next">
          {{ stepId === 'ajuster' ? 'Voir ce qui sera prérempli' : 'Suivant' }}
        </button>
        <button v-else type="button" class="primary" :disabled="busy || !preview" data-testid="bp-use" @click="useIt">Utiliser ce modèle et relire le plan</button>
      </div>
    </section>

    <section v-if="data?.uses?.length" class="card" aria-labelledby="bp-uses-title" data-testid="bp-uses">
      <h2 id="bp-uses-title">Modèles utilisés dans ce projet</h2>
      <div class="table-scroll">
        <table class="uses">
          <thead><tr><th scope="col">Date</th><th scope="col">Modèle</th><th scope="col">Nom court</th><th scope="col">Environnement</th><th scope="col">Par</th></tr></thead>
          <tbody>
            <tr v-for="u in data.uses" :key="u.id">
              <td>{{ dateTime(u.at) }}</td><td>{{ u.blueprint.title }} <span class="small muted mono">@{{ u.blueprint.version }}</span></td>
              <td class="mono">{{ u.name }}</td><td>{{ u.environment }}</td><td>{{ u.by || '—' }}</td>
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
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-main { min-width: 0; overflow-x: auto; }
.checks { border: none; padding: 0; margin: 0.6rem 0 0; display: flex; flex-wrap: wrap; gap: 0.2rem 0.75rem; }
.check { display: inline-flex; align-items: center; gap: 0.35rem; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
td { overflow-wrap: anywhere; }
thead th { white-space: nowrap; }
@media (max-width: 760px) {
  .question { grid-template-columns: minmax(0, 1fr); }
}
.bp-list { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); gap: 0.75rem; }
.bp-item { border: 1px solid var(--border); border-radius: var(--radius); padding: 0.85rem; display: flex; flex-direction: column; gap: 0.4rem; background: var(--surface-2); }
.bp-item.selected { border-color: var(--primary); box-shadow: 0 0 0 1px var(--primary) inset; }
.bp-item h3 { margin: 0; font-size: 1em; }
.bp-item p { margin: 0; }
.bp-item button { align-self: flex-start; margin-top: auto; }
.bp-head { display: flex; justify-content: space-between; gap: 0.5rem; align-items: baseline; flex-wrap: wrap; }
.bp-kinds { display: flex; flex-wrap: wrap; gap: 0.3rem; }
.bp-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 1rem; margin-top: 1rem; }
.prod-confirm { margin-top: 0.5rem; }
.table-scroll { overflow-x: auto; }
.uses td, .uses th { white-space: nowrap; }
</style>
