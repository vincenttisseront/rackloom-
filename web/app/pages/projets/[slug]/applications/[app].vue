<script setup lang="ts">
// Application conteneurisée (ADR-0022, vague 2). Trois parcours guidés :
//  1. définir l'application (besoin seulement) puis comparer avec l'instantané avant de publier ;
//  2. livrer une version : rendu technique du serveur, instantané de ce qui tourne, demande approuvée ;
//  3. revenir en arrière : nouvelle version ou nouvelle livraison préremplie, jamais une réécriture.
// Le serveur revalide chaque saisie et refuse toute valeur technique (locked_field).
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))
const appSlug = computed(() => String(route.params.app))
const isNew = computed(() => appSlug.value === 'nouvelle')

const data = ref<any | null>(null)
const schema = ref<any | null>(null)
const environments = ref<any[]>([])
const declaredExposure = ref<string | null>(null)
const error = ref<string | null>(null)
const errorField = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)

// --- Définition --------------------------------------------------------------------------------
const newSlug = ref('')
const form = reactive<any>({
  title: '', image: '', container_port: 8080, health_path: '/', size: 'small', exposure: '',
  env: [] as { name: string; value: string }[], secrets: [] as string[], volumes: [] as { name: string; mount_path: string }[],
})
const step = ref(0)
const preview = ref<any | null>(null)
const reason = ref('')
const detail = ref<any | null>(null)
const restoring = ref<any | null>(null)
const prefillFrom = ref<string | null>(null)

const defSteps = computed<any[]>(() => schema.value?.steps || [])
const steps = computed(() => [...defSteps.value.map((s: any) => ({ id: s.id, title: s.title })), { id: 'verifier', title: 'Vérifier et publier' }])
const isReview = computed(() => step.value === steps.value.length - 1)
const stepId = computed(() => steps.value[step.value]?.id)
const exposureHelp: Record<string, string> = {
  none: 'Aucune route : l’application n’est joignable que par les autres conteneurs du projet.',
  internal: 'Réseaux privés de l’entreprise, HTTPS avec un certificat de l’AC interne.',
  partner: 'Réseaux partenaires déclarés par la politique de l’environnement, débit limité.',
  public: 'Internet : exige une fiche projet « Internet » et l’autorisation de la politique.',
}
const exposureRank: Record<string, number> = { none: 0, internal: 1, partner: 2, public: 3 }
function compatible(level: string): boolean {
  if (!declaredExposure.value) return false
  return (exposureRank[level] ?? 9) <= (exposureRank[declaredExposure.value] ?? -1)
}
function n(i: string | number): number {
  return Number(i) + 1
}
const canEdit = computed(() => (isNew.value ? schema.value && data.value?.can_edit !== false : data.value?.can_edit))

// ADR-0023 : accompagnement des étapes, brouillon repris sur un autre appareil, validation en direct.
const draft = useDraft({
  wizard: 'app',
  project: () => slug.value,
  key: () => (isNew.value ? 'nouvelle' : appSlug.value),
  step,
  snapshot: () => ({ slug: newSlug.value, definition: JSON.parse(JSON.stringify(form)) }),
  restore: (d, st) => {
    if (isNew.value && d.slug) newSlug.value = d.slug
    fill(d.definition || null)
    step.value = Math.min(st, Math.max(0, steps.value.length - 2))
  },
  title: () => form.title || newSlug.value || appSlug.value,
  enabled: () => !!canEdit.value,
})
function applyCoach(field: string, value: any) {
  if (field === 'env') {
    if (!form.env.some((e: any) => e.name === value)) form.env.push({ name: String(value), value: '' })
  } else if (field === 'secrets') {
    if (!form.secrets.includes(value)) form.secrets.push(String(value))
    form.env = form.env.filter((e: any) => e.name !== value)
  } else if (field === 'volumes') {
    if (!form.volumes.some((v: any) => v.mount_path === value?.mount_path)) form.volumes.push({ ...value })
  } else if (field in form) {
    form[field] = value
  }
}

function fill(def: any | null) {
  form.title = def?.title || ''
  form.image = def?.image || ''
  form.container_port = def?.container_port ?? 8080
  form.health_path = def?.health_path || '/'
  form.size = def?.size || 'small'
  form.exposure = def?.exposure || ''
  form.env = (def?.env || []).map((e: any) => ({ ...e }))
  form.secrets = [...(def?.secrets || [])]
  form.volumes = (def?.volumes || []).map((v: any) => ({ ...v }))
}

function definition(): Record<string, any> {
  return {
    title: form.title,
    image: form.image.trim(),
    container_port: Number(form.container_port),
    health_path: form.health_path || '/',
    size: form.size,
    exposure: form.exposure || null,
    env: form.env.filter((e: any) => e.name || e.value),
    secrets: form.secrets.filter((s: string) => s),
    volumes: form.volumes.filter((v: any) => v.name || v.mount_path),
  }
}

async function load() {
  const [ctx, list] = await Promise.all([
    api.get(`/projects/${slug.value}/context`).catch(() => null),
    api.get(`/projects/${slug.value}/apps`),
  ])
  declaredExposure.value = ctx?.current?.context?.exposure || null
  schema.value = list.schema
  environments.value = list.environments
  if (isNew.value) {
    data.value = { can_edit: list.can_edit, project: list.project }
    return
  }
  data.value = await api.get(`/projects/${slug.value}/apps/${appSlug.value}`)
  quality.value = await api.get(`/projects/${slug.value}/apps/${appSlug.value}/quality`).catch(() => null)
  fill(data.value.current?.definition || null)
  if (!rel.environment) rel.environment = environments.value.find((e: any) => e.hosts)?.slug || environments.value[0]?.slug || ''
}

function applyPrefill() {
  const pre = takePrefill('app', slug.value)
  const v = pre?.values
  if (!v || !canEdit.value) return
  if (isNew.value && v.slug && !newSlug.value) newSlug.value = v.slug
  if (v.title && !form.title) form.title = v.title
  if (v.image && !form.image) form.image = v.image
  if (v.exposure) form.exposure = v.exposure
  if (v.container_port) form.container_port = v.container_port
  if (v.health_path) form.health_path = v.health_path
  if (v.size) form.size = v.size
  for (const e of v.env || []) if (!form.env.some((x: any) => x.name === e.name)) form.env.push({ name: e.name, value: e.value || '' })
  for (const name of v.secrets || []) if (!form.secrets.includes(name)) form.secrets.push(name)
  for (const vol of v.volumes || []) if (!form.volumes.some((x: any) => x.name === vol.name)) form.volumes.push({ ...vol })
  prefillFrom.value = pre?.from || 'la lecture du dépôt'
}

