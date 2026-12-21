<script setup lang="ts">
// T11 : créer un projet et ses environnements depuis l'application. L'administrateur de plateforme
// déclare le nom, le code court, le référent et les environnements (nature, production ou non) ;
// Rackloom en déduit les identifiants et la politique initiale. Chaque publication est une version :
// instantané de l'état précédent, comparaison, motif, preuve d'identité récente, audit. Le brouillon
// n'a aucune valeur : l'abandonner ne crée rien. L'administrateur voit ici la déclaration de chaque
// projet ; son contenu ne s'ouvre qu'avec un rôle sur le projet. Le serveur revalide tout.
const api = useApi()
const { guarded } = useStepUp()

type Env = { slug?: string; name: string; kind: string; production: boolean; existing?: boolean; named?: boolean }
type Form = { slug: string | null; name: string; code: string; referent: string; environments: Env[]; reason: string; expected: number }

const data = ref<any | null>(null)
const users = ref<any[]>([])
const error = ref<string | null>(null)
const errorField = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const editing = ref<Form | null>(null)
const preview = ref<any | null>(null)
const history = ref<any | null>(null)
const step = ref(0)

const steps = [
  { id: 'identite', title: 'Le projet' },
  { id: 'environnements', title: 'Environnements' },
  { id: 'verifier', title: 'Vérifier et publier' },
]
const KIND_ORDER = ['dev', 'test', 'preprod', 'prod']
const kinds = computed<Record<string, string>>(() => data.value?.kinds || {})
const activeUsers = computed(() => users.value.filter(u => u.status === 'active'))
const isNew = computed(() => !!editing.value && !editing.value.slug)
// Tant que la personne n'a pas saisi le code court elle-même, il suit le nom (proposition, toujours modifiable).
const codeTouched = ref(false)
function onName() {
  if (editing.value && isNew.value && !codeTouched.value) editing.value.code = suggestProjectCode(editing.value.name)
}
function onCode() {
  if (editing.value) codeTouched.value = editing.value.code.trim() !== ''
}

const draft = useDraft({
  wizard: 'projet',
  key: () => 'nouveau',
  step,
  enabled: () => !editing.value || isNew.value,
  snapshot: () => (editing.value && isNew.value ? { form: JSON.parse(JSON.stringify(editing.value)) } : {}),
  restore: (d, st) => {
    if (!d.form) return
    editing.value = { ...d.form, slug: null, expected: 0, reason: d.form.reason || '' }
    codeTouched.value = !!d.form.code
    step.value = Math.min(st, 1)
    preview.value = null
  },
  title: () => editing.value?.name || 'Nouveau projet',
})

async function load() {
  const [reg, us] = await Promise.all([api.get('/admin/projects'), api.get('/users')])
  data.value = reg
  users.value = us
}

