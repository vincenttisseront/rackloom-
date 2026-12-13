<script setup lang="ts">
// Administration › Découverte des conteneurs (ADR-0024). Rackloom se connecte en SSH, en lecture seule, aux
// machines Linux pour lister les conteneurs Docker et les pods Kubernetes. Le compte posé sur chaque machine
// n'a ni mot de passe ni clé fixe : il n'accepte qu'un certificat de 15 minutes signé par Rackloom, et sa
// connexion est forcée sur un script de lecture. ADR-0025 : le coffre ajoute des comptes existants des machines,
// avec mot de passe ou clé privée, scellés à la saisie et jamais réaffichés ; un compte par défaut sert à toutes les
// machines et un autre compte peut être affecté à certaines. Toute écriture ici demande une réauthentification.
import { StepUpCancelled } from '~/composables/useStepUp'

interface Check { label: string; ok: boolean; detail: string | null }
interface Job {
  id: string; state: string; mode: string; scheduled: boolean; created_at: string | null; finished_at: string | null
  message: string | null; counts: Record<string, number> | null; checks: Check[] | null
  target: { id: string; address: string; status: string; status_label: string } | null
}
interface Target {
  id: string; address: string; port: number; name: string; source: 'vcenter' | 'manual'; guest_os: string | null
  enabled: boolean; status: string; status_label: string; status_tone: string; status_detail: string | null
  confirmed_fingerprint: string | null; seen_fingerprint: string | null; hostname: string | null
  docker: { present: boolean; version?: string | null; containers?: number; running?: number; error?: string } | null
  kubernetes: { present: boolean; version?: string | null; pods?: number; running?: number; namespaces?: number; error?: string } | null
  last_run_at: string | null; last_ok_at: string | null; projects: { slug: string; name: string }[]
  account_id: string | null; account_name: string | null
}
interface Account {
  id: string; name: string; username: string; auth: 'certificate' | 'password' | 'key'; auth_label: string
  elevation: 'none' | 'sudo' | 'sudo_password'; elevation_label: string | null; public_key: string | null
  public_fingerprint: string | null; is_default: boolean; targets: number; usable: boolean
  secret_sealed_at: string | null
}
interface Workload {
  id: string; runtime: 'docker' | 'kubernetes'; namespace: string | null; name: string; image: string | null
  image_digest: string | null; state: string; status_text: string | null; restarts: number | null; health: string | null
  ports: string | null; owner: string | null; node: string | null; observed_at: string | null
  import: null | { slug: string; title: string; image: string | null; container_port: number | null }
}
interface View {
  account: string
  accounts: Account[]
  default_account_id: string | null
  has_account: boolean
  auth_labels: Record<string, string>
  elevation_labels: Record<string, string>
  ca: { public_key: string; fingerprint: string } | null
  settings: { interval_minutes: number; include_vcenter_linux: boolean; choices: number[] }
  relay: boolean
  vcenter_configured: boolean
  targets: Target[]
  counts: Record<string, number>
  totals: Record<string, { total: number; running: number }>
  running: Job | null
  last_cycle: Job | null
  last_test: Job | null
  next_run_at: string | null
}

const api = useApi()
const { guarded } = useStepUp()
const view = ref<View | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const form = reactive({ address: '', name: '' })
const accountForm = reactive({ name: '', username: '', auth: 'password' as 'password' | 'key', elevation: 'sudo', secret: '', isDefault: false })
const showSecret = ref(false)
const picked = ref<string[]>([])
const bulkAccount = ref('')
const fieldErrors = reactive<Record<string, string>>({})
const selected = ref<string[]>([])
const testTarget = ref('')
const interval = ref(60)
const detail = ref<{ target: Target; workloads: Workload[] } | null>(null)
const projects = ref<{ slug: string; name: string }[]>([])
const importFor = ref<Workload | null>(null)
const importProject = ref('')
let timer: ReturnType<typeof setTimeout> | null = null

const ACTIVE = ['queued', 'leased', 'running']
const JOB_STATE: Record<string, { label: string; tone: string }> = {
  queued: { label: 'en file', tone: 'info' }, leased: { label: 'en cours', tone: 'info' },
  running: { label: 'en cours', tone: 'info' }, succeeded: { label: 'terminée', tone: 'ok' },
  failed: { label: 'échec', tone: 'bad' }, blocked: { label: 'bloquée', tone: 'warn' },
  cancelled: { label: 'annulée', tone: 'neutral' }, uncertain: { label: 'incertaine', tone: 'warn' },
}
const STATE_LABEL: Record<string, string> = {
  running: 'En marche', exited: 'Arrêté', restarting: 'Redémarre', paused: 'En pause', created: 'Créé',
  dead: 'Hors service', pending: 'En attente', succeeded: 'Terminé', failed: 'En échec', unknown: 'Inconnu',
}

function intervalLabel(m: number) {
  if (!m) return 'Manuelle uniquement'
  if (m < 60) return `Toutes les ${m} minutes`
  if (m === 60) return 'Toutes les heures'
  if (m === 1440) return 'Une fois par jour'
  return `Toutes les ${m / 60} heures`
}