onMounted(async () => {
  try {
    await load()
    applyPrefill()
    if (!prefillFrom.value) await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function stepOfField(field: string | null | undefined): number {
  const key = (field || '').split('/')[1] || ''
  if (key === 'slug') return 0
  const i = defSteps.value.findIndex((s: any) => s.fields.includes(key))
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
    preview.value = await api.post(`/projects/${slug.value}/apps/preview`, {
      slug: isNew.value ? newSlug.value : appSlug.value,
      definition: definition(),
    })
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
    const target = isNew.value ? newSlug.value : appSlug.value
    const row = await api.post(`/projects/${slug.value}/apps`, {
      slug: target,
      definition: definition(),
      reason: reason.value,
      expected_version: preview.value.snapshot?.version ?? 0,
    })
    reason.value = ''
    preview.value = null
    step.value = 0
    await draft.clear()
    if (isNew.value) {
      await navigateTo(`/projets/${slug.value}/applications/${target}`)
      return
    }
    notice.value = row.previous_version
      ? `Version ${row.version} publiée. L’instantané de la version ${row.previous_version} reste consultable et rétablissable.`
      : `Version ${row.version} publiée.`
    await load()
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot') {
      preview.value = await api.post(`/projects/${slug.value}/apps/preview`, { slug: appSlug.value, definition: definition() }).catch(() => null)
    }
  } finally {
    busy.value = false
  }
}

async function openVersion(v: number) {
  try {
    detail.value = await api.get(`/projects/${slug.value}/apps/${appSlug.value}/versions/${v}`)
  } catch (e) {
    error.value = errorText(e)
  }
}

async function prepareRestore(v: number) {
  error.value = null
  try {
    const old = await api.get(`/projects/${slug.value}/apps/${appSlug.value}/versions/${v}`)
    const cmp = await api.post(`/projects/${slug.value}/apps/preview`, { slug: appSlug.value, definition: old.version.definition })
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
    const row = await api.post(`/projects/${slug.value}/apps/${appSlug.value}/restore`, {
      version: restoring.value.version,
      reason: restoring.value.reason,
      expected_version: restoring.value.preview.snapshot?.version ?? 0,
    })
    notice.value = `Version ${restoring.value.version} rétablie : nouvelle version ${row.version}. Livrez-la pour qu’elle tourne.`
    restoring.value = null
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

// --- Secrets -----------------------------------------------------------------------------------
const secretValues = reactive<Record<string, string>>({})
async function sealSecret(name: string) {
  busy.value = true
  error.value = null
  try {
    const r = await api.put(`/projects/${slug.value}/apps/${appSlug.value}/secrets/${name}`, { value: secretValues[name] || '' })
    secretValues[name] = ''
    notice.value = r.replaced ? `Valeur de ${name} remplacée et scellée.` : `Valeur de ${name} scellée.`
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

// --- Livraison ---------------------------------------------------------------------------------
const relSteps = [
  { id: 'cible', title: 'Version et cible' },
  { id: 'rendu', title: 'Rendu et instantané' },
  { id: 'demande', title: 'Demande' },
]
const relStep = ref(0)
const rel = reactive<any>({ environment: '', version: null as number | null, host: '', rollback_of: null as string | null, reason: '' })
const relPreview = ref<any | null>(null)
const relResult = ref<any | null>(null)
const openFile = ref<string | null>(null)

const sourceOf = computed<Record<string, string>>(() =>
  Object.fromEntries((relPreview.value?.rendered?.values || []).map((v: any) => [v.key, v.source])),
)

async function previewRelease() {
  busy.value = true
  error.value = null
  try {
    relPreview.value = await api.post(`/projects/${slug.value}/apps/${appSlug.value}/release-preview`, {
      environment: rel.environment,
      ...(rel.version ? { version: rel.version } : {}),
      ...(rel.host ? { host_deployment_id: rel.host } : {}),
    })
    if (!rel.host && relPreview.value.host) rel.host = relPreview.value.host.deployment_id
    relStep.value = 1
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function createRelease() {
  if (!relPreview.value) return
  busy.value = true
  error.value = null
  try {
    relResult.value = await api.post(`/projects/${slug.value}/apps/${appSlug.value}/releases`, {
      environment: rel.environment,
      version: relPreview.value.version,
      host_deployment_id: rel.host || relPreview.value.host?.deployment_id,
      reason: rel.reason,
      expected_digest: relPreview.value.digest,
      ...(rel.rollback_of ? { rollback_of: rel.rollback_of } : {}),
    })
    relStep.value = 2
    await load()
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot') await previewRelease()
  } finally {
    busy.value = false
  }
}

function startRollback(r: any) {
  rel.environment = r.environment
  rel.version = r.target_version
  rel.host = r.host_deployment_id
  rel.rollback_of = r.target_release_id
  rel.reason = `Retour à la version ${r.target_version}`
  relStep.value = 0
  relPreview.value = null
  relResult.value = null
  tab.value = 'livrer'
  nextTick(() => document.getElementById('release-title')?.scrollIntoView({ behavior: 'smooth' }))
}

function resetRelease() {
  relStep.value = 0
  relPreview.value = null
  relResult.value = null
  rel.rollback_of = null
  rel.version = null
  rel.reason = ''
}

// --- Observation (lecture seule) ---------------------------------------------------------------
// T04 : états calculés par le serveur ; seule une lecture réelle et récente vaut « Conforme » ou « Écart ».
const obsTone: Record<string, string> = { conform: 'ok', drift: 'bad', not_observed: 'neutral', stale_read: 'warn', simulated: 'sim', unavailable: 'warn', not_deployed: 'neutral' }
const openObs = ref<string | null>(null)
// DP16 : porte de qualité (verdict de la source d'analyse par empreinte d'image).
const quality = ref<any | null>(null)
const gateTone: Record<string, string> = { pass: 'ok', missing: 'warn', stale: 'warn', failed: 'bad', simulated: 'bad' }
const verdictTone: Record<string, string> = { pass: 'ok', warn: 'warn', fail: 'bad' }
async function observe(env: string) {
  busy.value = true
  error.value = null
  try {
    await api.post(`/projects/${slug.value}/apps/${appSlug.value}/observe`, { environment: env })
    notice.value = `Lecture de l’état demandée pour ${env} : aucune correction, le résultat s’affiche ici.`
    openObs.value = env
    for (let i = 0; i < 10; i++) {
      await new Promise(r => setTimeout(r, 1500))
      await load()
      if (!data.value?.observations?.find((o: any) => o.environment === env)?.observing) break
    }
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

const changeLabels: Record<string, string> = { added: 'Ajouté', removed: 'Retiré', modified: 'Modifié', unchanged: 'Inchangé' }
const changeTone: Record<string, string> = { added: 'ok', removed: 'bad', modified: 'warn', unchanged: 'neutral' }
const stateTone: Record<string, string> = { planned: 'info', approved: 'info', deployed: 'ok', failed: 'bad', cancelled: 'neutral', superseded: 'neutral' }

// --- Onglets : un sujet à la fois (vue d'ensemble, définition, livraison, historiques, qualité) ---------
const router = useRouter()
const TAB_IDS = ['apercu', 'definition', 'livrer', 'livraisons', 'versions', 'qualite']
const tab = ref(TAB_IDS.includes(String(route.query.onglet)) ? String(route.query.onglet) : 'apercu')
watch(tab, (id) => {
  router.replace({ query: { ...route.query, onglet: id === 'apercu' ? undefined : id } })
})
const driftCount = computed(() => (data.value?.observations || []).filter((o: any) => o.status === 'drift').length)
const tabs = computed(() => [
  { id: 'apercu', label: 'Vue d’ensemble', count: driftCount.value || null, tone: 'bad' },
  { id: 'definition', label: 'Définition' },
  { id: 'livrer', label: rel.rollback_of ? 'Revenir en arrière' : 'Livrer' },
  { id: 'livraisons', label: 'Livraisons', count: data.value?.releases?.length ?? null },
  { id: 'versions', label: 'Versions', count: data.value?.versions?.length ?? null },
  ...(quality.value ? [{ id: 'qualite', label: 'Qualité' }] : []),
])

// Une tuile par environnement : livraison en service, état observé, porte de qualité, retour possible.
const envCards = computed<any[]>(() =>
  (data.value?.observations || []).map((o: any) => {
    const env = environments.value.find((e: any) => e.slug === o.environment) || {}
    const sum = data.value?.summary?.environments?.find((e: any) => e.environment === o.environment) || {}
    return {
      ...o,
      kind: env.kind,
      hosts: env.hosts,
      hostname: sum.hostname,
      pending_version: sum.pending_version,
      pending_change_id: sum.pending_change_id,
      gate: quality.value?.gates?.find((g: any) => g.environment === o.environment)?.gate || null,
      rollback: data.value?.rollbacks?.find((r: any) => r.environment === o.environment) || null,
    }
  }),
)
const openObsCard = computed(() => envCards.value.find((o: any) => o.environment === openObs.value && o.rows?.length) || null)

function deliverTo(env: string) {
  resetRelease()
  rel.environment = env
  rel.host = ''
  tab.value = 'livrer'
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}/applications`">Applications</NuxtLink> ›
          {{ isNew ? 'Nouvelle' : (data?.summary?.title || appSlug) }}
        </div>
        <h1>{{ isNew ? 'Nouvelle application conteneurisée' : (data?.summary?.title || appSlug) }}</h1>
        <p v-if="!isNew && data?.current" class="small muted">
          <span class="mono">{{ appSlug }}</span> · version {{ data.current.version }} · image
          <span class="mono">{{ data.current.image_short }}</span>
        </p>
      </div>
      <div v-if="!isNew && data?.current && data.can_edit" class="actions">
        <button type="button" class="primary" data-testid="app-deliver" @click="tab = 'livrer'">Livrer une version</button>
      </div>
    </div>

    <div v-if="error" class="banner bad" role="alert" data-testid="app-error">{{ error }}</div>
    <div v-if="notice" class="banner ok" role="status" data-testid="app-notice">{{ notice }}</div>
    <div v-if="prefillFrom" class="banner info" role="status" data-testid="prefill-banner">
      Préremplie depuis « {{ prefillFrom }} » : complétez le nom, l’image et les valeurs des variables,
      puis comparez avec l’instantané avant de publier.<template v-if="!/assemblage|parcours|modèle|découverte/.test(prefillFrom)"> Aucune valeur du dépôt n’a été reprise.</template>
    </div>
    <DraftBanner :draft="draft" :steps="steps" />


    <PageTabs v-if="!isNew && data?.current" v-model="tab" :tabs="tabs" label="Sections de l’application" />

    <div
      v-if="!isNew && data?.current" v-show="tab === 'apercu'" id="panel-apercu" role="tabpanel"
      aria-labelledby="tab-apercu" class="grid-main"
    >
      <section class="card" aria-labelledby="obs-title" data-testid="app-observations">
        <h2 id="obs-title">Où tourne l’application</h2>
        <p class="small muted">
          Conteneur observé dans chaque environnement, comparé à la livraison en service. Une lecture ne corrige rien :
          un écart se règle par une nouvelle livraison approuvée.
        </p>
        <div class="env-grid">
          <article
            v-for="o in envCards" :key="o.environment" class="env-tile"
            :class="[o.deployed_version ? obsTone[o.status] : '', { selected: openObs === o.environment && o.rows?.length }]"
            :aria-labelledby="`env-${o.environment}`" :data-testid="`obs-${o.environment}`"
          >
            <header>
              <h3 :id="`env-${o.environment}`">{{ o.environment_name }}</h3>
              <span v-if="o.kind === 'prod'" class="badge warn prod-badge">Production</span>
              <span class="badge" :class="obsTone[o.status]" :data-testid="`obs-status-${o.environment}`">{{ o.status_label }}</span>
              <span v-if="o.observing" class="badge info">Lecture en cours</span>
            </header>
            <dl class="tile-kv">
              <dt>En service</dt>
              <dd>{{ o.deployed_version ? `version ${o.deployed_version}` : 'rien de livré' }}</dd>
              <template v-if="o.hostname">
                <dt>Adresse</dt>
                <dd class="mono small">{{ o.hostname }}</dd>
              </template>
              <template v-if="o.gate?.required">
                <dt>Qualité</dt>
                <dd><span class="badge" :class="gateTone[o.gate.status]">{{ o.gate.label }}</span></dd>
              </template>
            </dl>
            <ReadingFacts v-if="o.deployed_version" :reading="o.reading" :testid="`obs-reading-${o.environment}`" />
            <p v-if="o.drifts?.length" class="tile-note bad">{{ o.drifts.join(' ; ') }}</p>
            <p v-else-if="o.differences?.length" class="tile-note muted">Différence lue, sans valeur d’écart : {{ o.differences.join(' ; ') }}</p>
            <p v-if="o.pending_version" class="tile-note">
              <NuxtLink :to="`/demandes/${o.pending_change_id}`">Version {{ o.pending_version }} en demande</NuxtLink>
            </p>
            <p v-if="o.rollback" class="tile-note muted">La version {{ o.rollback.target_version }} tournait avant.</p>
            <footer v-if="o.rows?.length || data.can_edit">
              <button v-if="o.rows?.length" type="button" :aria-expanded="openObs === o.environment" :data-testid="`obs-open-${o.environment}`" @click="openObs = openObs === o.environment ? null : o.environment">
                {{ openObs === o.environment ? 'Masquer' : 'Attendu et observé' }}
              </button>
              <button
                v-if="o.deployed_version && data.can_edit" type="button" :disabled="busy || o.observing"
                :data-testid="`obs-read-${o.environment}`" @click="observe(o.environment)"
              >Lire l’état</button>
              <button v-if="data.can_edit" type="button" :data-testid="`deliver-${o.environment}`" @click="deliverTo(o.environment)">Livrer ici</button>
              <button v-if="o.rollback && data.can_edit" type="button" :data-testid="`rollback-${o.environment}`" @click="startRollback(o.rollback)">
                Revenir à la version {{ o.rollback.target_version }}
              </button>
            </footer>
          </article>
        </div>
        <div v-if="openObsCard" class="sub" :data-testid="`obs-detail-${openObsCard.environment}`">
          <h3>{{ openObsCard.environment_name }} : attendu et observé</h3>
          <div class="table-scroll">
            <table>
              <thead><tr><th scope="col">Point</th><th scope="col">Attendu (livraison en service)</th><th scope="col">Observé</th></tr></thead>
              <tbody>
                <tr v-for="r in openObsCard.rows" :key="r.label" :class="{ drift: r.drift }">
                  <th scope="row">{{ r.label }}</th>
                  <td class="mono small">{{ r.expected }}</td>
                  <td class="mono small">{{ r.observed }} <span v-if="r.drift" class="badge bad">Écart</span><span v-else-if="r.differs" class="badge neutral">Différent ({{ openObsCard.status_label.toLowerCase() }})</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>
      <div>
        <section class="card" aria-labelledby="cur-title" data-testid="app-current">
          <h2 id="cur-title">Version en vigueur</h2>
          <p v-if="!data?.current" class="empty">Aucune version publiée.</p>
          <template v-else>
            <p class="small muted">Version {{ data.current.version }} · {{ dateTime(data.current.created_at) }} · {{ data.current.author || '—' }}</p>
            <dl class="kv cur-kv">
              <template v-for="r in data.current.table" :key="r.field">
                <dt>{{ r.label }}</dt>
                <dd :class="{ mono: r.field === 'image', small: r.field === 'image' }">{{ r.value }}</dd>
              </template>
            </dl>
            <div v-if="data.can_edit" class="actions cur-actions">
              <button type="button" data-testid="app-edit" @click="tab = 'definition'">Modifier la définition</button>
            </div>
            <div class="sub" data-testid="app-secrets-status">
              <h3>Secrets</h3>
              <p class="small muted">Une valeur scellée n’est jamais relue ni réaffichée ; elle est remise au conteneur sous forme de fichier.</p>
              <p v-if="!data?.secrets?.length" class="empty">Aucun secret déclaré.</p>
              <div v-else class="table-scroll">
                <table>
                  <thead><tr><th scope="col">Secret</th><th scope="col">État</th><th v-if="data.can_edit" scope="col">Nouvelle valeur</th></tr></thead>
                  <tbody>
                    <tr v-for="s in data.secrets" :key="s.name" :data-testid="`secret-${s.name}`">
                      <th scope="row" class="mono">{{ s.name }}</th>
                      <td><span class="badge" :class="s.present ? 'ok' : 'warn'">{{ s.present ? 'Scellé' : 'Manquant' }}</span></td>
                      <td v-if="data.can_edit" class="secret-cell">
                        <input
                          v-model="secretValues[s.name]" type="password" autocomplete="new-password"
                          :aria-label="`Valeur de ${s.name}`" :data-testid="`secret-input-${s.name}`"
                        >
                        <button type="button" :disabled="busy || !secretValues[s.name]" :data-testid="`secret-seal-${s.name}`" @click="sealSecret(s.name)">Sceller</button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>
        </section>
      </div>
    </div>

    <div
      v-show="isNew || !data?.current || tab === 'definition'" id="panel-definition"
      :role="!isNew && data?.current ? 'tabpanel' : undefined" :aria-labelledby="!isNew && data?.current ? 'tab-definition' : undefined"
    >
      <section class="card" aria-labelledby="def-title" data-testid="app-wizard">
        <h2 id="def-title">{{ isNew ? 'Assistant de définition' : 'Modifier la définition' }}</h2>
        <p v-if="data && !canEdit" class="banner info">
          Lecture seule : le référent, les opérateurs et les administrateurs du projet modifient une application.
        </p>
        <template v-if="schema && canEdit">
          <WizardSteps :steps="steps" :current="step" label="Étapes de la définition" @go="i => (step = i)" />

          <div v-if="!isReview" :data-testid="`app-step-${stepId}`">
            <div class="question">
              <div class="q-main">
                <template v-if="stepId === 'image'">
                  <template v-if="isNew">
                    <label for="a-slug" class="q-label">Identifiant de l’application <span class="small muted">(requis)</span></label>
                    <input id="a-slug" v-model="newSlug" type="text" maxlength="31" placeholder="portail" data-testid="app-slug" :class="{ invalid: errorField === '/slug' }">
                    <FieldCheck kind="app_name" :value="newSlug" testid="live-slug" @fix="v => (newSlug = v)" />
                  </template>
                  <label for="a-title" class="q-label">Nom affiché <span class="small muted">(requis)</span></label>
                  <input id="a-title" v-model="form.title" type="text" maxlength="80" data-testid="app-title">
                  <label for="a-image" class="q-label">Image épinglée par empreinte <span class="small muted">(requis)</span></label>
                  <input
                    id="a-image" v-model="form.image" type="text" class="mono" data-testid="app-image"
                    placeholder="registry.demo.invalid/equipe/app:1.4.2@sha256:…" :class="{ invalid: errorField === '/image' }"
                  >
                  <FieldCheck kind="image" :value="form.image" testid="live-image" @fix="v => (form.image = v)" />
                </template>

                <template v-else-if="stepId === 'service'">
                  <label for="a-port" class="q-label">Port d’écoute de l’application (dans le conteneur)</label>
                  <input id="a-port" v-model.number="form.container_port" type="number" min="1" max="65535" data-testid="app-port">
                  <FieldCheck kind="port" :value="form.container_port" testid="live-port" @fix="v => (form.container_port = v)" />
                  <label for="a-health" class="q-label">Chemin de santé</label>
                  <input id="a-health" v-model="form.health_path" type="text" placeholder="/healthz" data-testid="app-health">
                  <FieldCheck kind="health_path" :value="form.health_path" testid="live-health" @fix="v => (form.health_path = v)" />
                  <fieldset class="checks">
                    <legend class="q-label">Taille</legend>
                    <label v-for="s in schema.sizes" :key="s.value" class="check">
                      <input v-model="form.size" type="radio" :value="s.value" :data-testid="`app-size-${s.value}`"> {{ s.label }}
                    </label>
                  </fieldset>
                </template>

                <template v-else-if="stepId === 'exposition'">
                  <p class="small">
                    Fiche du projet :
                    <strong v-if="declaredExposure">exposition « {{ schema.exposures.find((x: any) => x.value === declaredExposure)?.label }} »</strong>
                    <span v-else class="badge warn">fiche non publiée</span>
                  </p>
                  <div class="table-scroll">
                    <table class="choice-table">
                      <thead><tr><th scope="col">Choix</th><th scope="col">Qui peut joindre l’application</th><th scope="col">Fiche</th></tr></thead>
                      <tbody>
                        <tr v-for="x in schema.exposures" :key="x.value" :class="{ chosen: form.exposure === x.value }">
                          <td>
                            <label class="check">
                              <input v-model="form.exposure" type="radio" name="exposure" :value="x.value" :data-testid="`app-exposure-${x.value}`">
                              {{ x.label }}
                            </label>
                          </td>
                          <td class="small">{{ exposureHelp[x.value] }}</td>
                          <td>
                            <span
                              v-if="x.value !== 'none'" class="badge"
                              :class="compatible(x.value) ? 'ok' : 'warn'"
                            >{{ compatible(x.value) ? 'Compatible' : 'Dépasse la fiche' }}</span>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </template>

                <template v-else-if="stepId === 'configuration'">
                  <h3 class="q-label">Variables de configuration (non secrètes)</h3>
                  <div class="table-scroll">
                    <table class="edit-table" data-testid="app-env">
                      <thead><tr><th scope="col">Nom</th><th scope="col">Valeur</th><th scope="col"><span class="sr-only">Retirer</span></th></tr></thead>
                      <tbody>
                        <tr v-for="(e, i) in form.env" :key="i" :class="{ invalid: errorField?.startsWith(`/env/${i}`) }">
                          <td><input v-model="e.name" type="text" class="mono" :aria-label="`Nom de la variable ${n(i)}`" :data-testid="`app-env-name-${i}`"><FieldCheck kind="env_var" :value="e.name" :testid="`live-env-${i}`" @fix="v => (e.name = v)" /></td>
                          <td><input v-model="e.value" type="text" :aria-label="`Valeur de la variable ${n(i)}`" :data-testid="`app-env-value-${i}`"></td>
                          <td><button type="button" :aria-label="`Retirer la variable ${n(i)}`" @click="form.env.splice(i, 1)">Retirer</button></td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <button type="button" data-testid="app-env-add" @click="form.env.push({ name: '', value: '' })">Ajouter une variable</button>
                  <h3 class="q-label">Secrets attendus (nom seulement)</h3>
                  <div class="table-scroll">
                    <table class="edit-table" data-testid="app-secrets">
                      <thead><tr><th scope="col">Nom</th><th scope="col">Dans le conteneur</th><th scope="col"><span class="sr-only">Retirer</span></th></tr></thead>
                      <tbody>
                        <tr v-for="(s, i) in form.secrets" :key="i" :class="{ invalid: errorField === `/secrets/${i}` }">
                          <td><input v-model="form.secrets[i]" type="text" class="mono" :aria-label="`Nom du secret ${n(i)}`" :data-testid="`app-secret-${i}`"><FieldCheck kind="secret_name" :value="form.secrets[i]" :testid="`live-secret-${i}`" @fix="v => (form.secrets[i] = v)" /></td>
                          <td class="small mono">{{ s ? `${s}_FILE=/run/secrets/${s.toLowerCase()}` : '—' }}</td>
                          <td><button type="button" :aria-label="`Retirer le secret ${n(i)}`" @click="form.secrets.splice(i, 1)">Retirer</button></td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <button type="button" data-testid="app-secret-add" @click="form.secrets.push('')">Déclarer un secret</button>
                </template>

                <template v-else-if="stepId === 'donnees'">
                  <div class="table-scroll">
                    <table class="edit-table" data-testid="app-volumes">
                      <thead><tr><th scope="col">Nom</th><th scope="col">Répertoire dans le conteneur</th><th scope="col"><span class="sr-only">Retirer</span></th></tr></thead>
                      <tbody>
                        <tr v-for="(v, i) in form.volumes" :key="i" :class="{ invalid: errorField?.startsWith(`/volumes/${i}`) }">
                          <td><input v-model="v.name" type="text" class="mono" :aria-label="`Nom de la donnée ${n(i)}`" :data-testid="`app-volume-name-${i}`"></td>
                          <td><input v-model="v.mount_path" type="text" class="mono" placeholder="/var/lib/app" :aria-label="`Répertoire ${n(i)}`" :data-testid="`app-volume-path-${i}`"><FieldCheck kind="volume" :value="v.mount_path" :testid="`live-volume-${i}`" @fix="x => (v.mount_path = x)" /></td>
                          <td><button type="button" :aria-label="`Retirer la donnée ${n(i)}`" @click="form.volumes.splice(i, 1)">Retirer</button></td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <button type="button" data-testid="app-volume-add" @click="form.volumes.push({ name: '', mount_path: '' })">Ajouter une donnée conservée</button>
                </template>
              </div>
              <StepCoach
                wizard="app" :step="stepId || 'image'" :title="steps[step]?.title" :project="slug"
                :help="defSteps[step]?.help" :values="definition()" :readonly="!canEdit" @apply="applyCoach"
              />
            </div>
          </div>

          <div v-else data-testid="app-step-verifier">
            <template v-if="preview">
              <div class="banner info" data-testid="app-snapshot-banner">
                <template v-if="preview.snapshot">
                  Instantané avant modification : version {{ preview.snapshot.version }} du
                  {{ dateTime(preview.snapshot.created_at) }}, empreinte <span class="mono">{{ preview.snapshot.digest.slice(0, 12) }}</span>.
                  Il reste consultable et rétablissable après la publication.
                </template>
                <template v-else>Première version de l’application : aucun instantané antérieur.</template>
              </div>
              <p><strong>{{ preview.changed }}</strong> champ(s) modifié(s). Publier ne livre rien : la livraison est une demande à part.</p>
              <CompareTable :rows="preview.rows" testid="app-compare" />
              <label for="app-reason" class="q-label reason-label">Motif de la modification</label>
              <input id="app-reason" v-model="reason" type="text" maxlength="500" placeholder="Ex. : nouvelle image 1.4.3" data-testid="app-reason">
            </template>
            <StepCoach wizard="app" step="verifier" title="Vérifier et publier" :project="slug" :values="definition()" class="step-coach-wide" />
          </div>

          <div class="actions wizard-actions">
            <DraftStatus :draft="draft" />
            <button type="button" :disabled="step === 0 || busy" data-testid="app-prev" @click="step -= 1">Précédent</button>
            <button v-if="!isReview" type="button" class="primary" :disabled="busy" data-testid="app-next" @click="next">
              {{ step === steps.length - 2 ? 'Comparer avec la version actuelle' : 'Suivant' }}
            </button>
            <button
              v-else type="button" class="primary" :disabled="busy || !preview || !reason.trim() || preview.changed === 0"
              data-testid="app-publish" @click="publish"
            >Publier la nouvelle version</button>
          </div>
        </template>
      </section>
    </div>

    <template v-if="!isNew && data?.current">
      <div v-show="tab === 'livrer'" id="panel-livrer" role="tabpanel" aria-labelledby="tab-livrer">
        <section class="card" aria-labelledby="release-title" data-testid="release-wizard">
          <h2 id="release-title">{{ rel.rollback_of ? `Revenir à la version ${rel.version}` : 'Livrer une version' }}</h2>
          <WizardSteps :steps="relSteps" :current="relStep" label="Étapes de la livraison" @go="i => (relStep = i)" />

          <div v-if="relStep === 0" class="question" data-testid="release-step-cible">
            <div class="q-main">
              <label for="r-env" class="q-label">Environnement</label>
              <select id="r-env" v-model="rel.environment" data-testid="release-env" @change="rel.host = ''">
                <option v-for="e in environments" :key="e.slug" :value="e.slug">{{ e.name }} ({{ e.hosts }} hôte{{ e.hosts > 1 ? 's' : '' }})</option>
              </select>
              <label for="r-version" class="q-label">Version</label>
              <select id="r-version" v-model="rel.version" data-testid="release-version">
                <option :value="null">Version en vigueur (v{{ data.current.version }})</option>
                <option v-for="v in data.versions" :key="v.version" :value="v.version">v{{ v.version }} · {{ v.image }}</option>
              </select>
            </div>
            <StepCoach
              wizard="release" step="cible" title="Version et cible" :project="slug" :values="{ environment: rel.environment }"
              help="Rackloom calcule le rendu (Compose, route Traefik, nom d’hôte) pour l’environnement choisi et le compare à ce qui tourne. Rien n’est écrit avant la demande, et rien n’est exécuté avant l’approbation."
              @apply="(f: string, v: any) => { if (f === 'environment') { rel.environment = v; rel.host = '' } }"
            />
          </div>

          <div v-else-if="relStep === 1 && relPreview" data-testid="release-step-rendu">
            <div v-if="relPreview.blocked.length" class="banner bad" role="alert" data-testid="release-blocked">
              <p><strong>Livraison bloquée</strong> : corrigez d’abord ces points.</p>
              <ul>
                <li v-for="b in relPreview.blocked" :key="b.code" :data-testid="`blocked-${b.code}`">{{ b.message }}</li>
              </ul>
            </div>
            <div class="banner info" data-testid="release-snapshot-banner">
              <template v-if="relPreview.snapshot">
                Instantané avant modification : la version {{ relPreview.snapshot.app_version }} tourne depuis le
                {{ dateTime(relPreview.snapshot.deployed_at) }} (empreinte <span class="mono">{{ relPreview.snapshot.digest.slice(0, 12) }}</span>).
                Il est figé dans la demande et sert au retour en arrière.
              </template>
              <template v-else>Rien ne tourne encore dans {{ relPreview.environment.name }} : première livraison.</template>
            </div>
            <p class="small">
              Hôte : <strong>{{ relPreview.host?.label || '—' }}</strong>&nbsp;<span v-if="relPreview.host" class="muted">({{ relPreview.host.template }})</span>
              · <SimBadge :label="'Exécution simulée'" :title="relPreview.execution.label" />
              · <span class="badge neutral" :title="relPreview.dns.label">DNS non disponible</span>
            </p>
            <p v-if="relPreview.quality" class="small" data-testid="release-quality">
              Porte de qualité :
              <span class="badge" :class="relPreview.quality.required ? gateTone[relPreview.quality.status] : 'neutral'">{{ relPreview.quality.label }}</span>
              <span v-if="relPreview.quality.verdict" class="muted">
                · {{ relPreview.quality.verdict.source_title }}, analyse du {{ dateTime(relPreview.quality.verdict.scanned_at) }}
              </span>
            </p>

            <h3>Ce qui change dans la définition</h3>
            <CompareTable :rows="relPreview.definition_rows" only-changed testid="release-def-compare" />

            <h3>Valeurs techniques choisies par Rackloom</h3>
            <div class="table-scroll">
              <table data-testid="release-values">
                <thead><tr><th scope="col">Valeur</th><th scope="col">Avant (instantané)</th><th scope="col">Après</th><th scope="col">Choisie par</th><th scope="col">Changement</th></tr></thead>
                <tbody>
                  <tr v-for="v in relPreview.value_rows" :key="v.field" :class="{ changed: v.change !== 'unchanged' }" :data-testid="`value-${v.field}`">
                    <th scope="row">{{ v.label }}</th>
                    <td class="mono small">{{ v.before }}</td>
                    <td class="mono small">{{ v.after }}</td>
                    <td class="small">{{ sourceOf[v.field] || '—' }}</td>
                    <td><span class="badge" :class="changeTone[v.change]">{{ changeLabels[v.change] }}</span></td>
                  </tr>
                </tbody>
              </table>
            </div>

            <h3>Fichiers rendus (lecture seule)</h3>
            <div class="table-scroll">
              <table data-testid="release-files">
                <thead><tr><th scope="col">Fichier</th><th scope="col">Empreinte avant</th><th scope="col">Empreinte après</th><th scope="col">Changement</th><th scope="col"><span class="sr-only">Contenu</span></th></tr></thead>
                <tbody>
                  <tr v-for="f in relPreview.file_rows" :key="f.path">
                    <th scope="row" class="mono small">{{ f.path }}</th>
                    <td class="mono small">{{ f.before_sha256?.slice(0, 12) || '—' }}</td>
                    <td class="mono small">{{ f.after_sha256?.slice(0, 12) || '—' }}</td>
                    <td><span class="badge" :class="changeTone[f.change]">{{ changeLabels[f.change] }}</span></td>
                    <td><button type="button" :data-testid="`show-file-${f.path}`" @click="openFile = openFile === f.path ? null : f.path">{{ openFile === f.path ? 'Masquer' : 'Voir' }}</button></td>
                  </tr>
                </tbody>
              </table>
            </div>
            <pre v-if="openFile" class="file-view" data-testid="release-file-content">{{ relPreview.rendered.files.find((f: any) => f.path === openFile)?.content }}</pre>
            <p class="small muted">Empreinte du rendu : <span class="mono">{{ relPreview.digest }}</span>. C’est elle que l’approbation engage.</p>

            <label for="r-reason" class="q-label reason-label">Motif de la livraison</label>
            <input id="r-reason" v-model="rel.reason" type="text" maxlength="500" placeholder="Ex. : mise en service" data-testid="release-reason">
            <StepCoach
              wizard="release" step="rendu" title="Rendu et instantané" :project="slug" class="step-coach-wide"
              :values="{ environment: rel.environment, reason: rel.reason }"
              :observed="relPreview.blocked.map((b: any) => b.code)"
            />
          </div>

          <div v-else-if="relStep === 2 && relResult" class="banner ok" data-testid="release-created">
            Demande ouverte pour livrer la version {{ relResult.app_version }} :
            <NuxtLink :to="`/demandes/${relResult.change_id}`" data-testid="release-change-link">ouvrir la demande</NuxtLink>
            pour la soumettre au plan et à l’approbation.
          </div>

          <div class="actions wizard-actions">
            <button type="button" :disabled="relStep === 0 || busy" @click="relStep === 2 ? resetRelease() : (relStep -= 1)">
              {{ relStep === 2 ? 'Nouvelle livraison' : 'Précédent' }}
            </button>
            <button v-if="relStep === 0" type="button" class="primary" :disabled="busy || !rel.environment" data-testid="release-preview" @click="previewRelease">
              Calculer le rendu et comparer
            </button>
            <button
              v-else-if="relStep === 1" type="button" class="primary"
              :disabled="busy || !relPreview || relPreview.blocked.length > 0 || !rel.reason.trim()"
              data-testid="release-create" @click="createRelease"
            >Créer la demande de livraison</button>
          </div>
        </section>
      </div>

      <div v-show="tab === 'livraisons'" id="panel-livraisons" role="tabpanel" aria-labelledby="tab-livraisons">
        <section class="card" aria-labelledby="rel-hist-title" data-testid="releases-history">
          <h2 id="rel-hist-title">Livraisons</h2>
          <p v-if="!data.releases.length" class="empty">Aucune livraison.</p>
          <div v-else class="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Date</th><th scope="col">Version</th><th scope="col">Environnement</th><th scope="col">Nom d’hôte</th>
                  <th scope="col">État</th><th scope="col">Empreinte</th><th scope="col">Demande</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in data.releases" :key="r.id" :data-testid="`release-${r.app_version}-${r.state}`">
                  <td class="small">{{ dateTime(r.created_at) }}</td>
                  <td>v{{ r.app_version }}<span v-if="r.rollback_of" class="small muted"> (retour)</span></td>
                  <td>{{ r.environment?.name }}</td>
                  <td class="mono small">{{ r.hostname || '—' }}</td>
                  <td><span class="badge" :class="stateTone[r.state]">{{ r.state_label }}</span> <SimBadge v-if="r.simulated && r.state === 'deployed'" /></td>
                  <td class="mono small">{{ r.rendered_digest.slice(0, 12) }}</td>
                  <td><NuxtLink v-if="r.change_id" :to="`/demandes/${r.change_id}`">Ouvrir</NuxtLink></td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <div v-show="tab === 'versions'" id="panel-versions" role="tabpanel" aria-labelledby="tab-versions">
        <section class="card" aria-labelledby="ver-title" data-testid="app-history">
          <h2 id="ver-title">Historique des versions</h2>
          <div class="table-scroll">
            <table>
              <thead>
                <tr><th scope="col">Version</th><th scope="col">Date</th><th scope="col">Auteur</th><th scope="col">Image</th><th scope="col">Motif</th><th scope="col">Actions</th></tr>
              </thead>
              <tbody>
                <tr v-for="v in data.versions" :key="v.version" :data-testid="`app-version-${v.version}`">
                  <td>{{ v.version }}<span v-if="v.restored_from" class="small muted"> (retour à {{ v.restored_from }})</span></td>
                  <td class="small">{{ dateTime(v.created_at) }}</td>
                  <td>{{ v.author || '—' }}</td>
                  <td class="mono small">{{ v.image }}</td>
                  <td>{{ v.reason }}</td>
                  <td class="actions">
                    <button type="button" :data-testid="`app-open-version-${v.version}`" @click="openVersion(v.version)">Voir les changements</button>
                    <button
                      v-if="data.can_edit && v.version !== data.current?.version" type="button"
                      :data-testid="`app-restore-version-${v.version}`" @click="prepareRestore(v.version)"
                    >Revenir à cette version</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="detail" class="sub" data-testid="app-version-detail">
            <h3>Version {{ detail.version.version }} : changements par rapport à l’instantané précédent</h3>
            <CompareTable :rows="detail.rows" only-changed testid="app-version-compare" />
            <button type="button" @click="detail = null">Fermer</button>
          </div>
          <div v-if="restoring" class="sub" data-testid="app-restore-preview">
            <h3>Revenir à la version {{ restoring.version }}</h3>
            <p class="small muted">
              Instantané avant modification : version {{ restoring.preview.snapshot?.version }}. Le retour crée une nouvelle
              version ; il faudra ensuite la livrer.
            </p>
            <CompareTable :rows="restoring.preview.rows" only-changed testid="app-restore-compare" />
            <label for="app-restore-reason" class="q-label">Motif</label>
            <input id="app-restore-reason" v-model="restoring.reason" type="text" maxlength="500" data-testid="app-restore-reason">
            <div class="actions">
              <button type="button" @click="restoring = null">Annuler</button>
              <button
                type="button" class="primary" :disabled="busy || !restoring.reason.trim() || restoring.preview.changed === 0"
                data-testid="app-restore-confirm" @click="confirmRestore"
              >Confirmer le retour</button>
            </div>
          </div>
        </section>
      </div>

      <div v-if="quality" v-show="tab === 'qualite'" id="panel-qualite" role="tabpanel" aria-labelledby="tab-qualite">
        <section class="card" aria-labelledby="q-title" data-testid="app-quality">
          <h2 id="q-title">Porte de qualité</h2>
          <p class="small muted">
            Verdict de la source d’analyse pour l’empreinte de chaque version. Quand la politique l’exige, une livraison sans
            verdict récent et conforme est bloquée, et la règle d’admission R150 le revérifie au démarrage du job.
          </p>
          <h3>Par environnement (version {{ quality.current_version }})</h3>
          <div class="table-scroll">
            <table data-testid="quality-gates">
              <thead><tr><th scope="col">Environnement</th><th scope="col">Exigée</th><th scope="col">Statut</th><th scope="col">Seuils</th></tr></thead>
              <tbody>
                <tr v-for="g in quality.gates" :key="g.environment" :data-testid="`quality-gate-${g.environment}`">
                  <th scope="row">{{ g.name }}</th>
                  <td>{{ g.gate?.required ? 'Oui' : 'Non' }}</td>
                  <td><span v-if="g.gate" class="badge" :class="g.gate.required ? gateTone[g.gate.status] : 'neutral'">{{ g.gate.label }}</span></td>
                  <td class="small">{{ g.gate?.required ? `${g.gate.gate.max_critical} critique(s), ${g.gate.gate.max_high} haute(s), ${g.gate.gate.max_age_days} j` : '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <h3>Par version</h3>
          <div class="table-scroll">
            <table data-testid="quality-versions">
              <thead>
                <tr>
                  <th scope="col">Version</th><th scope="col">Image</th><th scope="col">Verdict</th><th scope="col">Critiques</th>
                  <th scope="col">Hautes</th><th scope="col">Moyennes</th><th scope="col">Basses</th><th scope="col">Source</th><th scope="col">Reçu le</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="v in quality.versions" :key="v.version" :data-testid="`quality-version-${v.version}`">
                  <th scope="row">v{{ v.version }}</th>
                  <td class="mono small">{{ v.image }}</td>
                  <template v-if="v.verdict">
                    <td><span class="badge" :class="verdictTone[v.verdict.verdict]">{{ v.verdict.verdict_label }}</span> <SimBadge v-if="v.verdict.simulated" /></td>
                    <td>{{ v.verdict.counts.critical }}</td><td>{{ v.verdict.counts.high }}</td><td>{{ v.verdict.counts.medium }}</td><td>{{ v.verdict.counts.low }}</td>
                    <td class="small">{{ v.verdict.source_title }}<span v-if="v.verdict.report_ref" class="mono muted"> · {{ v.verdict.report_ref }}</span></td>
                    <td class="small">{{ dateTime(v.verdict.received_at) }}</td>
                  </template>
                  <td v-else colspan="7" class="muted small">Aucune analyse reçue pour cette empreinte.</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </template>
  </div>
</template>

<style scoped>
.question { padding: 0.85rem 0; border-top: 1px solid var(--border); }
.q-main { min-width: 0; overflow-x: auto; }
.q-main > input, .q-main select { width: 100%; max-width: 100%; }
.q-main input[type='radio'] { width: auto; margin: 0; }
.q-help p { margin: 0 0 0.3rem; }
.checks { border: none; padding: 0; margin: 0.6rem 0 0; display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; }
.edit-table input { width: 100%; min-width: 9rem; }
.grid-main > * { min-width: 0; }
td { overflow-wrap: anywhere; }
thead th { white-space: nowrap; }
.edit-table { margin-bottom: 0.5rem; }
tr.invalid td, input.invalid { box-shadow: inset 3px 0 0 var(--bad); }
.choice-table tr.chosen td { background: var(--surface-2); }
tr.changed th, tr.changed td { background: var(--surface-2); }
.reason-label { margin-top: 1rem; }
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
.secret-cell { display: flex; gap: 0.4rem; }
.secret-cell input { flex: 1; min-width: 0; }
.file-view { max-height: 22rem; overflow: auto; background: var(--surface-2); padding: 0.75rem; border-radius: var(--radius); font-size: 0.85em; }
tr.drift th, tr.drift td { background: var(--bad-soft); }
.cur-kv { grid-template-columns: max-content minmax(0, 1fr); font-size: 0.72rem; }
.cur-kv dd { overflow-wrap: anywhere; }
.cur-actions { margin-top: 0.9rem; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
@media (max-width: 760px) { .question { grid-template-columns: minmax(0, 1fr); } .edit-table input { min-width: 7rem; } }
</style>
