<script setup lang="ts">
// Accès Linux et comptes de service du projet (ADR-0022, vague 3). Trois parcours guidés :
//  1. déclarer qui accède (rôle du projet ou personne membre), à quel niveau, et les comptes de
//     service, puis comparer avec l'instantané avant de publier ;
//  2. appliquer sur une machine : comptes calculés par le serveur, instantané de ce qui est posé,
//     demande approuvée ; un compte sans accès est verrouillé, jamais supprimé ;
//  3. revenir à une version : nouvelle version au contenu de l'ancienne.
// Le serveur revalide tout et refuse identifiant, UID, sudo ou clé fournis (locked_field).
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const errorField = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)

// --- Déclaration -------------------------------------------------------------------------------
const form = reactive<any>({ grants: [] as any[], service_accounts: [] as any[] })
const step = ref(0)
const preview = ref<any | null>(null)
const reason = ref('')
const detail = ref<any | null>(null)
const restoring = ref<any | null>(null)

const schema = computed<any>(() => data.value?.schema || { steps: [], levels: [], roles: [], environments: [], members: [] })
const steps = computed(() => schema.value.steps.map((s: any) => ({ id: s.id, title: s.title })))
const stepId = computed(() => steps.value[step.value]?.id)
const isReview = computed(() => stepId.value === 'verifier')
const levelHelp: Record<string, string> = {
  read: 'Connexion SSH par certificat court, sans sudo.',
  operate: 'En plus : état, journal et redémarrage des services du template (commandes exactes).',
  admin: 'Sudo complet : seulement si la politique de l’environnement l’autorise.',
}

function n(i: string | number): number {
  return Number(i) + 1
}

function fill(decl: any | null) {
  form.grants = (decl?.grants || []).map((g: any) => ({ kind: g.subject.kind, ref: g.subject.ref, level: g.level, environments: [...g.environments] }))
  form.service_accounts = (decl?.service_accounts || []).map((s: any) => ({ ...s, environments: [...s.environments] }))
}

function declaration(): Record<string, any> {
  return {
    grants: form.grants.map((g: any) => ({ subject: { kind: g.kind, ref: g.ref }, level: g.level, environments: g.environments })),
    service_accounts: form.service_accounts.map((s: any) => ({
      name: s.name, purpose: s.purpose, environments: s.environments, data_dir: !!s.data_dir, credential: !!s.credential,
    })),
  }
}

// ADR-0023 : brouillon repris sur un autre appareil et accompagnement de chaque étape.
const draft = useDraft({
  wizard: 'access',
  project: () => slug.value,
  step,
  snapshot: () => JSON.parse(JSON.stringify(form)),
  restore: (d, st) => {
    form.grants = (d.grants || []).map((g: any) => ({ ...g, environments: [...(g.environments || [])] }))
    form.service_accounts = (d.service_accounts || []).map((x: any) => ({ ...x, environments: [...(x.environments || [])] }))
    step.value = Math.min(st, Math.max(0, steps.value.length - 2))
  },
  title: () => 'Déclaration d’accès',
  enabled: () => !!data.value?.can_edit,
})
function applyCoach(field: string, value: any) {
  if (field === 'grants' && value?.subject) {
    form.grants.push({ kind: value.subject.kind, ref: value.subject.ref, level: value.level, environments: [...(value.environments || [])] })
  } else if (field === 'service_accounts' && value?.name) {
    if (!form.service_accounts.some((x: any) => x.name === value.name)) {
      form.service_accounts.push({ name: value.name, purpose: value.purpose, environments: [...(value.environments || [])], data_dir: !!value.data_dir, credential: !!value.credential })
    }
  }
}

function addGrant() {
  form.grants.push({ kind: 'role', ref: 'operator', level: 'read', environments: [] })
}
function addServiceAccount() {
  form.service_accounts.push({ name: '', purpose: '', environments: [], data_dir: false, credential: false })
}
function toggleEnv(list: string[], slugEnv: string) {
  const i = list.indexOf(slugEnv)
  if (i >= 0) list.splice(i, 1)
  else list.push(slugEnv)
}

async function load() {
  data.value = await api.get(`/projects/${slug.value}/linux-access`)
  fill(data.value.current?.declaration || null)
  if (!app.environment) app.environment = data.value.hosts.find((h: any) => h)?.environment || schema.value.environments[0]?.slug || ''
}

