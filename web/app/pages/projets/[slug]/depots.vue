<script setup lang="ts">
// Dépôts GitHub standardisés (ADR-0022, vague 4b, DP14). Le projet déclare ses dépôts (besoin :
// nom, organisation autorisée, gabarit, application, environnement de livraison) ; Rackloom en
// déduit les réglages et les fichiers avec leur provenance. La création sur GitHub est non
// disponible tant que l'accès de l'appliance à GitHub n'est pas défini : le dossier se télécharge.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const preview = ref<any | null>(null)
const reason = ref('')
const detail = ref<any | null>(null)
const restoring = ref<any | null>(null)
const opened = ref<string | null>(null)
const shownFile = ref<string | null>(null)
const form = reactive<{ repositories: any[] }>({ repositories: [] })

const schema = computed<any>(() => data.value?.schema || { steps: [], organizations: [], templates: [], apps: [], environments: [], creation: {} })
const steps = computed(() => schema.value.steps.map((s: any) => ({ id: s.id, title: s.title })))
const stepId = computed(() => steps.value[step.value]?.id)
const isReview = computed(() => stepId.value === 'verifier')
const selected = computed<any | null>(() => (data.value?.rendered || []).find((r: any) => r.repository === opened.value) || null)

function fill(decl: any | null) {
  form.repositories = (decl?.repositories || []).map((e: any) => ({ ...e }))
}
function declaration() {
  return { repositories: form.repositories.map((e: any) => ({ ...e, name: String(e.name || '').trim() })) }
}
function addRepo() {
  const app = schema.value.apps[0]?.slug || ''
  const env = schema.value.environments.find((e: any) => e.kind !== 'prod')?.slug || ''
  form.repositories.push({
    name: app ? `${slug.value}-${app}` : '',
    organization: schema.value.organizations[0] || '',
    template: schema.value.templates.at(-1)?.ref || '',
    app,
    environment: env,
  })
}
// ADR-0023 : brouillon et accompagnement (la suggestion vise le dernier dépôt de la liste).
const draft = useDraft({
  wizard: 'repos',
  project: () => slug.value,
  step,
  snapshot: () => JSON.parse(JSON.stringify(form)),
  restore: (d, st) => {
    form.repositories = (d.repositories || []).map((e: any) => ({ ...e }))
    step.value = Math.min(st, Math.max(0, steps.value.length - 2))
  },
  title: () => 'Dossier de dépôts',
  enabled: () => !!data.value?.can_edit,
})
const lastRepo = computed(() => form.repositories[form.repositories.length - 1] || null)
const coachValues = computed(() => (lastRepo.value ? { name: lastRepo.value.name, environment: lastRepo.value.environment } : {}))
function applyCoach(field: string, value: any) {
  if (!lastRepo.value) addRepo()
  const r = lastRepo.value
  if (r && (field === 'name' || field === 'environment')) r[field] = value
}
const tpl = (ref: string) => schema.value.templates.find((t: any) => t.ref === ref)
const envName = (s: string) => schema.value.environments.find((e: any) => e.slug === s)?.name || s

async function load() {
  data.value = await api.get(`/projects/${slug.value}/repos`)
  fill(data.value.current?.declaration || null)
  if (!opened.value) opened.value = data.value.rendered[0]?.repository || null
}
// Depuis le plan d’assemblage : une ligne de dépôt à vérifier, puis à comparer avec l’instantané.
function applyPrefill() {
  const v = takePrefill('repos', slug.value)?.values
  if (!v?.name || !data.value?.can_edit) return
  if (!form.repositories.some((e: any) => e.name === v.name)) {
    addRepo()
    const row = form.repositories.at(-1)
    row.name = v.name
    if (v.app && schema.value.apps.some((a: any) => a.slug === v.app)) row.app = v.app
    if (v.environment && schema.value.environments.some((e: any) => e.slug === v.environment)) row.environment = v.environment
  }
  notice.value = `Dépôt ${v.name} prérempli depuis le plan d’assemblage : vérifiez-le, puis comparez avec l’instantané.`
}

