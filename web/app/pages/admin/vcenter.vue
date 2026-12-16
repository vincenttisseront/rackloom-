<script setup lang="ts">
// Administration › vCenter : connexion en lecture seule et collecte de l'inventaire.
// Le mot de passe part une fois vers le serveur, qui le scelle ; il n'est jamais renvoyé.
// La collecte est un job du worker : l'écran affiche l'état réel publié par le serveur.
import { StepUpCancelled } from '~/composables/useStepUp'

interface Job { id: string; state: string; created_at: string | null; finished_at: string | null; message: string | null; code: string | null; items: number | null; scheduled?: boolean }
interface View {
  configured: boolean
  credentials: boolean
  last_test: string | null
  simulated_connectors: string[]
  connector: null | {
    id: string
    url: string | null
    username: string | null
    ca_imported: boolean
    verify_certificate: boolean
    password: string | null
    circuit: { state: string; opened_reason?: string | null }
    last_test_at: string | null
    last_test_result: {
      status: string; message?: string; code?: string; tls_verified?: boolean; certificate_sha256?: string | null
    } | null
  }
  inventory: null | {
    observed_at: string | null
    item_count: number
    counts: Record<string, number>
    stale: boolean
    last_error: { at: string | null; message: string } | null
  }
  collection: Job | null
  schedule?: { interval_minutes: number; choices: number[]; next_run_at: string | null }
}

const api = useApi()
const { guarded } = useStepUp()
const view = ref<View | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const testing = ref(false)
const savingInterval = ref(false)
const interval = ref(60)
const form = reactive({ url: '', username: '', password: '', caPem: '', verify: true })
const fieldErrors = reactive<Record<string, string>>({})
let timer: ReturnType<typeof setTimeout> | null = null

const KINDS: [string, string][] = [
  ['datacenter', 'Datacenters'], ['cluster', 'Clusters'], ['host', 'Hôtes ESXi'], ['datastore', 'Datastores'],
  ['network', 'Réseaux'], ['folder', 'Dossiers de VM'], ['vm', 'Machines virtuelles'],
]
const JOB_STATE: Record<string, { label: string; tone: string }> = {
  queued: { label: 'en file', tone: 'info' },
  leased: { label: 'en cours', tone: 'info' },
  running: { label: 'en cours', tone: 'info' },
  succeeded: { label: 'terminée', tone: 'ok' },
  failed: { label: 'échec', tone: 'bad' },
  blocked: { label: 'bloquée', tone: 'warn' },
  cancelled: { label: 'annulée', tone: 'neutral' },
  uncertain: { label: 'incertaine', tone: 'warn' },
}

function intervalLabel(m: number) {
  if (!m) return 'Manuelle uniquement'
  if (m < 60) return `Toutes les ${m} minutes`
  if (m === 60) return 'Toutes les heures'
  if (m === 1440) return 'Une fois par jour'
  return `Toutes les ${m / 60} heures`
}

const unverified = computed(() => view.value?.connector?.verify_certificate === false)
const testOk = computed(() => view.value?.connector?.last_test_result?.status === 'ok')
const testUnverified = computed(() => testOk.value && view.value?.connector?.last_test_result?.tls_verified === false)
const collecting = computed(() => ['queued', 'leased', 'running'].includes(view.value?.collection?.state || ''))
const canCollect = computed(() => Boolean(view.value?.configured && view.value?.credentials) && !collecting.value)
const steps = computed(() => [
  { label: 'Adresse et certificat', done: Boolean(view.value?.configured) },
  { label: 'Compte de lecture', done: Boolean(view.value?.credentials) },
  { label: unverified.value ? 'Connexion établie (non vérifiée)' : 'Connexion vérifiée', done: view.value?.last_test === 'ok' },
  { label: 'Inventaire collecté', done: Boolean(view.value?.inventory?.observed_at) },
])

function fill(v: View) {
  view.value = v
  form.url = v.connector?.url || form.url
  form.username = v.connector?.username || form.username
  form.verify = v.connector ? v.connector.verify_certificate !== false : form.verify
  if (v.schedule) interval.value = v.schedule.interval_minutes
}


async function load() {
  fill(await api.get('/admin/vcenter'))
  schedule()
}

function schedule() {
  if (timer) clearTimeout(timer)
  if (collecting.value) timer = setTimeout(() => load().catch(() => {}), 2000)
}

onMounted(() => load().catch((e) => { error.value = errorText(e) }))
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })

function clearMessages() {
  error.value = null
  notice.value = null
  for (const k of Object.keys(fieldErrors)) delete fieldErrors[k]
}