// Depuis le plan d’assemblage : un compte de service à vérifier, puis à comparer avec l’instantané.
function applyPrefill() {
  const sa = takePrefill('access', slug.value)?.values?.service_account
  if (!sa?.name || !data.value?.can_edit) return
  if (!form.service_accounts.some((s: any) => s.name === sa.name)) {
    const envs = (sa.environments || []).filter((e: string) => schema.value.environments.some((x: any) => x.slug === e))
    form.service_accounts.push({ name: sa.name, purpose: sa.purpose || '', environments: envs, data_dir: false, credential: false })
  }
  step.value = 1
  notice.value = `Compte ${sa.name} prérempli depuis le plan d’assemblage : vérifiez-le, puis comparez avec l’instantané.`
}

onMounted(async () => {
  try {
    await load()
    applyPrefill()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function stepOfField(field: string | null | undefined): number {
  if ((field || '').startsWith('/service_accounts')) return 1
  return 0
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
    preview.value = await api.post(`/projects/${slug.value}/linux-access/preview`, { declaration: declaration() })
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
    const row = await api.post(`/projects/${slug.value}/linux-access`, {
      declaration: declaration(), reason: reason.value, expected_version: preview.value.snapshot?.version ?? 0,
    })
    reason.value = ''
    preview.value = null
    step.value = 0
    await draft.clear()
    notice.value = row.previous_version
      ? `Version ${row.version} publiée. L’instantané de la version ${row.previous_version} reste consultable et rétablissable. Appliquez-la machine par machine.`
      : `Version ${row.version} publiée. Appliquez-la machine par machine.`
    await load()
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot') {
      preview.value = await api.post(`/projects/${slug.value}/linux-access/preview`, { declaration: declaration() }).catch(() => null)
    }
  } finally {
    busy.value = false
  }
}

async function openVersion(v: number) {
  try {
    detail.value = await api.get(`/projects/${slug.value}/linux-access/versions/${v}`)
  } catch (e) {
    error.value = errorText(e)
  }
}

async function prepareRestore(v: number) {
  error.value = null
  try {
    const old = await api.get(`/projects/${slug.value}/linux-access/versions/${v}`)
    const cmp = await api.post(`/projects/${slug.value}/linux-access/preview`, { declaration: old.version.declaration })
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
    const row = await api.post(`/projects/${slug.value}/linux-access/restore`, {
      version: restoring.value.version, reason: restoring.value.reason, expected_version: restoring.value.preview.snapshot?.version ?? 0,
    })
    notice.value = `Version ${restoring.value.version} rétablie : nouvelle version ${row.version}. Appliquez-la pour qu’elle soit posée.`
    restoring.value = null
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

// --- Secrets des comptes de service ------------------------------------------------------------
const credValues = reactive<Record<string, string>>({})
async function seal(name: string) {
  busy.value = true
  error.value = null
  try {
    const r = await api.put(`/projects/${slug.value}/linux-access/credentials/${name}`, { value: credValues[name] || '' })
    credValues[name] = ''
    notice.value = r.replaced ? `Secret de ${name} remplacé et scellé.` : `Secret de ${name} scellé.`
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

// --- Application sur une machine ---------------------------------------------------------------
const appSteps = [
  { id: 'machine', title: 'Machine' },
  { id: 'comptes', title: 'Comptes et instantané' },
  { id: 'demande', title: 'Demande' },
]
const appStep = ref(0)
const app = reactive<any>({ environment: '', host: '', reason: '' })
const appPreview = ref<any | null>(null)
const appResult = ref<any | null>(null)
const openFile = ref<string | null>(null)
const envHosts = computed(() => (data.value?.hosts || []).filter((h: any) => h.environment === app.environment))

async function previewApply() {
  busy.value = true
  error.value = null
  try {
    appPreview.value = await api.post(`/projects/${slug.value}/linux-access/apply-preview`, {
      environment: app.environment, ...(app.host ? { host_deployment_id: app.host } : {}),
    })
    if (!app.host && appPreview.value.host) app.host = appPreview.value.host.deployment_id
    appStep.value = 1
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function createApply() {
  if (!appPreview.value) return
  busy.value = true
  error.value = null
  try {
    appResult.value = await api.post(`/projects/${slug.value}/linux-access/applies`, {
      environment: app.environment,
      host_deployment_id: app.host || appPreview.value.host?.deployment_id,
      reason: app.reason,
      expected_digest: appPreview.value.digest,
    })
    appStep.value = 2
    await load()
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot') await previewApply()
  } finally {
    busy.value = false
  }
}

function startApply(h: any) {
  app.environment = h.environment
  app.host = h.deployment_id
  app.reason = ''
  appStep.value = 0
  appPreview.value = null
  appResult.value = null
  document.getElementById('apply-title')?.scrollIntoView({ behavior: 'smooth' })
}

function resetApply() {
  appStep.value = 0
  appPreview.value = null
  appResult.value = null
  app.reason = ''
}

const changeLabels: Record<string, string> = {
  added: 'Ajouté', removed: 'Retiré', modified: 'Modifié', unchanged: 'Inchangé', locked: 'Verrouillé', unlocked: 'Déverrouillé',
}
const changeTone: Record<string, string> = { added: 'ok', removed: 'bad', modified: 'warn', unchanged: 'neutral', locked: 'bad', unlocked: 'ok' }
const stateTone: Record<string, string> = { planned: 'info', approved: 'info', applied: 'ok', failed: 'bad', cancelled: 'neutral', superseded: 'neutral' }
const sudoLabels: Record<string, string> = { none: 'Aucun', operate: 'Exploitation (commandes exactes)', admin: 'Complet' }
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Accès Linux
        </div>
        <h1>Accès Linux et comptes de service</h1>
        <p class="small muted">
          Qui se connecte aux machines du projet, avec quels droits, et quels comptes de service elles portent.
          Les identifiants viennent de l’annuaire ; Rackloom choisit UID, groupes, sudo et principaux SSH.
        </p>
      </div>
    </div>

    <div v-if="error" class="banner bad" role="alert" data-testid="access-error">{{ error }}</div>
    <DraftBanner :draft="draft" :steps="steps" />
    <div v-if="notice" class="banner ok" role="status" data-testid="access-notice">{{ notice }}</div>

    <section class="card" aria-labelledby="hosts-title" data-testid="access-hosts">
      <h2 id="hosts-title">Machines du projet</h2>
      <p v-if="data && !data.hosts.length" class="empty">Aucune machine active dans ce projet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Environnement</th><th scope="col">Machine</th><th scope="col">Template</th>
              <th scope="col">Version d’accès posée</th><th scope="col">Comptes actifs</th><th scope="col">Verrouillés</th>
              <th scope="col">Demande en cours</th><th scope="col"><span class="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="h in data?.hosts || []" :key="h.deployment_id" :data-testid="`access-host-${h.label}`">
              <td>{{ h.environment_name }}</td>
              <td class="mono small">{{ h.label }}</td>
              <td class="small">{{ h.template }}</td>
              <td>
                <template v-if="h.applied_version">v{{ h.applied_version }} <SimBadge /></template>
                <span v-else class="badge neutral">Jamais appliquée</span>
              </td>
              <td>{{ h.accounts_active }}</td>
              <td>{{ h.accounts_locked }}</td>
              <td><NuxtLink v-if="h.pending_change_id" :to="`/demandes/${h.pending_change_id}`">Ouvrir</NuxtLink><span v-else class="muted">—</span></td>
              <td><button v-if="data?.current" type="button" :data-testid="`access-apply-${h.label}`" @click="startApply(h)">Appliquer</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div>
      <section class="card" aria-labelledby="decl-title" data-testid="access-wizard">
        <h2 id="decl-title">{{ data?.current ? 'Modifier la déclaration' : 'Assistant de déclaration' }}</h2>
        <p v-if="data && !data.can_edit" class="banner info">
          Lecture seule : le référent, les opérateurs et les administrateurs du projet modifient les accès.
        </p>
        <template v-if="data?.can_edit && steps.length">
          <WizardSteps :steps="steps" :current="step" label="Étapes de la déclaration" @go="i => (step = i)" />

          <div v-if="!isReview" :data-testid="`access-step-${stepId}`">
            <div class="question">
              <div class="q-main">
                <template v-if="stepId === 'personnes'">
                  <div class="table-scroll">
                    <table class="edit-table" data-testid="access-grants">
                      <thead>
                        <tr>
                          <th scope="col">Qui</th><th scope="col">Niveau</th><th scope="col">Environnements</th>
                          <th scope="col"><span class="sr-only">Retirer</span></th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="(g, i) in form.grants" :key="i" :class="{ invalid: errorField?.startsWith(`/grants/${i}`) }">
                          <td>
                            <select v-model="g.kind" :aria-label="`Type de sujet ${n(i)}`" :data-testid="`grant-kind-${i}`" @change="g.ref = g.kind === 'role' ? 'operator' : (schema.members[0]?.email || '')">
                              <option value="role">Rôle du projet</option>
                              <option value="user">Personne</option>
                            </select>
                            <select v-if="g.kind === 'role'" v-model="g.ref" :aria-label="`Rôle ${n(i)}`" :data-testid="`grant-ref-${i}`">
                              <option v-for="r in schema.roles" :key="r.value" :value="r.value">{{ r.label }}</option>
                            </select>
                            <select v-else v-model="g.ref" :aria-label="`Personne ${n(i)}`" :data-testid="`grant-ref-${i}`">
                              <option v-for="m in schema.members" :key="m.email" :value="m.email">{{ m.display_name }} ({{ m.email }})</option>
                            </select>
                          </td>
                          <td>
                            <select v-model="g.level" :aria-label="`Niveau ${n(i)}`" :data-testid="`grant-level-${i}`">
                              <option v-for="l in schema.levels" :key="l.value" :value="l.value">{{ l.label }}</option>
                            </select>
                          </td>
                          <td>
                            <fieldset class="env-checks">
                              <legend class="sr-only">Environnements de l’accès {{ n(i) }}</legend>
                              <label v-for="e in schema.environments" :key="e.slug" class="check">
                                <input type="checkbox" :checked="g.environments.includes(e.slug)" :data-testid="`grant-env-${i}-${e.slug}`" @change="toggleEnv(g.environments, e.slug)">
                                {{ e.name }}
                              </label>
                            </fieldset>
                            <span v-if="!g.environments.length" class="small muted">Tous sauf production</span>
                          </td>
                          <td><button type="button" :aria-label="`Retirer l’accès ${n(i)}`" @click="form.grants.splice(i, 1)">Retirer</button></td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <button type="button" data-testid="grant-add" @click="addGrant">Ajouter un accès</button>
                  <div class="table-scroll">
                    <table class="level-table">
                      <thead><tr><th scope="col">Niveau</th><th scope="col">Ce que cela donne sur la machine</th></tr></thead>
                      <tbody>
                        <tr v-for="l in schema.levels" :key="l.value"><th scope="row">{{ l.label }}</th><td class="small">{{ levelHelp[l.value] }}</td></tr>
                      </tbody>
                    </table>
                  </div>
                </template>

                <template v-else-if="stepId === 'services'">
                  <div class="table-scroll">
                    <table class="edit-table" data-testid="access-service-accounts">
                      <thead>
                        <tr>
                          <th scope="col">Nom</th><th scope="col">Usage</th><th scope="col">Environnements</th>
                          <th scope="col">Données</th><th scope="col">Secret scellé</th><th scope="col"><span class="sr-only">Retirer</span></th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="(s, i) in form.service_accounts" :key="i" :class="{ invalid: errorField?.startsWith(`/service_accounts/${i}`) }">
                          <td><input v-model="s.name" type="text" class="mono" maxlength="16" placeholder="sauvegarde" :aria-label="`Nom du compte ${n(i)}`" :data-testid="`sa-name-${i}`"></td>
                          <td><input v-model="s.purpose" type="text" maxlength="120" :aria-label="`Usage du compte ${n(i)}`" :data-testid="`sa-purpose-${i}`"></td>
                          <td>
                            <fieldset class="env-checks">
                              <legend class="sr-only">Environnements du compte {{ n(i) }}</legend>
                              <label v-for="e in schema.environments" :key="e.slug" class="check">
                                <input type="checkbox" :checked="s.environments.includes(e.slug)" @change="toggleEnv(s.environments, e.slug)">
                                {{ e.name }}
                              </label>
                            </fieldset>
                          </td>
                          <td><input v-model="s.data_dir" type="checkbox" :aria-label="`Répertoire de données ${n(i)}`" :data-testid="`sa-data-${i}`"></td>
                          <td><input v-model="s.credential" type="checkbox" :aria-label="`Secret scellé ${n(i)}`" :data-testid="`sa-credential-${i}`"></td>
                          <td><button type="button" :aria-label="`Retirer le compte ${n(i)}`" @click="form.service_accounts.splice(i, 1)">Retirer</button></td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <button type="button" data-testid="sa-add" @click="addServiceAccount">Déclarer un compte de service</button>
                  <p class="small muted">Identifiant posé : <span class="mono">svc-{{ data.project.code }}-&lt;nom&gt;</span>, sans shell, sans SSH, sans sudo.</p>
                </template>
              </div>
              <StepCoach
                wizard="access" :step="stepId || 'personnes'" :title="steps[step]?.title" :project="slug"
                :help="schema.steps[step]?.help" :values="declaration()" @apply="applyCoach"
              />
            </div>
          </div>

          <div v-else data-testid="access-step-verifier">
            <template v-if="preview">
              <div class="banner info" data-testid="access-snapshot-banner">
                <template v-if="preview.snapshot">
                  Instantané avant modification : version {{ preview.snapshot.version }} du {{ dateTime(preview.snapshot.created_at) }},
                  empreinte <span class="mono">{{ preview.snapshot.digest.slice(0, 12) }}</span>. Il reste consultable et rétablissable.
                </template>
                <template v-else>Première déclaration d’accès : aucun instantané antérieur.</template>
              </div>
              <p><strong>{{ preview.changed }}</strong> ligne(s) modifiée(s). Publier ne touche aucune machine.</p>
              <CompareTable :rows="preview.rows" testid="access-compare" />
              <label for="access-reason" class="q-label reason-label">Motif de la modification</label>
              <input id="access-reason" v-model="reason" type="text" maxlength="500" placeholder="Ex. : arrivée de l’équipe d’exploitation" data-testid="access-reason">
            </template>
            <StepCoach wizard="access" step="verifier" title="Vérifier et publier" :project="slug" :values="declaration()" class="step-coach-wide" />
          </div>

          <div class="actions wizard-actions">
            <DraftStatus :draft="draft" />
            <button type="button" :disabled="step === 0 || busy" data-testid="access-prev" @click="step -= 1">Précédent</button>
            <button v-if="!isReview" type="button" class="primary" :disabled="busy" data-testid="access-next" @click="next">
              {{ step === steps.length - 2 ? 'Comparer avec la version actuelle' : 'Suivant' }}
            </button>
            <button
              v-else type="button" class="primary" :disabled="busy || !preview || !reason.trim() || preview.changed === 0"
              data-testid="access-publish" @click="publish"
            >Publier la nouvelle version</button>
          </div>
        </template>
      </section>

      <div class="grid-2">
        <section class="card" aria-labelledby="cur-title" data-testid="access-current">
          <h2 id="cur-title">Déclaration en vigueur</h2>
          <p v-if="!data?.current" class="empty">Aucune déclaration publiée.</p>
          <template v-else>
            <p class="small muted">Version {{ data.current.version }} · {{ dateTime(data.current.created_at) }} · {{ data.current.author || '—' }}</p>
            <div class="table-scroll">
              <table>
                <thead><tr><th scope="col">Qui</th><th scope="col">Niveau</th><th scope="col">Où</th></tr></thead>
                <tbody>
                  <tr v-for="g in data.current.grants" :key="g.key"><th scope="row">{{ g.subject }}</th><td>{{ g.level_label }}</td><td class="small">{{ g.environments }}</td></tr>
                </tbody>
              </table>
            </div>
            <div v-if="data.current.service_accounts.length" class="table-scroll">
              <table>
                <thead><tr><th scope="col">Compte de service</th><th scope="col">Usage</th><th scope="col">Où</th></tr></thead>
                <tbody>
                  <tr v-for="s in data.current.service_accounts" :key="s.key"><th scope="row" class="mono">{{ s.name }}</th><td class="small">{{ s.purpose }}</td><td class="small">{{ s.environments }}</td></tr>
                </tbody>
              </table>
            </div>
          </template>
        </section>

        <section class="card" aria-labelledby="cred-title" data-testid="access-credentials">
          <h2 id="cred-title">Secrets des comptes de service</h2>
          <p class="small muted">Une valeur scellée n’est jamais relue ni réaffichée ; seul le worker la dépose, lisible par le compte seul.</p>
          <p v-if="!data?.credentials?.length" class="empty">Aucun secret attendu.</p>
          <div v-else class="table-scroll">
            <table>
              <thead><tr><th scope="col">Compte</th><th scope="col">État</th><th v-if="data.can_edit" scope="col">Nouvelle valeur</th></tr></thead>
              <tbody>
                <tr v-for="c in data.credentials" :key="c.name" :data-testid="`cred-${c.name}`">
                  <th scope="row" class="mono">{{ c.name }}</th>
                  <td><span class="badge" :class="c.present ? 'ok' : 'warn'">{{ c.present ? 'Scellé' : 'Manquant' }}</span></td>
                  <td v-if="data.can_edit" class="secret-cell">
                    <input v-model="credValues[c.name]" type="password" autocomplete="new-password" :aria-label="`Secret de ${c.name}`" :data-testid="`cred-input-${c.name}`">
                    <button type="button" :disabled="busy || !credValues[c.name]" :data-testid="`cred-seal-${c.name}`" @click="seal(c.name)">Sceller</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>

    <section v-if="data?.current" class="card" aria-labelledby="apply-title" data-testid="apply-wizard">
      <h2 id="apply-title">Appliquer sur une machine</h2>
      <WizardSteps :steps="appSteps" :current="appStep" label="Étapes de l’application" @go="i => (appStep = i)" />

      <div v-if="appStep === 0" class="question" data-testid="apply-step-machine">
        <div class="q-main">
          <label for="ap-env" class="q-label">Environnement</label>
          <select id="ap-env" v-model="app.environment" data-testid="apply-env" @change="app.host = ''">
            <option v-for="e in schema.environments" :key="e.slug" :value="e.slug">{{ e.name }}</option>
          </select>
          <label for="ap-host" class="q-label">Machine</label>
          <select id="ap-host" v-model="app.host" data-testid="apply-host">
            <option value="">{{ envHosts.length === 1 ? envHosts[0].label : 'Choisir…' }}</option>
            <option v-for="h in envHosts" :key="h.deployment_id" :value="h.deployment_id">{{ h.label }} ({{ h.template }})</option>
          </select>
        </div>
        <StepCoach
          wizard="access_apply" step="machine" title="Machine" :project="slug"
          :help="`Rackloom calcule les comptes de la version ${data.current.version} pour cette machine et les compare à ce qui y est posé. Rien n’est écrit avant la demande, rien n’est posé avant l’approbation.`"
        />
      </div>

      <div v-else-if="appStep === 1 && appPreview" data-testid="apply-step-comptes">
        <div v-if="appPreview.blocked.length" class="banner bad" role="alert" data-testid="apply-blocked">
          <p><strong>Application bloquée</strong> : corrigez d’abord ces points.</p>
          <ul><li v-for="b in appPreview.blocked" :key="b.code + (b.field || '')" :data-testid="`apply-blocked-${b.code}`">{{ b.message }}</li></ul>
        </div>
        <div v-if="appPreview.notices.length" class="banner warn" data-testid="apply-notices">
          <ul><li v-for="(m, i) in appPreview.notices" :key="i">{{ m }}</li></ul>
        </div>
        <div class="banner info" data-testid="apply-snapshot-banner">
          <template v-if="appPreview.snapshot">
            Instantané avant modification : la version {{ appPreview.snapshot.access_version }} est posée depuis le
            {{ dateTime(appPreview.snapshot.applied_at) }} (empreinte <span class="mono">{{ appPreview.snapshot.digest.slice(0, 12) }}</span>).
            Elle est figée dans la demande.
          </template>
          <template v-else>Aucun accès encore posé par Rackloom sur cette machine : première application.</template>
        </div>
        <p class="small">
          Machine : <strong>{{ appPreview.host?.label || '—' }}</strong>&nbsp;<span v-if="appPreview.host" class="muted">({{ appPreview.host.template }})</span>
          · <SimBadge :label="'Pose simulée'" :title="appPreview.execution.label" />
          · <span class="badge neutral" :title="appPreview.certificates.label">Certificats personnels non disponibles</span>
        </p>

        <h3>Comptes calculés par Rackloom</h3>
        <div class="table-scroll">
          <table data-testid="apply-accounts">
            <thead>
              <tr>
                <th scope="col">Identifiant</th><th scope="col">Personne ou usage</th><th scope="col">Origine</th>
                <th scope="col">Avant (instantané)</th><th scope="col">Après</th><th scope="col">Sudo</th>
                <th scope="col">Principal SSH</th><th scope="col">Pourquoi</th><th scope="col">Changement</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="a in appPreview.account_rows" :key="a.login" :class="{ changed: a.change !== 'unchanged' }" :data-testid="`account-${a.login}`">
                <th scope="row" class="mono">{{ a.login }}<div class="small muted">UID {{ a.uid }}</div></th>
                <td>{{ a.display }}</td>
                <td class="small">{{ a.origin_label }}</td>
                <td>{{ a.before }}</td>
                <td>{{ a.after }}</td>
                <td class="small">{{ sudoLabels[a.sudo] || a.sudo }}</td>
                <td class="mono small">{{ a.principals.join(', ') || '—' }}</td>
                <td class="small">{{ a.via.join(' ; ') }}</td>
                <td><span class="badge" :class="changeTone[a.change]">{{ changeLabels[a.change] }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>

        <h3>Ce qui change dans la déclaration</h3>
        <CompareTable :rows="appPreview.declaration_rows" only-changed testid="apply-decl-compare" />

        <h3>Fichiers rendus (lecture seule)</h3>
        <div class="table-scroll">
          <table data-testid="apply-files">
            <thead><tr><th scope="col">Fichier</th><th scope="col">Empreinte avant</th><th scope="col">Empreinte après</th><th scope="col">Changement</th><th scope="col"><span class="sr-only">Contenu</span></th></tr></thead>
            <tbody>
              <tr v-for="f in appPreview.file_rows" :key="f.path">
                <th scope="row" class="mono small">{{ f.path }}</th>
                <td class="mono small">{{ f.before_sha256?.slice(0, 12) || '—' }}</td>
                <td class="mono small">{{ f.after_sha256?.slice(0, 12) || '—' }}</td>
                <td><span class="badge" :class="changeTone[f.change]">{{ changeLabels[f.change] }}</span></td>
                <td><button type="button" :data-testid="`apply-show-${f.path}`" @click="openFile = openFile === f.path ? null : f.path">{{ openFile === f.path ? 'Masquer' : 'Voir' }}</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <pre v-if="openFile" class="file-view" data-testid="apply-file-content">{{ appPreview.rendered.files.find((f: any) => f.path === openFile)?.content }}</pre>
        <p class="small muted">Empreinte du rendu : <span class="mono">{{ appPreview.digest }}</span>. C’est elle que l’approbation engage.</p>

        <label for="ap-reason" class="q-label reason-label">Motif de l’application</label>
        <input id="ap-reason" v-model="app.reason" type="text" maxlength="500" placeholder="Ex. : accès de l’équipe d’exploitation" data-testid="apply-reason">
        <StepCoach
          wizard="access_apply" step="comptes" title="Comptes et instantané" :project="slug" class="step-coach-wide"
          :values="{ reason: app.reason }" :observed="appPreview.blocked.map((b: any) => b.code)"
          @apply="(f: string, v: any) => { if (f === 'reason') app.reason = v }"
        />
      </div>

      <div v-else-if="appStep === 2 && appResult" class="banner ok" data-testid="apply-created">
        Demande ouverte pour poser la version {{ appResult.access_version }} :
        <NuxtLink :to="`/demandes/${appResult.change_id}`" data-testid="apply-change-link">ouvrir la demande</NuxtLink>
        pour la soumettre au plan et à l’approbation.
      </div>

      <div class="actions wizard-actions">
        <button type="button" :disabled="appStep === 0 || busy" @click="appStep === 2 ? resetApply() : (appStep -= 1)">
          {{ appStep === 2 ? 'Nouvelle application' : 'Précédent' }}
        </button>
        <button v-if="appStep === 0" type="button" class="primary" :disabled="busy || !app.environment" data-testid="apply-preview" @click="previewApply">
          Calculer les comptes et comparer
        </button>
        <button
          v-else-if="appStep === 1" type="button" class="primary"
          :disabled="busy || !appPreview || appPreview.blocked.length > 0 || !app.reason.trim()"
          data-testid="apply-create" @click="createApply"
        >Créer la demande</button>
      </div>
    </section>

    <section v-if="data" class="card" aria-labelledby="ap-hist-title" data-testid="applies-history">
      <h2 id="ap-hist-title">Applications</h2>
      <p v-if="!data.applies.length" class="empty">Aucune application.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Date</th><th scope="col">Version</th><th scope="col">Environnement</th><th scope="col">Machine</th>
              <th scope="col">Comptes actifs / verrouillés</th><th scope="col">État</th><th scope="col">Empreinte</th><th scope="col">Demande</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="a in data.applies" :key="a.id" :data-testid="`apply-${a.access_version}-${a.state}`">
              <td class="small">{{ dateTime(a.created_at) }}</td>
              <td>v{{ a.access_version }}</td>
              <td>{{ a.environment?.name }}</td>
              <td class="mono small">{{ a.host?.label || '—' }}</td>
              <td>{{ a.accounts_active }} / {{ a.accounts_locked }}</td>
              <td><span class="badge" :class="stateTone[a.state]">{{ a.state_label }}</span> <SimBadge v-if="a.simulated && a.state === 'applied'" /></td>
              <td class="mono small">{{ a.rendered_digest.slice(0, 12) }}</td>
              <td><NuxtLink v-if="a.change_id" :to="`/demandes/${a.change_id}`">Ouvrir</NuxtLink></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="data?.versions?.length" class="card" aria-labelledby="ver-title" data-testid="access-history">
      <h2 id="ver-title">Historique des versions</h2>
      <div class="table-scroll">
        <table>
          <thead>
            <tr><th scope="col">Version</th><th scope="col">Date</th><th scope="col">Auteur</th><th scope="col">Accès / comptes</th><th scope="col">Motif</th><th scope="col">Actions</th></tr>
          </thead>
          <tbody>
            <tr v-for="v in data.versions" :key="v.version" :data-testid="`access-version-${v.version}`">
              <td>{{ v.version }}<span v-if="v.restored_from" class="small muted"> (retour à {{ v.restored_from }})</span></td>
              <td class="small">{{ dateTime(v.created_at) }}</td>
              <td>{{ v.author || '—' }}</td>
              <td>{{ v.grants }} / {{ v.service_accounts }}</td>
              <td>{{ v.reason }}</td>
              <td class="actions">
                <button type="button" :data-testid="`access-open-version-${v.version}`" @click="openVersion(v.version)">Voir les changements</button>
                <button
                  v-if="data.can_edit && v.version !== data.current?.version" type="button"
                  :data-testid="`access-restore-version-${v.version}`" @click="prepareRestore(v.version)"
                >Revenir à cette version</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="detail" class="sub" data-testid="access-version-detail">
        <h3>Version {{ detail.version.version }} : changements par rapport à l’instantané précédent</h3>
        <CompareTable :rows="detail.rows" only-changed testid="access-version-compare" />
        <button type="button" @click="detail = null">Fermer</button>
      </div>
      <div v-if="restoring" class="sub" data-testid="access-restore-preview">
        <h3>Revenir à la version {{ restoring.version }}</h3>
        <p class="small muted">Instantané avant modification : version {{ restoring.preview.snapshot?.version }}. Le retour crée une nouvelle version ; il faudra ensuite l’appliquer.</p>
        <CompareTable :rows="restoring.preview.rows" only-changed testid="access-restore-compare" />
        <label for="access-restore-reason" class="q-label">Motif</label>
        <input id="access-restore-reason" v-model="restoring.reason" type="text" maxlength="500" data-testid="access-restore-reason">
        <div class="actions">
          <button type="button" @click="restoring = null">Annuler</button>
          <button
            type="button" class="primary" :disabled="busy || !restoring.reason.trim() || restoring.preview.changed === 0"
            data-testid="access-restore-confirm" @click="confirmRestore"
          >Confirmer le retour</button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.question { padding: 0.85rem 0; border-top: 1px solid var(--border); }
.q-main { min-width: 0; overflow-x: auto; }
.q-main > select, .q-main > input { width: 100%; max-width: 100%; }
.edit-table { margin-bottom: 0.5rem; }
.edit-table select { display: block; width: 100%; min-width: 8rem; margin-bottom: 0.25rem; }
.edit-table input[type='text'] { width: 100%; min-width: 7rem; }
.env-checks { border: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 0.2rem 0.6rem; }
.check { display: inline-flex; align-items: center; gap: 0.3rem; white-space: nowrap; }
.level-table { margin-top: 1rem; }
.grid-2 > * { min-width: 0; }
.edit-table td:last-child { width: 1%; white-space: nowrap; }
td { overflow-wrap: anywhere; }
thead th { white-space: nowrap; }
tr.invalid td { box-shadow: inset 3px 0 0 var(--bad); }
tr.changed th, tr.changed td { background: var(--surface-2); }
.reason-label { margin-top: 1rem; }
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
.secret-cell { display: flex; gap: 0.4rem; }
.secret-cell input { flex: 1; min-width: 0; }
.file-view { max-height: 22rem; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; background: var(--surface-2); padding: 0.75rem; border-radius: var(--radius); font-size: 0.85em; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
td button { white-space: nowrap; }
@media (max-width: 760px) {
  .question { grid-template-columns: minmax(0, 1fr); }
  .card { overflow-x: auto; }
  table { min-width: 34rem; }
  td { overflow-wrap: normal; }
}
</style>