const enabledTargets = computed(() => (view.value?.targets || []).filter((t) => t.enabled))
const toConfirm = computed(() => enabledTargets.value.filter((t) => t.seen_fingerprint))
const testable = computed(() => enabledTargets.value.filter((t) => t.confirmed_fingerprint))
const working = computed(() => Boolean(view.value?.running && ACTIVE.includes(view.value.running.state)))
const testing = computed(() => Boolean(view.value?.last_test && ACTIVE.includes(view.value.last_test.state)))
const vaultAccounts = computed(() => (view.value?.accounts || []).filter((a) => a.auth !== 'certificate'))
const certificate = computed(() => (view.value?.accounts || []).find((a) => a.auth === 'certificate') || null)
const defaultAccount = computed(() => (view.value?.accounts || []).find((a) => a.is_default) || null)
const steps = computed(() => [
  { label: 'Compte par défaut', done: Boolean(view.value?.has_account) },
  { label: 'Machines', done: enabledTargets.value.length > 0 },
  { label: 'Clés d’hôte confirmées', done: testable.value.length > 0 && toConfirm.value.length === 0 },
  { label: 'Connexion testée', done: view.value?.last_test?.target?.status === 'ok' },
  { label: 'Découverte automatique', done: Boolean(view.value?.next_run_at || view.value?.last_cycle) },
])
const installCommand = 'sudo sh rackloom-discover-setup.sh'

function fill(v: View) {
  view.value = v
  interval.value = v.settings.interval_minutes
  selected.value = selected.value.filter((id) => v.targets.some((t) => t.id === id && t.seen_fingerprint))
  picked.value = picked.value.filter((id) => v.targets.some((t) => t.id === id))
  if (!testTarget.value || !v.targets.some((t) => t.id === testTarget.value)) {
    testTarget.value = v.targets.find((t) => t.enabled && t.confirmed_fingerprint)?.id || ''
  }
}

async function load() {
  fill(await api.get<View>('/admin/discovery'))
  poll()
}

function poll() {
  if (timer) clearTimeout(timer)
  if (working.value || testing.value) timer = setTimeout(() => load().catch(() => {}), 2000)
}

onMounted(async () => {
  try {
    await load()
    projects.value = (await api.get<any[]>('/projects')).map((p) => ({ slug: p.slug, name: p.name }))
  } catch (e) {
    error.value = errorText(e)
  }
})
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })

function clear() {
  error.value = null
  notice.value = null
  for (const k of Object.keys(fieldErrors)) delete fieldErrors[k]
}