onMounted(async () => {
  try {
    await load()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function startNew() {
  editing.value = { slug: null, name: '', code: '', referent: '', environments: [{ name: 'Développement', kind: 'dev', production: false }], reason: '', expected: 0 }
  codeTouched.value = false
  step.value = 0
  preview.value = null
  history.value = null
  notice.value = null
  error.value = null
}

function startEdit(p: any) {
  editing.value = {
    slug: p.slug,
    name: p.name,
    code: p.code,
    referent: p.referent?.id || '',
    environments: p.environments.map((e: any) => ({ slug: e.slug, name: e.name, kind: e.kind, production: e.production, existing: true })),
    reason: '',
    expected: p.version,
  }
  step.value = 0
  preview.value = null
  history.value = null
  notice.value = null
  error.value = null
}

async function cancel() {
  const wasNew = isNew.value
  editing.value = null
  preview.value = null
  if (wasNew) await draft.clear()
}

function addEnv() {
  editing.value?.environments.push({ name: kinds.value.test || 'Test', kind: 'test', production: false })
}
function removeEnv(i: number) {
  editing.value?.environments.splice(i, 1)
}
function kindChanged(e: Env) {
  if (e.existing) return
  e.production = e.kind === 'prod'
  if (!e.named || !e.name.trim()) {
    e.name = kinds.value[e.kind] || e.kind
    e.named = false
  }
}

function declaration() {
  const f = editing.value!
  return {
    name: f.name,
    code: f.code.trim().toLowerCase(),
    referent: f.referent,
    environments: f.environments.map(e => ({ ...(e.slug ? { slug: e.slug } : {}), name: e.name, kind: e.kind, production: e.production })),
  }
}

function stepOf(field: string | null): number {
  return field && field.startsWith('/declaration/environments') ? 1 : 0
}

async function next() {
  error.value = null
  errorField.value = null
  if (step.value === 0) {
    step.value = 1
    return
  }
  busy.value = true
  try {
    preview.value = await api.post('/admin/projects/preview', { declaration: declaration(), ...(editing.value?.slug ? { project: editing.value.slug } : {}) })
    step.value = 2
  } catch (e: any) {
    error.value = errorText(e)
    errorField.value = e?.field || null
    step.value = stepOf(errorField.value)
  } finally {
    busy.value = false
  }
}

async function publish() {
  if (!editing.value || !preview.value) return
  busy.value = true
  error.value = null
  const f = editing.value
  try {
    const body = { declaration: declaration(), reason: f.reason, expected_version: preview.value.snapshot?.version ?? 0 }
    const row: any = f.slug
      ? await guarded('modifier un projet', () => api.post(`/admin/projects/${f.slug}/versions`, body))
      : await guarded('créer un projet', () => api.post('/admin/projects', body))
    notice.value = f.slug
      ? `Projet ${row.name} : version ${row.version} publiée.`
      : `Projet ${row.name} créé (version 1). Attribuez maintenant les rôles de l’équipe ; les ressources autorisées de chaque environnement se choisissent ensuite.`
    if (!f.slug) await draft.clear()
    editing.value = null
    preview.value = null
    await load()
  } catch (e: any) {
    error.value = errorText(e)
    errorField.value = e?.field || null
    if (e?.code === 'stale_snapshot') {
      preview.value = null
      step.value = 1
    }
  } finally {
    busy.value = false
  }
}

const closing = ref<{ slug: string; name: string; reason: string } | null>(null)
const closePreview = ref<any | null>(null)
const STATE_TONE: Record<string, string> = { preparation: 'warn', active: 'ok', closed: 'neutral' }

async function startClose(p: any) {
  error.value = null
  notice.value = null
  history.value = null
  try {
    closePreview.value = await api.post(`/admin/projects/${p.slug}/close/preview`, {})
    closing.value = { slug: p.slug, name: p.name, reason: '' }
  } catch (e) {
    error.value = errorText(e)
  }
}

async function confirmClose() {
  if (!closing.value || !closePreview.value) return
  busy.value = true
  error.value = null
  const c = closing.value
  try {
    await guarded('clore un projet', () => api.post(`/admin/projects/${c.slug}/close`, { reason: c.reason, expected_version: closePreview.value.snapshot.version }))
    notice.value = `Projet ${c.name} clos : il reste consultable et n’accepte plus de nouvelle demande.`
    closing.value = null
    closePreview.value = null
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

// T13 : ressources autorisées d'un environnement, cochées dans l'inventaire relevé.
const res = ref<{ project: any; env: string; data: any | null; selection: Record<string, string[]>; step: number; reason: string } | null>(null)
const resPreview = ref<any | null>(null)
const resSteps = [
  { id: 'choisir', title: 'Choisir dans l’inventaire' },
  { id: 'verifier', title: 'Vérifier et publier' },
]

async function openResources(p: any, env?: string) {
  error.value = null
  notice.value = null
  history.value = null
  const slug = env || p.environments[0]?.slug
  if (!slug) return
  try {
    const data = await api.get(`/admin/projects/${p.slug}/environments/${slug}/resources`)
    res.value = { project: p, env: slug, data, selection: JSON.parse(JSON.stringify(data.selection)), step: 0, reason: '' }
    resPreview.value = null
  } catch (e) {
    error.value = errorText(e)
  }
}

function resItems(kind: string): any[] {
  const d = res.value?.data
  if (!d) return []
  const known = kind === 'service_template' ? d.services : (d.inventory.items[kind] || [])
  const ids = new Set(known.map((i: any) => i.stable_id))
  const missing = (d.selection[kind] || []).filter((x: string) => !ids.has(x)).map((x: string) => ({ stable_id: x, name: '', summary: 'absent du dernier relevé', missing: true }))
  return [...known, ...missing]
}

function toggleRes(kind: string, id: string, on: boolean) {
  if (!res.value) return
  const list = new Set(res.value.selection[kind] || [])
  if (on) list.add(id)
  else list.delete(id)
  res.value.selection[kind] = [...list].sort()
}

async function compareResources() {
  if (!res.value) return
  busy.value = true
  error.value = null
  try {
    resPreview.value = await api.post(`/admin/projects/${res.value.project.slug}/environments/${res.value.env}/resources/preview`, { selection: res.value.selection })
    res.value.step = 1
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function publishResources() {
  if (!res.value || !resPreview.value) return
  busy.value = true
  error.value = null
  const r = res.value
  try {
    const data: any = await guarded('autoriser des ressources', () =>
      api.post(`/admin/projects/${r.project.slug}/environments/${r.env}/resources`, {
        selection: r.selection, reason: r.reason, expected_version: resPreview.value.snapshot.version,
      }))
    notice.value = `Ressources autorisées de ${r.project.name} · ${data.environment.name} : version ${data.version} publiée.`
    res.value = null
    resPreview.value = null
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot' && res.value) res.value.step = 0
  } finally {
    busy.value = false
  }
}

async function showHistory(p: any) {
  error.value = null
  try {
    history.value = await api.get(`/admin/projects/${p.slug}/versions`)
  } catch (e) {
    error.value = errorText(e)
  }
}

function referentName(id: string): string {
  return users.value.find(u => u.id === id)?.display_name || '—'
}
const prodEnvs = computed(() => (editing.value?.environments || []).filter(e => e.production))
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Projets</h1>
        <p class="small muted">
          Créez un projet et ses environnements, puis attribuez les rôles de l’équipe. Vous voyez ici la déclaration de
          chaque projet ; son contenu (demandes, services, machines) ne s’ouvre qu’avec un rôle sur le projet.
        </p>
      </div>
      <div class="actions">
        <button type="button" class="primary" :disabled="!!editing" data-testid="project-new" @click="startNew">Nouveau projet</button>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="projects-error">{{ error }}</div>
    <DraftBanner v-if="!editing" :draft="draft" :steps="steps" />
    <div v-if="notice" class="banner ok" role="status" data-testid="projects-notice">
      {{ notice }} <NuxtLink to="/admin/utilisateurs">Utilisateurs et rôles</NuxtLink>
    </div>

    <section v-if="editing" class="card" aria-labelledby="wiz-title" data-testid="project-wizard">
      <h2 id="wiz-title">{{ isNew ? 'Nouveau projet' : `Modifier le projet ${editing.name}` }}</h2>
      <WizardSteps :steps="steps" :current="step" label="Étapes du projet" @go="i => (step = i)" />

      <div v-if="step === 0" class="question">
        <div class="q-main form-grid">
          <label for="pj-name">Nom du projet</label>
          <input id="pj-name" v-model="editing.name" type="text" maxlength="80" :aria-invalid="errorField === '/declaration/name'" data-testid="project-name" @input="onName">
          <label for="pj-code">Code court</label>
          <input id="pj-code" v-model="editing.code" type="text" maxlength="6" class="mono" :disabled="!isNew" :aria-invalid="errorField === '/declaration/code'" aria-describedby="pj-code-help" data-testid="project-code" @input="onCode">
          <span id="pj-code-help" class="small muted">2 à 6 lettres minuscules. <template v-if="isNew && !codeTouched">Proposé d’après le nom ; vous pouvez le modifier. </template>Il ne change plus après la création.</span>
          <label for="pj-referent">Référent</label>
          <select id="pj-referent" v-model="editing.referent" :aria-invalid="errorField === '/declaration/referent'" aria-describedby="pj-referent-help" data-testid="project-referent">
            <option value="" disabled>Choisir une personne…</option>
            <option v-for="u in activeUsers" :key="u.id" :value="u.id">{{ u.display_name }} · {{ u.email }}</option>
          </select>
          <span id="pj-referent-help" class="small muted">Seuls les comptes actifs sont proposés. Le référent reçoit le rôle « Administrateur de projet ».</span>
        </div>
        <StepCoach
          wizard="projet" step="identite" title="Le projet"
          :help="[
            'Le nom est celui que liront les équipes ; le code court sert à reconnaître le projet partout.',
            'Le référent répond du projet. Il le voit dès sa création ; les autres rôles s’attribuent ensuite.',
          ]"
        />
      </div>

      <div v-else-if="step === 1" class="question">
        <div class="q-main">
          <p class="small muted">La production n’est jamais créée par défaut. Un environnement déclaré ne se retire plus ; sa nature et son statut de production non plus.</p>
          <div class="table-scroll">
            <table data-testid="project-envs">
              <thead>
                <tr><th scope="col">Nom</th><th scope="col">Nature</th><th scope="col">Production</th><th scope="col"><span class="sr-only">Actions</span></th></tr>
              </thead>
              <tbody>
                <tr v-for="(e, i) in editing.environments" :key="i" :data-testid="`project-env-${i}`">
                  <td>
                    <input v-model="e.name" type="text" maxlength="60" @input="e.named = e.name.trim() !== ''" :aria-label="`Nom de l’environnement ${i + 1}`" :aria-invalid="errorField?.startsWith(`/declaration/environments/${i}`)" :data-testid="`project-env-name-${i}`">
                  </td>
                  <td>
                    <select v-model="e.kind" :disabled="e.existing" :aria-label="`Nature de l’environnement ${i + 1}`" :data-testid="`project-env-kind-${i}`" @change="kindChanged(e)">
                      <option v-for="k in KIND_ORDER" :key="k" :value="k">{{ kinds[k] || k }}</option>
                    </select>
                  </td>
                  <td>
                    <label class="inline">
                      <input v-model="e.production" type="checkbox" :disabled="e.existing || e.kind === 'prod'" :data-testid="`project-env-prod-${i}`">
                      Environnement de production
                    </label>
                  </td>
                  <td>
                    <button v-if="!e.existing" type="button" class="small-btn" :aria-label="`Retirer l’environnement ${i + 1}`" @click="removeEnv(i)">Retirer</button>
                    <span v-else class="small muted">Déclaré</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <button type="button" class="small-btn" :disabled="editing.environments.length >= 8" data-testid="project-env-add" @click="addEnv">Ajouter un environnement</button>
          <div v-if="prodEnvs.length" class="banner warn" role="status" data-testid="project-prod-note">
            Production déclarée ({{ prodEnvs.map(e => e.name || 'sans nom').join(', ') }}) : chaque demande devra la viser explicitement
            et sera approuvée par une personne autre que le demandeur. Attribuez le rôle Approbateur à au moins une autre personne.
          </div>
        </div>
        <StepCoach
          wizard="projet" step="environnements" title="Environnements"
          :help="[
            'Déclarez seulement les environnements utiles aujourd’hui ; un autre s’ajoute plus tard par une nouvelle version.',
            'Les ressources autorisées (réseaux, stockage…) se choisissent ensuite, à partir de l’inventaire collecté.',
          ]"
        />
      </div>

      <div v-else-if="preview" data-testid="project-review">
        <div class="banner info" data-testid="project-snapshot">
          <template v-if="preview.snapshot">
            Instantané avant modification : version {{ preview.snapshot.version }}<template v-if="preview.snapshot.created_at"> du {{ dateTime(preview.snapshot.created_at) }}</template>
            <template v-else> (déclaration faite hors de l’application)</template>,
            empreinte <span class="mono">{{ preview.snapshot.digest.slice(0, 12) }}</span>.
          </template>
          <template v-else>Nouveau projet : aucun instantané antérieur. Rien n’est créé avant la publication.</template>
        </div>
        <CompareTable :rows="preview.rows" testid="project-compare" />
        <ul class="small recap" data-testid="project-recap">
          <li v-if="preview.referent_role">{{ preview.referent_role }}</li>
          <li v-if="preview.production.length">Production : {{ preview.production.join(', ') }} — approbateur distinct du demandeur obligatoire.</li>
          <li v-else>Aucun environnement de production.</li>
          <li>Ressources autorisées : à choisir ensuite pour chaque environnement ; tant qu’aucune n’est choisie, aucune demande ne peut être résolue.</li>
        </ul>
        <label for="pj-reason" class="q-label">Motif</label>
        <input id="pj-reason" v-model="editing.reason" type="text" maxlength="500" data-testid="project-reason">
        <StepCoach
          wizard="projet" step="verifier" title="Vérifier et publier" :values="{ reason: editing.reason }" class="step-coach-wide"
          @apply="(f: string, v: any) => { if (f === 'reason' && editing) editing.reason = v }"
        />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus v-if="isNew" :draft="draft" />
        <button type="button" :disabled="busy" data-testid="project-back" @click="step === 0 ? cancel() : (step -= 1)">{{ step === 0 ? 'Annuler' : 'Précédent' }}</button>
        <button v-if="step < 2" type="button" class="primary" :disabled="busy" data-testid="project-next" @click="next">
          {{ step === 1 ? 'Comparer avec l’instantané' : 'Suivant' }}
        </button>
        <button v-else type="button" class="primary" :disabled="busy || !editing.reason.trim() || !preview?.changed" data-testid="project-publish" @click="publish">
          {{ isNew ? 'Créer le projet' : 'Publier la version' }}
        </button>
      </div>
    </section>

    <section class="card" aria-labelledby="list-title" data-testid="projects-list">
      <h2 id="list-title">Projets déclarés</h2>
      <p v-if="data && !data.projects.length" class="empty" data-testid="projects-empty">
        Aucun projet n’existe encore. Créez-en un pour que les équipes puissent demander des services.
      </p>
      <div v-else-if="data" class="table-scroll">
        <table>
          <thead>
            <tr><th scope="col">Projet</th><th scope="col">Code</th><th scope="col">État</th><th scope="col">Référent</th><th scope="col">Environnements</th><th scope="col">Version</th><th scope="col"><span class="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="p in data.projects" :key="p.id" :data-testid="`project-row-${p.slug}`">
              <th scope="row">
                <NuxtLink v-if="p.can_open" :to="`/projets/${p.slug}`">{{ p.name }}</NuxtLink>
                <template v-else>{{ p.name }}</template>
              </th>
              <td class="mono">{{ p.code }}</td>
              <td><span class="badge" :class="STATE_TONE[p.state.code] || 'neutral'" :title="p.state.detail" :data-testid="`project-state-${p.slug}`">{{ p.state.label }}</span></td>
              <td>{{ p.referent?.name || '—' }}</td>
              <td>
                <span v-for="e in p.environments" :key="e.slug" class="env-chip">
                  {{ e.name }} <span class="small muted">({{ e.kind_label }})</span>
                  <span v-if="e.production" class="badge warn">Production</span>
                </span>
              </td>
              <td class="small">{{ p.version ? `v${p.version}` : 'Hors application' }}</td>
              <td class="row-actions">
                <button v-if="p.state.code !== 'closed'" type="button" class="small-btn" :disabled="!!editing" :data-testid="`project-edit-${p.slug}`" @click="startEdit(p)">Modifier</button>
                <button type="button" class="small-btn" :disabled="!!editing" :data-testid="`project-resources-${p.slug}`" @click="openResources(p)">Ressources</button>
                <button v-if="p.state.code !== 'closed'" type="button" class="small-btn" :disabled="!!editing" :data-testid="`project-close-${p.slug}`" @click="startClose(p)">Clore</button>
                <button type="button" class="small-btn" :data-testid="`project-history-${p.slug}`" @click="showHistory(p)">Historique</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="data?.projects.some((p: any) => !p.can_open)" class="small muted">
        Un nom sans lien : vous n’avez pas de rôle sur ce projet, son contenu ne vous est pas lisible.
      </p>
    </section>

    <section v-if="res && res.data" class="card" aria-labelledby="res-title" data-testid="project-resources">
      <div class="field-head">
        <h2 id="res-title">Ressources autorisées · {{ res.project.name }}</h2>
        <button type="button" class="small-btn" @click="res = null; resPreview = null">Fermer</button>
      </div>
      <label for="res-env" class="q-label">Environnement</label>
      <select id="res-env" :value="res.env" :disabled="res.step > 0" data-testid="resources-env" @change="openResources(res.project, ($event.target as HTMLSelectElement).value)">
        <option v-for="e in res.project.environments" :key="e.slug" :value="e.slug">{{ e.name }}{{ e.production ? ' (production)' : '' }}</option>
      </select>
      <p class="small muted">
        Ce que les demandes de cet environnement pourront utiliser. Vous cochez des éléments relevés par Rackloom ; vous ne saisissez aucune valeur.
        Retirer une ressource ne supprime rien sur la plateforme.
        <template v-if="res.data.version"> Version en vigueur : v{{ res.data.version }}.</template>
        <template v-else> Aucune version publiée depuis l’application.</template>
      </p>
      <div v-if="res.data.project.closed" class="banner info" role="status">Projet clos : ses ressources autorisées ne se modifient plus.</div>
      <WizardSteps :steps="resSteps" :current="res.step" label="Étapes des ressources" @go="i => { if (res) res.step = i }" />

      <div v-if="res.step === 0" class="question">
        <div class="q-main">
          <div v-if="res.data.inventory.status === 'required'" class="banner warn" role="status" data-testid="resources-inventory-required">
            <strong>Inventaire requis.</strong> {{ res.data.inventory.detail }}.
            <NuxtLink to="/admin/vcenter">Ouvrir vCenter</NuxtLink>
            Le projet et ses environnements existent déjà ; seuls les services du catalogue peuvent être autorisés en attendant.
          </div>
          <p v-else class="small" data-testid="resources-inventory">
            <span class="badge" :class="res.data.inventory.simulated ? 'warn' : 'ok'">{{ res.data.inventory.label }}</span>
            relevé du {{ dateTime(res.data.inventory.observed_at) }}
            <span v-if="res.data.inventory.stale" class="badge bad">Relevé ancien</span>
            — {{ res.data.inventory.detail }}.
          </p>
          <fieldset v-for="(label, kind) in res.data.kinds" :key="kind" class="res-kind" :data-testid="`resources-kind-${kind}`">
            <legend>{{ label }} <span class="small muted">({{ (res.selection[kind] || []).length }} autorisé(s))</span></legend>
            <p v-if="kind !== 'service_template' && res.data.inventory.status === 'required'" class="small muted">Inventaire requis.</p>
            <p v-else-if="!resItems(String(kind)).length" class="small muted">Aucun élément de ce type dans le relevé.</p>
            <label v-for="i in resItems(String(kind))" :key="i.stable_id" class="res-item">
              <input
                type="checkbox" :checked="(res.selection[kind] || []).includes(i.stable_id)" :disabled="res.data.project.closed"
                :data-testid="`resource-${kind}-${i.stable_id}`"
                @change="toggleRes(String(kind), i.stable_id, ($event.target as HTMLInputElement).checked)"
              >
              <span>{{ i.name || i.stable_id }}</span>
              <span class="mono small muted">{{ i.stable_id }}</span>
              <span v-if="i.summary" class="small" :class="i.missing ? 'bad-text' : 'muted'">{{ i.summary }}</span>
            </label>
          </fieldset>
        </div>
        <StepCoach
          wizard="ressources" step="choisir" title="Choisir dans l’inventaire"
          :help="[
            'Une demande se résout avec au moins un service, un modèle de machine, une grappe, un stockage, un réseau et un dossier autorisés.',
            'Seuls les éléments du dernier relevé réussi peuvent être ajoutés ; un relevé simulé ne décrit pas une plateforme réelle.',
          ]"
        />
      </div>
      <div v-else-if="resPreview" data-testid="resources-review">
        <div class="banner info" data-testid="resources-snapshot">
          Instantané avant modification : version {{ resPreview.snapshot.version }}<template v-if="resPreview.snapshot.created_at"> du {{ dateTime(resPreview.snapshot.created_at) }}</template>,
          empreinte <span class="mono">{{ resPreview.snapshot.digest.slice(0, 12) }}</span>.
        </div>
        <CompareTable :rows="resPreview.rows" only-changed testid="resources-compare" />
        <div v-if="resPreview.missing.length" class="banner warn" role="status" data-testid="resources-missing">
          Sans {{ resPreview.missing.join(', ').toLowerCase() }}, aucune demande de cet environnement ne pourra être résolue.
        </div>
        <div v-if="resPreview.production" class="banner warn" role="status">Environnement de production : chaque demande y reste approuvée par une personne autre que le demandeur.</div>
        <label for="res-reason" class="q-label">Motif</label>
        <input id="res-reason" v-model="res.reason" type="text" maxlength="500" data-testid="resources-reason">
        <StepCoach
          wizard="ressources" step="verifier" title="Vérifier et publier" :values="{ reason: res.reason }" class="step-coach-wide"
          @apply="(f: string, v: any) => { if (f === 'reason' && res) res.reason = v }"
        />
      </div>
      <div class="actions wizard-actions">
        <button v-if="res.step > 0" type="button" :disabled="busy" @click="res.step = 0">Précédent</button>
        <button v-if="res.step === 0" type="button" class="primary" :disabled="busy || res.data.project.closed" data-testid="resources-next" @click="compareResources">Comparer avec l’instantané</button>
        <button v-else type="button" class="primary" :disabled="busy || !res.reason.trim() || !resPreview?.changed" data-testid="resources-publish" @click="publishResources">Publier</button>
      </div>
    </section>

    <section v-if="closing && closePreview" class="card" aria-labelledby="close-title" data-testid="project-close-panel">
      <h2 id="close-title">Clore le projet {{ closing.name }}</h2>
      <div class="banner info" data-testid="project-close-snapshot">
        Instantané avant modification : version {{ closePreview.snapshot.version }}<template v-if="closePreview.snapshot.created_at"> du {{ dateTime(closePreview.snapshot.created_at) }}</template>,
        empreinte <span class="mono">{{ closePreview.snapshot.digest.slice(0, 12) }}</span>.
      </div>
      <CompareTable :rows="closePreview.rows" testid="project-close-compare" />
      <ul class="small recap">
        <li v-for="(e, i) in closePreview.effects" :key="i">{{ e }}</li>
      </ul>
      <div v-if="closePreview.blocker" class="banner warn" role="status" data-testid="project-close-blocker">
        Clôture impossible : {{ closePreview.blocker }}.
      </div>
      <template v-else>
        <label for="pj-close-reason" class="q-label">Motif</label>
        <input id="pj-close-reason" v-model="closing.reason" type="text" maxlength="500" data-testid="project-close-reason">
      </template>
      <div class="actions wizard-actions">
        <button type="button" :disabled="busy" @click="closing = null; closePreview = null">Annuler</button>
        <button type="button" class="primary" :disabled="busy || !!closePreview.blocker || !closing.reason.trim()" data-testid="project-close-confirm" @click="confirmClose">Clore le projet</button>
      </div>
    </section>

    <section v-if="history" class="card" aria-labelledby="hist-title" data-testid="project-history">
      <div class="field-head">
        <h2 id="hist-title">Historique de {{ history.project.name }}</h2>
        <button type="button" class="small-btn" @click="history = null">Fermer</button>
      </div>
      <p v-if="!history.versions.length" class="empty">
        Aucune version : ce projet a été déclaré hors de l’application. Sa première modification ici créera la version 1.
      </p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">Version</th><th scope="col">Date</th><th scope="col">Auteur</th><th scope="col">Motif</th><th scope="col">Référent</th><th scope="col">Environnements</th></tr></thead>
          <tbody>
            <tr v-for="v in history.versions" :key="v.version" :data-testid="`project-version-${v.version}`">
              <th scope="row">v{{ v.version }}</th>
              <td class="small">{{ dateTime(v.created_at) }}</td>
              <td>{{ v.author || '—' }}</td>
              <td>{{ v.reason }}</td>
              <td>{{ referentName(v.declaration.referent) }}</td>
              <td class="small">{{ v.declaration.environments.map((e: any) => e.production ? `${e.name} (production)` : e.name).join(', ') }}<template v-if="v.declaration.closed"> · <strong>Clos</strong></template></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <StepUpDialog />
  </div>
</template>

<style scoped>
.env-chip { display: inline-flex; align-items: center; gap: 0.3rem; margin-right: 0.75rem; white-space: nowrap; }
.row-actions { display: flex; gap: 0.4rem; justify-content: flex-end; }
.recap { margin: 0.75rem 0; padding-left: 1.1rem; }
label.inline { display: inline-flex; align-items: center; gap: 0.4rem; }
.res-kind { border: 1px solid var(--border); border-radius: 8px; padding: 0.5rem 0.75rem; margin: 0.6rem 0; }
.res-kind legend { padding: 0 0.3rem; font-weight: 600; }
.res-item { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; padding: 0.2rem 0; }
</style>