onMounted(async () => {
  try {
    await load()
    applyPrefill()
    if (!notice.value) await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

async function next() {
  error.value = null
  if (step.value < steps.value.length - 2) {
    step.value += 1
    return
  }
  busy.value = true
  try {
    preview.value = await api.post(`/projects/${slug.value}/repos/preview`, { declaration: declaration() })
    step.value = steps.value.length - 1
  } catch (e: any) {
    error.value = errorText(e)
    step.value = /\/(template|app|environment)$/.test(e?.field || '') ? 1 : 0
  } finally {
    busy.value = false
  }
}

async function publish() {
  if (!preview.value) return
  busy.value = true
  error.value = null
  try {
    const row = await api.post(`/projects/${slug.value}/repos`, {
      declaration: declaration(), reason: reason.value, expected_version: preview.value.snapshot?.version ?? 0,
    })
    notice.value = row.previous_version
      ? `Version ${row.version} publiée. L’instantané de la version ${row.previous_version} reste consultable et rétablissable.`
      : `Version ${row.version} publiée. Le dossier rendu de chaque dépôt est prêt à relire et à télécharger.`
    reason.value = ''
    preview.value = null
    step.value = 0
    opened.value = null
    await draft.clear()
    await load()
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot') preview.value = await api.post(`/projects/${slug.value}/repos/preview`, { declaration: declaration() }).catch(() => null)
  } finally {
    busy.value = false
  }
}

async function download(repository: string) {
  error.value = null
  try {
    const blob = await api.download(`/projects/${slug.value}/repos/archive?repository=${encodeURIComponent(repository)}`)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${repository.split('/')[1]}-rackloom.tar.gz`
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    error.value = errorText(e)
  }
}

function declareTrust(r: any) {
  putPrefill('ci', slug.value, { from: `dossier de dépôts (${r.repository})`, values: r.ci_trust.prefill })
  navigateTo(`/projets/${slug.value}/ci`)
}

async function openVersion(v: number) {
  try {
    detail.value = await api.get(`/projects/${slug.value}/repos/versions/${v}`)
  } catch (e) {
    error.value = errorText(e)
  }
}
async function prepareRestore(v: number) {
  try {
    const old = await api.get(`/projects/${slug.value}/repos/versions/${v}`)
    restoring.value = { version: v, reason: '', preview: await api.post(`/projects/${slug.value}/repos/preview`, { declaration: old.version.declaration }) }
  } catch (e) {
    error.value = errorText(e)
  }
}
async function confirmRestore() {
  if (!restoring.value) return
  busy.value = true
  try {
    const row = await api.post(`/projects/${slug.value}/repos/restore`, {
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
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Dépôts GitHub
        </div>
        <h1>Dépôts GitHub standardisés</h1>
        <p class="small muted">
          Chaque dépôt suit un gabarit versionné : branche protégée, revue obligatoire, pipeline qui construit l’image et
          propose la livraison à Rackloom sans aucun secret Rackloom. Vous déclarez le besoin ; Rackloom rend les
          réglages et les fichiers, chacun avec sa provenance.
        </p>
      </div>
    </div>

    <div v-if="error" class="banner bad" role="alert" data-testid="repos-error">{{ error }}</div>
    <DraftBanner :draft="draft" :steps="steps" />
    <div v-if="notice" class="banner ok" role="status" data-testid="repos-notice">{{ notice }}</div>
    <div class="banner info" data-testid="repos-creation">
      <strong>{{ schema.creation.label }}.</strong> {{ schema.creation.reason }}
    </div>

    <section class="card" aria-labelledby="cur-title" data-testid="repos-current">
      <h2 id="cur-title">Dossier en vigueur</h2>
      <p v-if="!data?.current" class="empty">Aucun dépôt déclaré.</p>
      <template v-else>
        <p class="small muted">Version {{ data.current.version }} · {{ dateTime(data.current.created_at) }} · {{ data.current.author || '—' }}</p>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Dépôt</th><th scope="col">Gabarit</th><th scope="col">Application</th><th scope="col">Livraison</th>
                <th scope="col">Confiance CI</th><th scope="col">Rendu</th><th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in data.rendered" :key="r.repository" :data-testid="`repo-row-${r.entry.name}`">
                <th scope="row" class="mono">{{ r.repository }}</th>
                <td class="mono small nowrap">{{ r.template }}</td>
                <td>{{ r.entry.app }}</td>
                <td>{{ envName(r.entry.environment) }}</td>
                <td>
                  <span v-if="r.ci_trust.status === 'ok'" class="badge ok">Déclarée</span>
                  <button v-else-if="data.can_edit" type="button" :data-testid="`repo-trust-${r.entry.name}`" @click="declareTrust(r)">Déclarer la confiance CI</button>
                  <span v-else class="badge warn">À déclarer</span>
                </td>
                <td>
                  <span v-if="r.blocked.length" class="badge bad">Bloqué</span>
                  <span v-else class="badge ok">Prêt</span>
                  <span class="mono small muted"> {{ r.digest.slice(0, 12) }}</span>
                </td>
                <td class="actions">
                  <button type="button" :aria-pressed="opened === r.repository" @click="opened = r.repository">Voir le rendu</button>
                  <button type="button" :disabled="r.blocked.length > 0" :data-testid="`repo-download-${r.entry.name}`" @click="download(r.repository)">Télécharger le dossier</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>

    <section v-if="selected" class="card" aria-labelledby="ren-title" data-testid="repo-rendered">
      <h2 id="ren-title">Rendu de {{ selected.repository }}</h2>
      <div v-if="selected.blocked.length" class="banner bad" data-testid="repo-blocked">
        <p v-for="b in selected.blocked" :key="b.code">{{ b.message }}</p>
      </div>
      <div v-if="selected.ci_trust.status !== 'ok'" class="banner warn">{{ selected.ci_trust.label }}</div>
      <div class="grid-2">
        <div>
          <h3>Réglages du dépôt</h3>
          <div class="table-scroll">
            <table data-testid="repo-settings">
              <thead><tr><th scope="col">Réglage</th><th scope="col">Valeur</th><th scope="col">Provenance</th></tr></thead>
              <tbody>
                <tr v-for="s in selected.settings" :key="s.key"><th scope="row">{{ s.label }}</th><td>{{ s.value }}</td><td class="small muted">{{ s.provenance }}</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        <div>
          <h3>Valeurs déduites</h3>
          <div class="table-scroll">
            <table data-testid="repo-values">
              <thead><tr><th scope="col">Valeur</th><th scope="col">Résolue</th><th scope="col">Provenance</th></tr></thead>
              <tbody>
                <tr v-for="v in selected.values" :key="v.key"><th scope="row" class="mono small">{{ v.key }}</th><td class="mono small">{{ v.value }}</td><td class="small muted">{{ v.provenance }}</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
      <h3>Fichiers posés dans le dépôt</h3>
      <div class="table-scroll">
        <table data-testid="repo-files">
          <thead><tr><th scope="col">Fichier</th><th scope="col">Rôle</th><th scope="col">Taille</th><th scope="col">SHA-256</th><th scope="col">Provenance</th><th scope="col">Contenu</th></tr></thead>
          <tbody>
            <tr v-for="f in selected.files" :key="f.path">
              <th scope="row" class="mono small">{{ f.path }}</th>
              <td>{{ f.title }}</td>
              <td>{{ f.bytes }} o</td>
              <td class="mono small nowrap">{{ f.sha256.slice(0, 12) }}</td>
              <td class="small">{{ f.provenance.join(', ') }}</td>
              <td><button type="button" :aria-pressed="shownFile === f.path" :data-testid="`repo-file-${f.path}`" @click="shownFile = shownFile === f.path ? null : f.path">{{ shownFile === f.path ? 'Masquer' : 'Afficher' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <pre v-if="shownFile" class="file-view" data-testid="repo-file-view">{{ selected.files.find((f: any) => f.path === shownFile)?.content }}</pre>
      <h3>Remarques</h3>
      <ul class="small">
        <li v-for="(n, i) in selected.notices" :key="i">{{ n }}</li>
      </ul>
    </section>

    <section v-if="data?.can_edit" class="card" aria-labelledby="wiz-title" data-testid="repos-wizard">
      <h2 id="wiz-title">{{ data?.current ? 'Modifier le dossier de dépôts' : 'Déclarer un dépôt' }}</h2>
      <p v-if="!schema.organizations.length" class="banner warn" data-testid="repos-no-org">
        Aucune organisation GitHub autorisée : un administrateur la déclare dans « Intégration continue et analyse ».
      </p>
      <p v-if="!schema.apps.length" class="banner warn">Aucune application définie dans ce projet : le dépôt n’aurait rien à construire.</p>
      <WizardSteps :steps="steps" :current="step" label="Étapes du dossier de dépôts" @go="i => (step = i)" />

      <div v-if="!isReview" class="question" :data-testid="`repos-step-${stepId}`">
        <div class="q-main">
          <p v-if="!form.repositories.length" class="empty">Aucun dépôt. Ajoutez celui de votre application.</p>
          <div v-else class="table-scroll">
            <table class="edit-table">
              <thead v-if="stepId === 'depot'">
                <tr><th scope="col">Organisation</th><th scope="col">Nom du dépôt</th><th scope="col"><span class="sr-only">Actions</span></th></tr>
              </thead>
              <thead v-else>
                <tr><th scope="col">Dépôt</th><th scope="col">Gabarit</th><th scope="col">Application</th><th scope="col">Livraison proposée en</th></tr>
              </thead>
              <tbody>
                <tr v-for="(r, i) in form.repositories" :key="i" :data-testid="`repos-row-${i}`">
                  <template v-if="stepId === 'depot'">
                    <td>
                      <select v-model="r.organization" :aria-label="`Organisation du dépôt ${i + 1}`" :data-testid="`repos-org-${i}`">
                        <option v-for="o in schema.organizations" :key="o" :value="o">{{ o }}</option>
                      </select>
                    </td>
                    <td><input v-model="r.name" type="text" :aria-label="`Nom du dépôt ${i + 1}`" :data-testid="`repos-name-${i}`"><FieldCheck kind="repo_name" :value="r.name" :testid="`live-repo-name-${i}`" @fix="v => (r.name = v)" /></td>
                    <td><button type="button" @click="form.repositories.splice(i, 1)">Retirer</button></td>
                  </template>
                  <template v-else>
                    <th scope="row" class="mono">{{ r.organization }}/{{ r.name }}</th>
                    <td>
                      <select v-model="r.template" :aria-label="`Gabarit de ${r.name}`" :data-testid="`repos-template-${i}`">
                        <option v-for="t in schema.templates" :key="t.ref" :value="t.ref">{{ t.title }} ({{ t.ref }})</option>
                      </select>
                    </td>
                    <td>
                      <select v-model="r.app" :aria-label="`Application de ${r.name}`" :data-testid="`repos-app-${i}`">
                        <option v-for="a in schema.apps" :key="a.slug" :value="a.slug">{{ a.slug }}</option>
                      </select>
                    </td>
                    <td>
                      <select v-model="r.environment" :aria-label="`Environnement de livraison de ${r.name}`" :data-testid="`repos-env-${i}`">
                        <option v-for="e in schema.environments" :key="e.slug" :value="e.slug">{{ e.name }}{{ e.kind === 'prod' ? ' (production)' : '' }}</option>
                      </select>
                    </td>
                  </template>
                </tr>
              </tbody>
            </table>
          </div>
          <button v-if="stepId === 'depot'" type="button" data-testid="repos-add" :disabled="!schema.organizations.length || form.repositories.length >= 5" @click="addRepo">Ajouter un dépôt</button>
          <div v-if="stepId === 'livraison' && form.repositories[0] && tpl(form.repositories[0].template)" class="sub">
            <h3>Ce que fixe le gabarit {{ form.repositories[0].template }}</h3>
            <p class="small muted">{{ tpl(form.repositories[0].template).description }}</p>
            <div class="table-scroll">
              <table>
                <thead><tr><th scope="col">Réglage</th><th scope="col">Valeur</th></tr></thead>
                <tbody>
                  <tr v-for="s in tpl(form.repositories[0].template).settings" :key="s.key"><th scope="row">{{ s.label }}</th><td>{{ s.value }}</td></tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
        <StepCoach
          wizard="repos" :step="stepId || 'depot'" :title="steps[step]?.title" :project="slug"
          :help="schema.steps[step]?.help" :values="coachValues" :readonly="!data?.can_edit" @apply="applyCoach"
        />
      </div>

      <div v-else data-testid="repos-step-verifier">
        <template v-if="preview">
          <div class="banner info" data-testid="repos-snapshot-banner">
            <template v-if="preview.snapshot">
              Instantané avant modification : version {{ preview.snapshot.version }} du {{ dateTime(preview.snapshot.created_at) }},
              empreinte <span class="mono">{{ preview.snapshot.digest.slice(0, 12) }}</span>. Elle reste consultable et rétablissable.
            </template>
            <template v-else>Premier dossier de dépôts : aucun instantané antérieur.</template>
          </div>
          <p><strong>{{ preview.changed }}</strong> ligne(s) modifiée(s). Publier ne crée rien sur GitHub.</p>
          <CompareTable :rows="preview.rows" testid="repos-compare" />
          <h3>Rendu de chaque dépôt</h3>
          <div class="table-scroll">
            <table data-testid="repos-preview-rendered">
              <thead><tr><th scope="col">Dépôt</th><th scope="col">Fichiers</th><th scope="col">Empreinte</th><th scope="col">Blocages</th></tr></thead>
              <tbody>
                <tr v-for="r in preview.rendered" :key="r.repository">
                  <th scope="row" class="mono">{{ r.repository }}</th>
                  <td class="small mono">{{ r.files.map((f: any) => f.path).join(', ') }}</td>
                  <td class="mono small">{{ r.digest.slice(0, 12) }}</td>
                  <td>
                    <span v-if="!r.blocked.length" class="badge ok">Aucun</span>
                    <span v-for="b in r.blocked" v-else :key="b.code" class="badge bad">{{ b.message }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <label for="repos-reason" class="q-label">Motif de la modification</label>
          <input id="repos-reason" v-model="reason" type="text" maxlength="500" placeholder="Ex. : dépôt du portail" data-testid="repos-reason">
        </template>
        <StepCoach
          wizard="repos" step="verifier" title="Vérifier et publier" :project="slug" :values="coachValues" class="step-coach-wide"
          :observed="(preview?.rendered || []).flatMap((r: any) => r.blocked.map((b: any) => b.code))"
        />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button v-if="!isReview" type="button" class="primary" :disabled="busy" data-testid="repos-next" @click="next">
          {{ step === steps.length - 2 ? 'Comparer avec l’instantané' : 'Suivant' }}
        </button>
        <button
          v-else type="button" class="primary" :disabled="busy || !preview || !reason.trim() || preview.changed === 0"
          data-testid="repos-publish" @click="publish"
        >Publier la nouvelle version</button>
      </div>
    </section>

    <section v-if="data?.versions?.length" class="card" aria-labelledby="ver-title" data-testid="repos-history">
      <h2 id="ver-title">Historique des versions</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Version</th><th scope="col">Date</th><th scope="col">Auteur</th><th scope="col">Dépôts</th><th scope="col">Motif</th><th scope="col">Actions</th></tr></thead>
          <tbody>
            <tr v-for="v in data.versions" :key="v.version" :data-testid="`repos-version-${v.version}`">
              <td>{{ v.version }}<span v-if="v.restored_from" class="small muted"> (retour à {{ v.restored_from }})</span></td>
              <td class="small">{{ dateTime(v.created_at) }}</td>
              <td>{{ v.author || '—' }}</td>
              <td>{{ v.repositories }}</td>
              <td>{{ v.reason }}</td>
              <td class="actions">
                <button type="button" @click="openVersion(v.version)">Voir les changements</button>
                <button v-if="data.can_edit && v.version !== data.current?.version" type="button" @click="prepareRestore(v.version)">Revenir à cette version</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="detail" class="sub" data-testid="repos-version-detail">
        <h3>Version {{ detail.version.version }} : changements par rapport à l’instantané précédent</h3>
        <CompareTable :rows="detail.rows" only-changed testid="repos-version-compare" />
        <button type="button" @click="detail = null">Fermer</button>
      </div>
      <div v-if="restoring" class="sub" data-testid="repos-restore-preview">
        <h3>Revenir à la version {{ restoring.version }}</h3>
        <p class="small muted">Instantané avant modification : version {{ restoring.preview.snapshot?.version }}. Le retour crée une nouvelle version.</p>
        <CompareTable :rows="restoring.preview.rows" only-changed testid="repos-restore-compare" />
        <label for="repos-restore-reason" class="q-label">Motif</label>
        <input id="repos-restore-reason" v-model="restoring.reason" type="text" maxlength="500">
        <div class="actions">
          <button type="button" @click="restoring = null">Annuler</button>
          <button type="button" class="primary" :disabled="busy || !restoring.reason.trim() || restoring.preview.changed === 0" @click="confirmRestore">Confirmer le retour</button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; padding: 0.85rem 0; border-top: 1px solid var(--border); }
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-main { min-width: 0; overflow-x: auto; }
.q-help { background: var(--surface-2); border-radius: var(--radius); padding: 0.6rem 0.8rem; align-self: start; }
.q-help p { margin: 0 0 0.4rem; }
.edit-table { margin-bottom: 0.5rem; }
.edit-table select, .edit-table input[type='text'] { width: 100%; min-width: 9rem; }
.edit-table td:last-child { width: 1%; white-space: nowrap; }
td { overflow-wrap: anywhere; }
td button { white-space: nowrap; }
thead th { white-space: nowrap; }
.nowrap { white-space: nowrap; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
.file-view { max-height: 28rem; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; background: var(--surface-2); padding: 0.75rem; border-radius: var(--radius); font-size: 0.85em; }
.table-scroll { overflow-x: auto; }
@media (max-width: 760px) {
  .question { grid-template-columns: minmax(0, 1fr); }
  .card { overflow-x: auto; }
  table { min-width: 34rem; }
  td { overflow-wrap: normal; }
}
</style>