async function act(label: string, fn: () => Promise<View>, done?: string, guard = true) {
  clear()
  busy.value = true
  try {
    const v = guard ? await guarded(label, fn) : await fn()
    fill(v)
    if (done) notice.value = done
    poll()
    return v
  } catch (e) {
    if (e instanceof StepUpCancelled) return null
    if (e instanceof ApiError && e.field) fieldErrors[e.field.replace(/^\//, '')] = e.message
    else error.value = errorText(e)
    return null
  } finally {
    busy.value = false
  }
}

const createCa = () => act('créer l’autorité de découverte', () => api.post('/admin/discovery/ca'),
  'Autorité créée. Téléchargez le script et lancez-le une fois sur chaque machine.')

async function downloadScript() {
  clear()
  try {
    const blob = await api.download('/admin/discovery/setup-script')
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'rackloom-discover-setup.sh'
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    error.value = errorText(e)
  }
}

async function addTarget() {
  const v = await act('ajouter une machine à la découverte',
    () => api.post('/admin/discovery/targets', { address: form.address.trim(), name: form.name.trim() || undefined }),
    'Machine ajoutée. Sa clé d’hôte sera relevée au prochain passage, ou tout de suite avec « Découvrir maintenant ».')
  if (v) { form.address = ''; form.name = '' }
}

async function addAccount() {
  const body: Record<string, unknown> = {
    name: accountForm.name.trim(), username: accountForm.username.trim(), auth: accountForm.auth,
    elevation: accountForm.elevation, secret: accountForm.secret, default: accountForm.isDefault,
  }
  const v = await act('ajouter un compte de service SSH', () => api.post('/admin/discovery/accounts', body),
    'Compte enregistré. Son secret est scellé : il ne sera plus jamais affiché.')
  body.secret = ''
  if (v) {
    Object.assign(accountForm, { name: '', username: '', auth: 'password', elevation: 'sudo', secret: '', isDefault: false })
    showSecret.value = false
  } else {
    accountForm.secret = ''
  }
}

const makeDefault = (a: Account) => act('choisir le compte SSH par défaut',
  () => api.put('/admin/discovery/default-account', { account_id: a.id }),
  `« ${a.name} » est le compte par défaut. La découverte des machines démarre.`)
const setElevation = (a: Account, elevation: string) => act('modifier un compte de service SSH',
  () => api.patch(`/admin/discovery/accounts/${a.id}`, { elevation }), 'Élévation enregistrée.')
const removeAccount = (a: Account) => act('supprimer un compte de service SSH',
  () => api.del(`/admin/discovery/accounts/${a.id}`), `Compte « ${a.name} » supprimé et son secret effacé.`)

function assign(ids: string[], accountId: string) {
  return act('affecter un compte SSH à des machines',
    () => api.post('/admin/discovery/targets/account', { target_ids: ids, account_id: accountId || null }),
    accountId ? `${ids.length} machine(s) passent par ce compte.` : `${ids.length} machine(s) reprennent le compte par défaut.`)
}

async function assignPicked() {
  const v = await assign(picked.value, bulkAccount.value)
  if (v) picked.value = []
}

async function copyKey(a: Account) {
  if (!a.public_key) return
  try {
    await navigator.clipboard.writeText(a.public_key)
    notice.value = `Clé publique de « ${a.name} » copiée.`
  } catch {
    error.value = 'Copie impossible : sélectionnez la clé à la main.'
  }
}

const elevationChoices = computed(() => accountForm.auth === 'password'
  ? ['sudo_password', 'sudo', 'none'] : ['sudo', 'none'])
watch(() => accountForm.auth, (auth) => {
  accountForm.secret = ''
  if (auth === 'key' && accountForm.elevation === 'sudo_password') accountForm.elevation = 'sudo'
})

const toggle = (t: Target) => act(t.enabled ? 'désactiver une machine' : 'réactiver une machine',
  () => api.patch(`/admin/discovery/targets/${t.id}`, { enabled: !t.enabled }))
const remove = (t: Target) => act('retirer une machine', () => api.del(`/admin/discovery/targets/${t.id}`),
  `${t.name} retirée de la découverte.`)
const saveSettings = (body: Record<string, unknown>) => act('régler la découverte',
  () => api.put('/admin/discovery/settings', body), 'Réglage enregistré.')
const runNow = () => act('', () => api.post('/admin/discovery/run'),
  'Découverte lancée : relevé des clés et lecture des machines prêtes.', false)
const test = () => act('', () => api.post('/admin/discovery/test', { target_id: testTarget.value }), undefined, false)

async function confirmKeys() {
  const n = selected.value.length
  const v = await act('confirmer des clés d’hôte SSH',
    () => api.post('/admin/discovery/keys/confirm', { target_ids: selected.value }),
    `${n} clé(s) confirmée(s). La lecture de ces machines est lancée.`)
  if (v) selected.value = []
}

async function openDetail(t: Target) {
  clear()
  try {
    detail.value = await api.get(`/admin/discovery/targets/${t.id}`)
    importFor.value = null
    await nextTick()
    document.getElementById('detail-titre')?.focus()
  } catch (e) {
    error.value = errorText(e)
  }
}

function startImport(w: Workload) {
  importFor.value = w
  importProject.value = detail.value?.target.projects[0]?.slug || projects.value[0]?.slug || ''
}

async function doImport() {
  const w = importFor.value
  if (!w?.import || !importProject.value || !detail.value) return
  putPrefill('app', importProject.value, {
    from: `la découverte de ${detail.value.target.name}`,
    values: {
      slug: w.import.slug, title: w.import.title, image: w.import.image || undefined,
      container_port: w.import.container_port || undefined,
    },
  })
  await navigateTo(`/projets/${importProject.value}/applications/nouvelle`)
}

function runtimeSummary(t: Target) {
  const out: string[] = []
  if (t.docker?.present) out.push(t.docker.error ? 'Docker : ' + t.docker.error : `Docker ${t.docker.version || ''} : ${t.docker.running ?? 0}/${t.docker.containers ?? 0} en marche`)
  if (t.kubernetes?.present) out.push(t.kubernetes.error ? 'Kubernetes : ' + t.kubernetes.error : `Kubernetes ${t.kubernetes.version || ''} : ${t.kubernetes.pods ?? 0} pods`)
  if (!out.length && t.last_ok_at) out.push('ni Docker ni Kubernetes')
  return out.join(' · ') || '—'
}
</script>

<template>
  <div>
    <StepUpDialog />
    <header class="page-head">
      <h1>Découverte des conteneurs</h1>
      <p>
        Rackloom se connecte en SSH à vos machines Linux pour lister les conteneurs Docker et les pods Kubernetes,
        puis suit leur état dans les applications et l’état du parc. Lecture seule : rien n’est lancé, arrêté ni
        modifié sur les machines.
      </p>
    </header>

    <p v-if="error" class="banner bad" role="alert" data-testid="discovery-error">{{ error }}</p>
    <p v-if="notice" class="banner ok" role="status" data-testid="discovery-notice">{{ notice }}</p>
    <p v-if="view && !view.relay" class="banner info" data-testid="discovery-direct">
      Mode développement : les connexions partent sans le relais de sortie. Sur l’appliance, elles passent
      toujours par lui, vers les seules machines de cette liste.
    </p>

    <ol v-if="view" class="progress" aria-label="Étapes de configuration" data-testid="discovery-steps">
      <li v-for="(s, i) in steps" :key="s.label" :class="{ done: s.done }">
        <span class="dot" aria-hidden="true">{{ s.done ? '✓' : i + 1 }}</span>
        <span>{{ s.label }}</span>
        <span class="sr-only">{{ s.done ? ' : fait' : ' : à faire' }}</span>
      </li>
    </ol>

    <section class="card" aria-labelledby="compte">
      <h2 id="compte">1. Comptes de connexion</h2>
      <p>
        Rackloom se connecte à chaque machine avec son compte, sinon avec le <strong>compte par défaut</strong>.
        Dès qu’un compte par défaut est prêt, les VM Linux du vCenter sont découvertes seules.
      </p>
      <p v-if="view && !view.has_account" class="banner warn" data-testid="discovery-no-account">
        Aucun compte par défaut : ajoutez un compte du coffre ci-dessous, ou choisissez les certificats Rackloom.
      </p>

      <div v-if="view" class="table-scroll">
        <table class="data" data-testid="discovery-accounts">
          <thead>
            <tr><th scope="col">Compte</th><th scope="col">Connexion</th><th scope="col">Lecture de Docker</th><th scope="col">Machines</th><th scope="col"><span class="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="a in view.accounts" :key="a.id" :data-testid="`discovery-account-${a.auth === 'certificate' ? 'certificat' : a.name}`">
              <td>
                <strong>{{ a.name }}</strong>
                <span v-if="a.is_default" class="badge ok">par défaut</span>
                <div class="muted small"><code>{{ a.username }}</code></div>
              </td>
              <td class="small">
                {{ a.auth_label }}
                <div v-if="a.auth !== 'certificate'" class="muted">
                  secret scellé<template v-if="a.secret_sealed_at"> le {{ dateTime(a.secret_sealed_at) }}</template>, jamais réaffiché
                </div>
                <div v-else-if="!view.ca" class="muted">autorité de découverte à créer</div>
                <details v-if="a.public_key" class="pubkey">
                  <summary>Clé publique à poser</summary>
                  <code class="fp">{{ a.public_fingerprint }}</code>
                  <code class="key">{{ a.public_key }}</code>
                  <button type="button" class="link-like" @click="copyKey(a)">Copier la clé publique</button>
                </details>
              </td>
              <td class="small">
                <template v-if="a.auth === 'certificate'">script posé, sudo limité à la lecture</template>
                <select
                  v-else :value="a.elevation" :disabled="busy" :aria-label="`Lecture de Docker pour ${a.name}`"
                  @change="setElevation(a, ($event.target as HTMLSelectElement).value)"
                >
                  <option v-for="e in (a.auth === 'password' ? ['sudo_password', 'sudo', 'none'] : ['sudo', 'none'])" :key="e" :value="e">{{ view.elevation_labels[e] }}</option>
                </select>
              </td>
              <td class="small num">{{ a.is_default ? 'toutes les autres' : a.targets }}</td>
              <td class="row-actions">
                <button v-if="!a.is_default" type="button" class="link-like" :disabled="busy" :data-testid="`discovery-default-${a.name}`" @click="makeDefault(a)">Par défaut</button>
                <NuxtLink v-if="a.auth !== 'certificate'" to="/admin/secrets" class="link-like">Renouveler</NuxtLink>
                <button v-if="a.auth !== 'certificate' && !a.is_default" type="button" class="link-like danger" :disabled="busy" :data-testid="`discovery-account-remove-${a.name}`" @click="removeAccount(a)">Supprimer</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3>Ajouter un compte au coffre</h3>
      <p class="muted small">
        Un compte qui existe déjà sur les machines (Active Directory, compte local d’exploitation…). Le secret est
        scellé dès l’envoi : ni l’écran, ni les journaux, ni l’assistant ne le voient. Rackloom n’envoie à la machine
        que son script de lecture ; rien n’est modifié.
      </p>
      <form class="account-form" novalidate autocomplete="off" data-testid="discovery-account-form" @submit.prevent="addAccount">
        <div class="field">
          <label for="a-name">Nom du compte</label>
          <input id="a-name" v-model="accountForm.name" type="text" autocomplete="off" placeholder="Exploitation Linux" data-testid="account-name" :aria-invalid="Boolean(fieldErrors.name)" aria-describedby="a-name-err">
          <p v-if="fieldErrors.name" id="a-name-err" class="field-error">{{ fieldErrors.name }}</p>
        </div>
        <div class="field">
          <label for="a-user">Identifiant sur les machines</label>
          <input id="a-user" v-model="accountForm.username" type="text" autocomplete="off" spellcheck="false" placeholder="svc-rackloom" data-testid="account-username" :aria-invalid="Boolean(fieldErrors.username)" aria-describedby="a-user-err">
          <p v-if="fieldErrors.username" id="a-user-err" class="field-error">{{ fieldErrors.username }}</p>
        </div>
        <fieldset class="field auth-choice">
          <legend>Authentification</legend>
          <label><input v-model="accountForm.auth" type="radio" value="password" data-testid="account-auth-password"> Mot de passe</label>
          <label><input v-model="accountForm.auth" type="radio" value="key" data-testid="account-auth-key"> Clé privée</label>
        </fieldset>
        <div class="field secret-field">
          <label for="a-secret">{{ accountForm.auth === 'password' ? 'Mot de passe' : 'Clé privée (OpenSSH ou PEM, sans phrase de passe)' }}</label>
          <div v-if="accountForm.auth === 'password'" class="secret-line">
            <input
              id="a-secret" v-model="accountForm.secret" :type="showSecret ? 'text' : 'password'" autocomplete="new-password"
              spellcheck="false" data-testid="account-secret" :aria-invalid="Boolean(fieldErrors.secret)" aria-describedby="a-secret-err"
            >
            <button type="button" class="link-like" :aria-pressed="showSecret" @click="showSecret = !showSecret">{{ showSecret ? 'Masquer' : 'Afficher' }}</button>
          </div>
          <textarea
            v-else id="a-secret" v-model="accountForm.secret" rows="5" autocomplete="off" spellcheck="false" class="mono"
            placeholder="-----BEGIN OPENSSH PRIVATE KEY-----" data-testid="account-secret" :aria-invalid="Boolean(fieldErrors.secret)" aria-describedby="a-secret-err"
          />
          <p v-if="fieldErrors.secret" id="a-secret-err" class="field-error">{{ fieldErrors.secret }}</p>
        </div>
        <div class="field">
          <label for="a-elev">Lecture de Docker</label>
          <select id="a-elev" v-model="accountForm.elevation" data-testid="account-elevation" :aria-invalid="Boolean(fieldErrors.elevation)" aria-describedby="a-elev-hint a-elev-err">
            <option v-for="e in elevationChoices" :key="e" :value="e">{{ view?.elevation_labels[e] || e }}</option>
          </select>
          <p id="a-elev-hint" class="hint">Docker exige root : sudo lance le seul script de lecture de Rackloom.</p>
          <p v-if="fieldErrors.elevation" id="a-elev-err" class="field-error">{{ fieldErrors.elevation }}</p>
        </div>
        <div class="field toggle-line">
          <label><input v-model="accountForm.isDefault" type="checkbox" data-testid="account-default"> Compte par défaut de toutes les machines</label>
        </div>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy || !accountForm.name.trim() || !accountForm.username.trim() || !accountForm.secret" data-testid="account-submit">Enregistrer dans le coffre</button>
        </div>
      </form>

      <h3>Certificats Rackloom (aucun secret sur les machines)</h3>
      <p class="muted small">
        Alternative sans mot de passe ni clé fixe : un compte <code>{{ certificate?.username || view?.account || 'rackloom-discover' }}</code>
        posé par un script, qui n’accepte qu’un certificat de 15 minutes signé par Rackloom pour cette machine et ne
        lance que le script de lecture. Choisissez-le « Par défaut » ou pour certaines machines.
      </p>
      <template v-if="!view?.ca">
        <p class="muted">Commencez par créer l’autorité qui signera les certificats. Sa clé privée reste scellée dans l’appliance.</p>
        <div class="actions">
          <button type="button" class="primary" :disabled="busy" data-testid="discovery-create-ca" @click="createCa">
            Créer l’autorité de découverte
          </button>
        </div>
      </template>
      <template v-else>
        <p class="fingerprint small" data-testid="discovery-ca">
          <span class="muted">Empreinte de l’autorité de découverte</span>
          <code>{{ view.ca.fingerprint }}</code>
        </p>
        <ol class="howto">
          <li>
            Téléchargez le script d’installation.
            <button type="button" class="link-like" data-testid="discovery-download" @click="downloadScript">Télécharger rackloom-discover-setup.sh</button>
          </li>
          <li>Lancez-le une fois en root sur chaque machine, à la main ou par AWX, Ansible ou cloud-init : <code>{{ installCommand }}</code></li>
          <li>Sur un nœud qui administre une grappe Kubernetes, ajoutez <code>--kubernetes</code>. Pour tout retirer : <code>--remove</code>.</li>
          <li>Le script affiche l’empreinte de la machine : gardez-la pour l’étape 3.</li>
        </ol>
      </template>
    </section>

    <section class="card" aria-labelledby="machines">
      <h2 id="machines">2. Machines à découvrir</h2>
      <div class="field toggle-line">
        <label>
          <input
            type="checkbox" :checked="view?.settings.include_vcenter_linux" :disabled="busy || !view"
            data-testid="discovery-vcenter" @change="saveSettings({ include_vcenter_linux: ($event.target as HTMLInputElement).checked })"
          >
          Ajouter automatiquement les VM Linux allumées du vCenter
        </label>
        <p class="hint">
          <template v-if="view?.vcenter_configured">Adresse lue par les VMware Tools à chaque collecte d’inventaire ; une nouvelle VM apparaît seule ici.</template>
          <template v-else>Aucun vCenter configuré : ajoutez les machines à la main, ou configurez le vCenter.</template>
        </p>
      </div>
      <form class="add-form" novalidate data-testid="discovery-add" @submit.prevent="addTarget">
        <div class="field">
          <label for="d-address">Adresse IP ou nom de la machine</label>
          <input
            id="d-address" v-model="form.address" type="text" autocomplete="off" spellcheck="false" inputmode="url"
            placeholder="10.0.12.34" data-testid="discovery-address" :aria-invalid="Boolean(fieldErrors.address)"
            aria-describedby="d-address-hint d-address-err"
          >
          <p id="d-address-hint" class="hint">Celle que la machine connaît elle-même (IP ou nom complet) : le certificat est émis pour elle.</p>
          <p v-if="fieldErrors.address" id="d-address-err" class="field-error">{{ fieldErrors.address }}</p>
        </div>
        <div class="field">
          <label for="d-name">Nom affiché (facultatif)</label>
          <input id="d-name" v-model="form.name" type="text" autocomplete="off" data-testid="discovery-name">
        </div>
        <div class="actions">
          <button type="submit" :disabled="busy || !form.address.trim()" data-testid="discovery-add-submit">Ajouter</button>
        </div>
      </form>

      <p v-if="view && !view.targets.length" class="muted" data-testid="discovery-empty">Aucune machine pour l’instant.</p>
      <div v-if="picked.length" class="bulk" data-testid="discovery-bulk">
        <span>{{ picked.length }} machine(s) sélectionnée(s)</span>
        <label for="d-bulk" class="sr-only">Compte à affecter</label>
        <select id="d-bulk" v-model="bulkAccount" data-testid="discovery-bulk-account">
          <option value="">Compte par défaut</option>
          <option v-for="a in view?.accounts || []" :key="a.id" :value="a.id">{{ a.name }}</option>
        </select>
        <button type="button" :disabled="busy" data-testid="discovery-bulk-assign" @click="assignPicked">Affecter ce compte</button>
        <button type="button" class="link-like" @click="picked = []">Annuler</button>
      </div>
      <div v-else-if="view" class="table-scroll">
        <table class="data" data-testid="discovery-targets">
          <thead>
            <tr><th scope="col"><span class="sr-only">Sélection</span></th><th scope="col">Machine</th><th scope="col">État</th><th scope="col">Compte</th><th scope="col">Ce qui tourne</th><th scope="col">Dernière lecture</th><th scope="col"><span class="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="t in view.targets" :key="t.id" :class="{ off: !t.enabled }" :data-testid="`discovery-target-${t.address}`">
              <td><input v-model="picked" type="checkbox" :value="t.id" :aria-label="`Sélectionner ${t.name}`"></td>
              <td>
                <strong>{{ t.name }}</strong>
                <div class="muted small">{{ t.address }}<template v-if="t.port !== 22">:{{ t.port }}</template> · {{ t.source === 'vcenter' ? 'vCenter' : 'ajoutée à la main' }}</div>
                <div v-if="t.projects.length" class="small">
                  <NuxtLink v-for="p in t.projects" :key="p.slug" :to="`/projets/${p.slug}/etat`" class="proj">{{ p.name }}</NuxtLink>
                </div>
              </td>
              <td>
                <span class="badge" :class="t.enabled ? t.status_tone : 'neutral'">{{ t.enabled ? t.status_label : 'Désactivée' }}</span>
                <div v-if="t.status_detail && t.enabled" class="muted small detail">{{ t.status_detail }}</div>
              </td>
              <td class="small">
                <select
                  :value="t.account_id || ''" :disabled="busy" :aria-label="`Compte de connexion de ${t.name}`"
                  :data-testid="`discovery-target-account-${t.address}`"
                  @change="assign([t.id], ($event.target as HTMLSelectElement).value)"
                >
                  <option value="">Par défaut{{ defaultAccount ? ` (${defaultAccount.name})` : ' : aucun' }}</option>
                  <option v-for="a in view.accounts" :key="a.id" :value="a.id">{{ a.name }}</option>
                </select>
              </td>
              <td class="small">{{ runtimeSummary(t) }}</td>
              <td class="small">{{ t.last_ok_at ? dateTime(t.last_ok_at) : '—' }}</td>
              <td class="row-actions">
                <button v-if="t.last_ok_at" type="button" class="link-like" :data-testid="`discovery-detail-${t.address}`" @click="openDetail(t)">Voir</button>
                <button type="button" class="link-like" :disabled="busy" @click="toggle(t)">{{ t.enabled ? 'Désactiver' : 'Réactiver' }}</button>
                <button v-if="t.source === 'manual'" type="button" class="link-like danger" :disabled="busy" @click="remove(t)">Retirer</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" aria-labelledby="cles">
      <h2 id="cles">3. Clés d’hôte à confirmer</h2>
      <p class="muted">
        Rackloom relève la clé de chaque machine sans s’y connecter. Comparez son empreinte à celle affichée par le
        script d’installation, puis confirmez : la connexion n’a lieu qu’après. Une clé qui change bloque la machine
        jusqu’à une nouvelle confirmation.
      </p>
      <p v-if="!toConfirm.length" class="muted small" data-testid="discovery-no-keys">Aucune clé en attente.</p>
      <template v-else>
        <ul class="keys" data-testid="discovery-keys">
          <li v-for="t in toConfirm" :key="t.id">
            <label>
              <input v-model="selected" type="checkbox" :value="t.id" :data-testid="`discovery-key-${t.address}`">
              <span>
                <strong>{{ t.name }}</strong> <span class="muted">{{ t.address }}</span>
                <span v-if="t.status === 'key_changed'" class="badge bad">clé changée</span>
                <code class="fp">{{ t.seen_fingerprint }}</code>
                <span v-if="t.status === 'key_changed' && t.confirmed_fingerprint" class="muted small">Ancienne : <code>{{ t.confirmed_fingerprint }}</code></span>
              </span>
            </label>
          </li>
        </ul>
        <div class="actions">
          <button type="button" class="primary" :disabled="busy || !selected.length" data-testid="discovery-confirm" @click="confirmKeys">
            Confirmer {{ selected.length || '' }} clé(s)
          </button>
          <button type="button" class="link-like" @click="selected = toConfirm.map((t) => t.id)">Tout sélectionner</button>
        </div>
      </template>
    </section>

    <section class="card" aria-labelledby="test">
      <h2 id="test">4. Tester la connexion</h2>
      <div v-if="testable.length" class="test-line">
        <div class="field">
          <label for="d-test">Machine</label>
          <select id="d-test" v-model="testTarget" data-testid="discovery-test-target">
            <option v-for="t in testable" :key="t.id" :value="t.id">{{ t.name }} ({{ t.address }})</option>
          </select>
        </div>
        <button type="button" :disabled="busy || testing || !testTarget" data-testid="discovery-test" @click="test">
          {{ testing ? 'Test en cours…' : 'Tester la connexion' }}
        </button>
      </div>
      <p v-else class="muted small">Confirmez d’abord la clé d’une machine.</p>
      <div v-if="view?.last_test" class="test-result" role="status" data-testid="discovery-test-result">
        <p class="result-line">
          <span class="badge" :class="JOB_STATE[view.last_test.state]?.tone || 'neutral'">Test {{ JOB_STATE[view.last_test.state]?.label }}</span>
          <span v-if="view.last_test.target">{{ view.last_test.target.address }} : {{ view.last_test.target.status_label }}</span>
          <span class="muted small">{{ dateTime(view.last_test.finished_at || view.last_test.created_at) }}</span>
        </p>
        <ul v-if="view.last_test.checks?.length" class="checks">
          <li v-for="c in view.last_test.checks" :key="c.label" :class="c.ok ? 'ok' : 'bad'">
            <span aria-hidden="true">{{ c.ok ? '✓' : '✗' }}</span>
            <span class="sr-only">{{ c.ok ? 'réussi' : 'en échec' }} :</span>
            {{ c.label }}<template v-if="c.detail"> — {{ c.detail }}</template>
          </li>
        </ul>
      </div>
    </section>

    <section class="card" aria-labelledby="frequence">
      <h2 id="frequence">5. Découverte automatique</h2>
      <div class="field schedule">
        <label for="d-interval">Fréquence</label>
        <select id="d-interval" v-model.number="interval" :disabled="busy || !view?.has_account" data-testid="discovery-interval" @change="saveSettings({ interval_minutes: interval })">
          <option v-for="m in view?.settings.choices || []" :key="m" :value="m">{{ intervalLabel(m) }}</option>
        </select>
        <p class="hint" data-testid="discovery-next">
          <template v-if="view?.next_run_at">Prochain passage : {{ dateTime(view.next_run_at) }}.</template>
          <template v-else-if="!view?.settings.interval_minutes">Uniquement quand vous cliquez sur « Découvrir maintenant ».</template>
          <template v-else-if="!view?.has_account">Planifiée dès qu’un compte par défaut est prêt.</template>
          <template v-else>Planifiée dès qu’une machine est dans la liste.</template>
        </p>
      </div>
      <p v-if="view?.running || view?.last_cycle" class="result-line" data-testid="discovery-cycle">
        <template v-if="view.running">
          <span class="badge info">Découverte en cours</span>
        </template>
        <template v-else-if="view.last_cycle">
          <span class="badge" :class="JOB_STATE[view.last_cycle.state]?.tone || 'neutral'">
            Dernier passage {{ view.last_cycle.scheduled ? 'automatique ' : '' }}{{ JOB_STATE[view.last_cycle.state]?.label }}
          </span>
          <span>{{ view.last_cycle.message }}</span>
          <span class="muted small">{{ dateTime(view.last_cycle.finished_at) }}</span>
        </template>
      </p>
      <dl v-if="view && Object.keys(view.totals).length" class="counts" data-testid="discovery-totals">
        <div v-if="view.totals.docker"><dt>Conteneurs Docker</dt><dd>{{ view.totals.docker.running }}/{{ view.totals.docker.total }}</dd></div>
        <div v-if="view.totals.kubernetes"><dt>Pods Kubernetes</dt><dd>{{ view.totals.kubernetes.running }}/{{ view.totals.kubernetes.total }}</dd></div>
      </dl>
      <div class="actions">
        <button type="button" class="primary" :disabled="busy || working || !view?.has_account || !enabledTargets.length" data-testid="discovery-run" @click="runNow">
          {{ working ? 'Découverte en cours…' : 'Découvrir maintenant' }}
        </button>
      </div>
      <p class="hint">Niveau de preuve : testé localement contre un serveur SSH réel (certificat, mot de passe, clé, sudo) ; non vérifié sur votre parc.</p>
    </section>

    <section v-if="detail" class="card" aria-labelledby="detail-titre" data-testid="discovery-workloads">
      <h2 id="detail-titre" tabindex="-1">
        {{ detail.target.name }}
        <span class="muted small">{{ detail.target.hostname || detail.target.address }} · lu le {{ dateTime(detail.target.last_ok_at) }}</span>
      </h2>
      <p v-if="!detail.workloads.length" class="muted">Ni conteneur ni pod sur cette machine.</p>
      <div v-else class="table-scroll">
        <table class="data">
          <thead>
            <tr><th scope="col">Nom</th><th scope="col">Type</th><th scope="col">Image</th><th scope="col">État</th><th scope="col">Redém.</th><th scope="col"><span class="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="w in detail.workloads" :key="w.id">
              <td>
                <strong>{{ w.name }}</strong>
                <div v-if="w.namespace" class="muted small">{{ w.runtime === 'kubernetes' ? 'espace' : 'projet Compose' }} {{ w.namespace }}</div>
                <div v-if="w.owner" class="muted small">{{ w.owner }}</div>
              </td>
              <td class="small">{{ w.runtime === 'docker' ? 'Conteneur' : 'Pod' }}</td>
              <td class="small mono image">{{ w.image || '—' }}<div v-if="w.ports" class="muted">{{ w.ports }}</div></td>
              <td>
                <span class="badge" :class="w.state === 'running' ? 'ok' : ['exited', 'failed', 'dead'].includes(w.state) ? 'bad' : 'neutral'">{{ STATE_LABEL[w.state] || w.state }}</span>
                <div v-if="w.status_text || w.health" class="muted small">{{ [w.status_text, w.health].filter(Boolean).join(' · ') }}</div>
              </td>
              <td class="small num">{{ w.restarts ?? '—' }}</td>
              <td class="row-actions">
                <button v-if="w.import" type="button" class="link-like" :data-testid="`discovery-import-${w.name}`" @click="startImport(w)">Importer comme application</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="importFor?.import" class="import-box" data-testid="discovery-import-box">
        <p>
          L’assistant d’application s’ouvre prérempli avec « {{ importFor.import.title }} »
          <template v-if="importFor.import.image">et son image par empreinte</template><template v-else>(l’image n’a pas d’empreinte : l’assistant vous la demandera)</template>.
          Vous complétez puis publiez : rien n’est livré sans demande approuvée.
        </p>
        <div class="test-line">
          <div class="field">
            <label for="d-proj">Projet</label>
            <select id="d-proj" v-model="importProject" data-testid="discovery-import-project">
              <option v-for="p in projects" :key="p.slug" :value="p.slug">{{ p.name }}</option>
            </select>
          </div>
          <button type="button" class="primary" :disabled="!importProject" data-testid="discovery-import-go" @click="doImport">Ouvrir l’assistant</button>
          <button type="button" class="link-like" @click="importFor = null">Annuler</button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.progress { list-style: none; display: flex; flex-wrap: wrap; gap: 0.5rem 1.25rem; padding: 0; margin: 0 0 1rem; }
.progress li { display: flex; align-items: center; gap: 0.5rem; color: var(--muted); font-size: 0.72rem; }
.progress li.done { color: var(--text); }
.dot { width: 1.5rem; height: 1.5rem; border-radius: 999px; border: 1px solid var(--border-strong); display: inline-flex; align-items: center; justify-content: center; font-size: 0.6rem; font-variant-numeric: tabular-nums; }
.done .dot { background: var(--ok-soft); border-color: var(--ok-line); color: var(--ok); }
.card h2 { display: flex; align-items: baseline; gap: 0.6rem; flex-wrap: wrap; }
.facts { margin: 0.4rem 0 0.9rem; padding-left: 1.1rem; display: grid; gap: 0.25rem; font-size: 0.72rem; }
.howto { margin: 0.6rem 0 0; padding-left: 1.1rem; display: grid; gap: 0.45rem; font-size: 0.72rem; }
.howto code, .facts code { font-family: var(--font-mono); font-size: 0.64rem; }
.fingerprint { display: grid; gap: 0.2rem; margin: 0.4rem 0 0; }
.fingerprint code, .fp { font-family: var(--font-mono); font-size: 0.6rem; overflow-wrap: anywhere; }
.link-like { all: unset; color: var(--accent); cursor: pointer; font-size: 0.72rem; text-decoration: underline; text-underline-offset: 2px; }
.link-like:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.link-like:disabled { color: var(--muted); cursor: default; }
.link-like.danger { color: var(--bad); }
.toggle-line label { display: flex; align-items: center; gap: 0.5rem; font-weight: 500; }
.card h3 { font-size: 0.8rem; margin: 1.2rem 0 0.3rem; }
.account-form { display: grid; grid-template-columns: repeat(2, minmax(12rem, 1fr)); gap: 0 1rem; align-items: start; margin-top: 0.6rem; }
.account-form .secret-field, .account-form .actions, .account-form .toggle-line { grid-column: 1 / -1; }
.account-form textarea { width: 100%; font-family: var(--font-mono); font-size: 0.64rem; }
.secret-line { display: flex; gap: 0.6rem; align-items: center; }
.secret-line input { flex: 1; }
.auth-choice { border: 0; padding: 0; margin: 0 0 0.8rem; display: flex; gap: 1rem; flex-wrap: wrap; }
.auth-choice legend { font-weight: 500; margin-bottom: 0.3rem; }
.auth-choice label { display: flex; gap: 0.35rem; align-items: center; }
@media (max-width: 720px) { .account-form { grid-template-columns: 1fr; } }
.pubkey { margin-top: 0.3rem; display: grid; gap: 0.25rem; }
.pubkey code.key { display: block; font-family: var(--font-mono); font-size: 0.58rem; overflow-wrap: anywhere; max-width: 26rem; }
.bulk { display: flex; flex-wrap: wrap; gap: 0.6rem; align-items: center; margin: 0.6rem 0; font-size: 0.72rem; }
.add-form { display: grid; grid-template-columns: minmax(12rem, 1fr) minmax(10rem, 1fr) auto; gap: 0 1rem; align-items: start; margin-top: 0.8rem; }
.add-form .actions { margin-top: 1.35rem; }
@media (max-width: 720px) { .add-form { grid-template-columns: 1fr; } .add-form .actions { margin-top: 0; } }
tr.off { opacity: 0.6; }
.row-actions { white-space: nowrap; display: flex; gap: 0.8rem; justify-content: flex-end; }
.detail { max-width: 22rem; overflow-wrap: anywhere; }
.proj { margin-right: 0.5rem; }
.keys { list-style: none; padding: 0; margin: 0.6rem 0; display: grid; gap: 0.5rem; }
.keys label { display: flex; gap: 0.6rem; align-items: flex-start; }
.keys label > span { display: grid; gap: 0.15rem; }
.test-line { display: flex; flex-wrap: wrap; gap: 0.75rem 1rem; align-items: flex-end; }
.test-line .field { margin: 0; min-width: 14rem; }
.test-result { margin-top: 0.9rem; }
.result-line { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin: 0.9rem 0 0; overflow-wrap: anywhere; }
.checks { list-style: none; padding: 0; margin: 0.5rem 0 0; display: grid; gap: 0.3rem; font-size: 0.72rem; }
.checks li.ok span[aria-hidden] { color: var(--ok); }
.checks li.bad span[aria-hidden] { color: var(--bad); }
.schedule { max-width: 22rem; }
.counts { display: grid; grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)); gap: 0.5rem; margin: 0.75rem 0 1rem; }
.counts div { border: 1px solid var(--border); border-radius: var(--radius); padding: 0.55rem 0.75rem; }
.counts dt { color: var(--muted); font-size: 0.64rem; }
.counts dd { margin: 0.1rem 0 0; font-size: 1rem; font-weight: 600; font-variant-numeric: tabular-nums; }
.mono { font-family: var(--font-mono); font-size: 0.6rem; }
.image { max-width: 24rem; overflow-wrap: anywhere; }
.num { font-variant-numeric: tabular-nums; }
.import-box { margin-top: 1rem; border: 1px solid var(--border); border-radius: var(--radius); padding: 0.75rem 1rem; }
.import-box p { margin: 0 0 0.6rem; font-size: 0.72rem; }
</style>