async function save() {
  clearMessages()
  busy.value = true
  try {
    const body: Record<string, string | boolean> = {
      url: form.url.trim(), username: form.username.trim(), verify_certificate: form.verify,
    }
    if (form.password) body.password = form.password
    if (form.caPem.trim()) body.ca_pem = form.caPem.trim()
    const v = await guarded('enregistrer la connexion au vCenter', () => api.put<View>('/admin/vcenter', body))
    form.password = ''
    form.caPem = ''
    fill(v)
    notice.value = 'Connexion enregistrée. Testez-la, puis lancez la collecte de l’inventaire.'
  } catch (e) {
    if (e instanceof StepUpCancelled) return
    if (e instanceof ApiError && e.field) fieldErrors[e.field.replace(/^\//, '')] = e.message
    else error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function test() {
  clearMessages()
  testing.value = true
  try {
    await api.post('/admin/vcenter/test')
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    testing.value = false
  }
}

async function saveInterval() {
  if (!view.value?.connector?.url || !view.value.connector.username) return
  clearMessages()
  savingInterval.value = true
  try {
    const body = {
      url: view.value.connector.url,
      username: view.value.connector.username,
      collect_interval_minutes: interval.value,
    }
    fill(await guarded('régler la collecte automatique', () => api.put<View>('/admin/vcenter', body)))
    notice.value = interval.value
      ? `Collecte automatique : ${intervalLabel(interval.value).toLowerCase()}.`
      : 'Collecte automatique désactivée : l’inventaire ne sera collecté que sur demande.'
  } catch (e) {
    if (view.value?.schedule) interval.value = view.value.schedule.interval_minutes
    if (e instanceof StepUpCancelled) return
    error.value = errorText(e)
  } finally {
    savingInterval.value = false
  }
}

async function collect() {
  clearMessages()
  try {
    await api.post('/admin/vcenter/collect')
    await load()
  } catch (e) {
    error.value = errorText(e)
  }
}
</script>

<template>
  <div>
    <StepUpDialog />
    <header class="page-head">
      <h1>vCenter</h1>
      <p>
        Rackloom lit l’inventaire de votre vCenter (clusters, datastores, réseaux, machines) pour proposer
        des placements et vérifier ce qui existe. Cet écran ne fait que lire : rien n’est créé ni modifié dans vSphere.
      </p>
    </header>

    <p v-if="error" class="banner bad" role="alert" data-testid="vcenter-error">{{ error }}</p>
    <p v-if="notice" class="banner ok" role="status" data-testid="vcenter-notice">{{ notice }}</p>
    <WarnDetails v-if="unverified" summary="Vérification du certificat désactivée" data-testid="vcenter-tls-disabled">
      <p>L’identité du vCenter n’est pas garantie. Importez son autorité (VMCA) puis réactivez la vérification.</p>
    </WarnDetails>
    <p v-if="view?.simulated_connectors.length" class="banner info" data-testid="vcenter-demo">
      Profil de démonstration : le connecteur fictif <code>{{ view.simulated_connectors.join(', ') }}</code>
      fournit aussi un inventaire simulé. Le vCenter configuré ici est réel.
    </p>

    <ol v-if="view" class="progress" aria-label="Étapes de configuration" data-testid="vcenter-steps">
      <li v-for="(s, i) in steps" :key="s.label" :class="{ done: s.done }">
        <span class="dot" aria-hidden="true">{{ s.done ? '✓' : i + 1 }}</span>
        <span>{{ s.label }}</span>
        <span class="sr-only">{{ s.done ? ' : fait' : ' : à faire' }}</span>
      </li>
    </ol>

    <section class="card" aria-labelledby="connexion">
      <h2 id="connexion">Connexion</h2>
      <form novalidate data-testid="vcenter-form" @submit.prevent="save">
        <div class="field">
          <label for="vc-url">Adresse du vCenter</label>
          <input
            id="vc-url" v-model="form.url" type="url" inputmode="url" autocomplete="off" spellcheck="false"
            placeholder="https://vcenter.exemple.lan" required data-testid="vcenter-url"
            :aria-invalid="Boolean(fieldErrors.url)" aria-describedby="vc-url-hint vc-url-err"
          >
          <p id="vc-url-hint" class="hint">HTTPS uniquement, sans chemin. vCenter 7.0 U2 ou plus récent.</p>
          <p v-if="fieldErrors.url" id="vc-url-err" class="field-error">{{ fieldErrors.url }}</p>
        </div>
        <div class="grid-2">
          <div class="field">
            <label for="vc-user">Compte de lecture</label>
            <input
              id="vc-user" v-model="form.username" type="text" autocomplete="off" spellcheck="false"
              placeholder="rackloom-lecture@vsphere.local" required data-testid="vcenter-username"
              :aria-invalid="Boolean(fieldErrors.username)" aria-describedby="vc-user-hint vc-user-err"
            >
            <p id="vc-user-hint" class="hint">Un rôle « Lecture seule » propagé depuis la racine suffit.</p>
            <p v-if="fieldErrors.username" id="vc-user-err" class="field-error">{{ fieldErrors.username }}</p>
          </div>
          <div class="field">
            <label for="vc-password">
              Mot de passe
              <span v-if="view?.connector?.password" class="badge ok" data-testid="vcenter-password-set">défini</span>
            </label>
            <input
              id="vc-password" v-model="form.password" type="password" autocomplete="new-password"
              data-testid="vcenter-password" aria-describedby="vc-password-hint"
              :placeholder="view?.connector?.password ? 'laisser vide pour conserver' : ''"
            >
            <p id="vc-password-hint" class="hint">Scellé côté serveur, jamais réaffiché.</p>
          </div>
        </div>
        <TlsVerifyToggle id="vcenter" v-model="form.verify" server="du vCenter" :saved="view?.connector?.verify_certificate" />
        <details class="field" :open="!view?.connector?.ca_imported && view?.connector?.last_test_result?.code === 'unknown_ca'">
          <summary>
            Certificat de l’autorité (CA)
            <span v-if="view?.connector?.ca_imported" class="badge ok" data-testid="vcenter-ca-imported">importé</span>
            <span v-else class="badge neutral">non importé</span>
          </summary>
          <p class="hint">
            Par défaut, le vCenter signe son certificat avec sa propre autorité (VMCA). Collez ici son certificat
            racine au format PEM : il se télécharge depuis la page d’accueil du vCenter, lien « Télécharger les
            certificats racine de confiance ». C’est la voie recommandée pour un certificat auto-signé.
          </p>
          <label for="vc-ca" class="sr-only">Certificat de l’autorité, au format PEM</label>
          <textarea
            id="vc-ca" v-model="form.caPem" rows="5" spellcheck="false" class="mono"
            placeholder="-----BEGIN CERTIFICATE-----" data-testid="vcenter-ca"
            :aria-invalid="Boolean(fieldErrors.ca_pem)"
          />
          <p v-if="fieldErrors.ca_pem" class="field-error">{{ fieldErrors.ca_pem }}</p>
        </details>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy" data-testid="vcenter-save">Enregistrer</button>
          <button type="button" :disabled="testing || !view?.configured" data-testid="vcenter-test" @click="test">
            {{ testing ? 'Test en cours…' : 'Tester la connexion' }}
          </button>
        </div>
      </form>
      <div v-if="view?.connector?.last_test_result" class="result-line" data-testid="vcenter-test-result" role="status">
        <span class="badge" :class="testUnverified ? 'warn' : testOk ? 'ok' : 'bad'">
          {{ testUnverified ? 'connexion non vérifiée' : testOk ? 'connexion vérifiée' : 'échec' }}
        </span>
        <span>{{ view.connector.last_test_result.message }}</span>
        <span class="muted small">{{ dateTime(view.connector.last_test_at) }}</span>
      </div>
      <p v-if="testOk && view?.connector?.last_test_result?.certificate_sha256" class="fingerprint small" data-testid="vcenter-fingerprint">
        <span class="muted">Empreinte SHA-256 du certificat présenté</span>
        <code>{{ view.connector.last_test_result.certificate_sha256 }}</code>
      </p>
      <p v-if="view?.connector?.circuit?.state === 'open'" class="banner warn" data-testid="vcenter-circuit">
        Disjoncteur ouvert après des échecs répétés : les collectes sont suspendues. Un test de connexion réussi le referme.
      </p>
    </section>

    <section id="inventaire" class="card" aria-labelledby="inventaire-titre">
      <h2 id="inventaire-titre">
        Inventaire
        <span v-if="view?.inventory?.observed_at && view.inventory.stale" class="badge warn">données anciennes</span>
      </h2>
      <p v-if="!view?.inventory?.observed_at" class="muted" data-testid="vcenter-never">
        Jamais collecté.
        <template v-if="!view?.configured">Renseignez d’abord l’adresse du vCenter.</template>
        <template v-else-if="!view?.credentials">Renseignez le compte et le mot de passe.</template>
        <template v-else>Lancez la première collecte.</template>
      </p>
      <template v-else>
        <p data-testid="vcenter-observed">
          Dernière collecte le {{ dateTime(view.inventory.observed_at) }} : {{ view.inventory.item_count }} éléments.
        </p>
        <p><NuxtLink to="/admin/inventaire" data-testid="vcenter-open-inventory">Parcourir l’inventaire</NuxtLink> : capacité des clusters, stockage, réseaux et machines.</p>
        <dl class="counts" data-testid="vcenter-counts">
          <div v-for="[kind, label] in KINDS" :key="kind">
            <dt>{{ label }}</dt>
            <dd>{{ view.inventory.counts[kind] ?? 0 }}</dd>
          </div>
        </dl>
      </template>
      <p v-if="view?.collection" class="result-line" data-testid="vcenter-collection" role="status">
        <span class="badge" :class="JOB_STATE[view.collection.state]?.tone || 'neutral'">
          Collecte {{ view.collection.scheduled ? 'automatique ' : '' }}{{ JOB_STATE[view.collection.state]?.label || view.collection.state }}
        </span>
        <span v-if="view.collection.message">{{ view.collection.message }}</span>
        <span class="muted small">{{ dateTime(view.collection.finished_at || view.collection.created_at) }}</span>
      </p>
      <div v-if="view?.schedule" class="field schedule" data-testid="vcenter-schedule">
        <label for="vc-interval">Collecte automatique</label>
        <select
          id="vc-interval" v-model.number="interval" :disabled="savingInterval || !view.connector?.url"
          data-testid="vcenter-interval" aria-describedby="vc-interval-hint" @change="saveInterval"
        >
          <option v-for="m in view.schedule.choices" :key="m" :value="m">{{ intervalLabel(m) }}</option>
        </select>
        <p id="vc-interval-hint" class="hint" data-testid="vcenter-next-run">
          <template v-if="view.schedule.next_run_at">
            Prochaine collecte automatique : {{ dateTime(view.schedule.next_run_at) }}.
          </template>
          <template v-else-if="!view.schedule.interval_minutes">
            L’inventaire n’est collecté que lorsque vous cliquez sur « Collecter maintenant ».
          </template>
          <template v-else-if="view.connector?.circuit?.state === 'open'">
            Suspendue tant que le disjoncteur est ouvert.
          </template>
          <template v-else-if="collecting">
            La prochaine sera planifiée à la fin de la collecte en cours.
          </template>
          <template v-else>
            Planifiée dès que l’adresse, le compte et le mot de passe sont renseignés.
          </template>
        </p>
      </div>
      <div class="actions">
        <button type="button" class="primary" :disabled="!canCollect" data-testid="vcenter-collect" @click="collect">
          {{ collecting ? 'Collecte en cours…' : 'Collecter maintenant' }}
        </button>
      </div>
      <p class="hint">
        Lecture seule par l’API REST du vCenter. Niveau de preuve : testé localement, non vérifié sur un vCenter réel.
      </p>
    </section>
  </div>
</template>

<style scoped>
.progress { list-style: none; display: flex; flex-wrap: wrap; gap: 0.5rem 1.25rem; padding: 0; margin: 0 0 1rem; }
.progress li { display: flex; align-items: center; gap: 0.5rem; color: var(--muted); font-size: 0.72rem; }
.progress li.done { color: var(--text); }
.dot { width: 1.5rem; height: 1.5rem; border-radius: 999px; border: 1px solid var(--border-strong); display: inline-flex; align-items: center; justify-content: center; font-size: 0.6rem; font-variant-numeric: tabular-nums; }
.done .dot { background: var(--ok-soft); border-color: var(--ok-line); color: var(--ok); }
.card h2 { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
details summary { cursor: pointer; font-weight: 500; font-size: 0.72rem; display: flex; align-items: center; gap: 0.5rem; }
details[open] summary { margin-bottom: 0.4rem; }
.mono { font-family: var(--font-mono); font-size: 0.64rem; }
.result-line { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin: 0.9rem 0 0; overflow-wrap: anywhere; }
.fingerprint { display: grid; gap: 0.2rem; margin: 0.6rem 0 0; }
.fingerprint code { font-family: var(--font-mono); font-size: 0.6rem; overflow-wrap: anywhere; }
.counts { display: grid; grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)); gap: 0.5rem; margin: 0.75rem 0 1rem; }
.counts div { border: 1px solid var(--border); border-radius: var(--radius); padding: 0.55rem 0.75rem; }
.counts dt { color: var(--muted); font-size: 0.64rem; }
.counts dd { margin: 0.1rem 0 0; font-size: 1rem; font-weight: 600; font-variant-numeric: tabular-nums; }
#inventaire .actions { margin-top: 1rem; }
.schedule { margin-top: 1rem; max-width: 22rem; }
</style>
