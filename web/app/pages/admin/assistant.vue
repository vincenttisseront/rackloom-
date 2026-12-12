<script setup lang="ts">
// Administration › Assistant IA : serveur Ollama sur site (URL, modèle, test), puis activation.
// L'assistant propose des brouillons ; il ne soumet, n'approuve ni ne déploie rien. Aucun repli cloud.
import { StepUpCancelled } from '~/composables/useStepUp'

interface TestResult {
  status: string; code?: string; message: string; models?: string[]; model_present?: boolean | null; tls_verified?: boolean | null
  at?: string
}

// Le serveur borne chaque appel à Ollama (10 s par étape) ; au-delà, la réponse est perdue en route
// (relais, proxy inverse) et le bouton ne doit pas rester bloqué sans rien dire.
const PROBE_TIMEOUT_MS = 45_000

function withTimeout<T>(promise: Promise<T>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new ProbeTimeout()), PROBE_TIMEOUT_MS)
    promise.then(resolve, reject).finally(() => clearTimeout(timer))
  })
}

class ProbeTimeout extends Error {
  constructor() {
    super('Pas de réponse de Rackloom après 45 s : rechargez la page, puis consultez les journaux du service api.')
  }
}

function probeError(e: unknown): string {
  return e instanceof ProbeTimeout ? e.message : errorText(e)
}
interface OllamaView {
  ollama_configured: boolean
  model: string | null
  url: string | null
  ca_imported: boolean
  verify_certificate: boolean
  unencrypted: boolean
  from_environment: boolean
  api_token: string | null
  api_token_set_at: string | null
  last_test_at: string | null
  last_test_result: TestResult | null
  assistant: { adapter: string; available: boolean }
  profile: string
}

const api = useApi()
const { guarded } = useStepUp()
const ollama = ref<OllamaView | null>(null)
const assistant = ref<any | null>(null)
const form = reactive({ url: '', model: '', caPem: '', verify: true, token: '', clearToken: false })
const models = ref<TestResult | null>(null)
const loadingModels = ref(false)
const manualModel = ref(false)
const adapter = ref('disabled')
const scenario = ref('nominal')
const analysisDisabled = ref(false)
const fieldErrors = reactive<Record<string, string>>({})
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const testing = ref(false)
const evalBusy = ref(false)
const lastEval = ref<any | null>(null)

const active = computed(() => assistant.value?.adapter === 'ollama')
// Activable dès qu'une adresse est enregistrée : c'est la seule condition du serveur (409 ollama_not_configured sinon).
const canActivate = computed(() => Boolean(ollama.value?.ollama_configured))
const testOk = computed(() => lastTest.value?.status === 'ok')
const isHttps = computed(() => form.url.trim().toLowerCase().startsWith('https://'))
const lastTest = computed<TestResult | null>(() => ollama.value?.last_test_result || null)
const testUnverified = computed(() => lastTest.value?.status === 'ok' && lastTest.value?.tls_verified === false)
const savedUrl = computed(() => ollama.value?.url || null)
const savedVerify = computed(() => (savedUrl.value?.startsWith('https://') ? ollama.value?.verify_certificate : null))
const urlDirty = computed(() => Boolean(savedUrl.value) && form.url.trim().replace(/\/$/, '') !== savedUrl.value)
const modelList = computed(() => models.value?.models || [])
// « Tester » vérifie la configuration enregistrée : une saisie en attente (jeton collé, nouvelle adresse…)
// serait ignorée, d'où un enregistrement préalable.
const pending = computed(() =>
  !savedUrl.value
  || urlDirty.value
  || Boolean(form.token.trim())
  || Boolean(form.caPem.trim())
  || form.clearToken
  || form.model.trim() !== (ollama.value?.model || '')
  || (isHttps.value && savedVerify.value !== null && form.verify !== savedVerify.value),
)
// Liste déroulante dès que le serveur enregistré a répondu avec au moins un modèle ; saisie libre sinon.
const useSelect = computed(() => !manualModel.value && Boolean(savedUrl.value) && !urlDirty.value && modelList.value.length > 0)
const modelOptions = computed(() => {
  const list = [...modelList.value]
  if (form.model && !list.includes(form.model)) list.unshift(form.model)
  return list
})
const modelAbsent = computed(() => Boolean(form.model) && modelList.value.length > 0 && !modelList.value.includes(form.model) && !modelList.value.includes(`${form.model}:latest`))

async function loadOllama() {
  const v = await api.get<OllamaView>('/admin/ollama')
  ollama.value = v
  if (v.url) form.url = v.url
  if (v.model) form.model = v.model
  form.verify = v.verify_certificate !== false
}

async function refreshModels() {
  if (!ollama.value?.url) return
  loadingModels.value = true
  try {
    models.value = await withTimeout(api.post<TestResult>('/admin/ollama/models'))
    if (!form.model && models.value.models?.length) form.model = models.value.models[0]!
  } catch (e) {
    models.value = { status: 'failed', message: probeError(e), at: new Date().toISOString() }
  } finally {
    loadingModels.value = false
  }
}

async function loadAssistant() {
  assistant.value = await api.get('/admin/assistant')
  adapter.value = assistant.value.adapter
  scenario.value = assistant.value.scenario
  analysisDisabled.value = (assistant.value.routing?.disabled_roles || []).includes('analysis')
}

onMounted(async () => {
  try {
    await Promise.all([loadOllama(), loadAssistant()])
    if (useRoute().hash === '#activation') nextTick(() => document.getElementById('activation')?.scrollIntoView())
    refreshModels()
    lastEval.value = (await api.get('/admin/assistant/eval')).items?.[0] || null
  } catch (e) {
    error.value = errorText(e)
  }
})

function clearMessages() {
  error.value = null
  notice.value = null
  for (const k of Object.keys(fieldErrors)) delete fieldErrors[k]
}

async function save(): Promise<boolean> {
  clearMessages()
  busy.value = true
  try {
    const body: Record<string, string | boolean> = { url: form.url.trim() }
    if (form.model.trim()) body.model = form.model.trim()
    if (isHttps.value) body.verify_certificate = form.verify
    if (isHttps.value && form.caPem.trim()) body.ca_pem = form.caPem.trim()
    if (isHttps.value && form.token.trim()) body.api_token = form.token.trim()
    else if (form.clearToken) body.clear_api_token = true
    const hadModels = modelList.value.length > 0 && !urlDirty.value
    ollama.value = await guarded('enregistrer le serveur Ollama', () => api.put<OllamaView>('/admin/ollama', body))
    form.caPem = ''
    form.token = ''
    form.clearToken = false
    form.verify = ollama.value.verify_certificate !== false
    if (!hadModels) await refreshModels()
    notice.value = ollama.value.model
      ? 'Serveur Ollama enregistré. Testez-le, puis activez l’assistant.'
      : modelList.value.length
        ? 'Adresse enregistrée. Choisissez le modèle dans la liste, puis enregistrez de nouveau.'
        : 'Adresse enregistrée. Aucun modèle n’a pu être lu sur le serveur : saisissez son nom.'
    return true
  } catch (e) {
    if (e instanceof StepUpCancelled) return false
    if (e instanceof ApiError && e.field) fieldErrors[e.field.replace(/^\//, '')] = e.message
    else error.value = errorText(e)
    return false
  } finally {
    busy.value = false
  }
}

async function test() {
  if (pending.value) {
    if (!(await save())) return
  } else {
    clearMessages()
  }
  testing.value = true
  try {
    const res = await withTimeout(api.post<TestResult>('/admin/ollama/test'))
    if (res.models) models.value = { ...res, status: res.models.length ? 'ok' : 'failed' }
    await loadOllama()
    // Un échec identique au précédent ne changeait rien à l'écran : le résultat est toujours annoncé.
    if (res.status !== 'ok') error.value = `Test terminé à ${time(res.at)} : échec. ${res.message}`
    else if (!active.value) notice.value = 'Connexion réussie. Activez l’assistant pour le rendre disponible aux opérateurs.'
    else notice.value = `Test terminé à ${time(res.at)} : connexion réussie.`
  } catch (e) {
    error.value = probeError(e)
  } finally {
    testing.value = false
  }
}

// L'activation ne propose qu'Ollama sur site ; l'adaptateur fictif reste réservé aux démonstrations et aux tests.
async function saveAssistant(target?: 'ollama' | 'disabled') {
  clearMessages()
  busy.value = true
  try {
    const next = target ?? adapter.value
    await api.put('/admin/assistant', {
      adapter: next,
      scenario: scenario.value,
      routing: { disabled_roles: analysisDisabled.value ? ['analysis'] : [] },
    })
    await Promise.all([loadAssistant(), loadOllama()])
    notice.value = target === 'ollama'
      ? `Assistant activé avec Ollama sur site${ollama.value?.model ? ` (modèle ${ollama.value.model})` : ''}.`
      : target === 'disabled'
        ? 'Assistant désactivé. Le formulaire de demande reste complet.'
        : `Option enregistrée${analysisDisabled.value ? ' : analyse indisponible' : ' : analyse disponible'}.`
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function runEval() {
  clearMessages()
  evalBusy.value = true
  try {
    lastEval.value = await api.post('/admin/assistant/eval', {
      adapter: adapter.value === 'disabled' ? undefined : adapter.value,
      scenario: adapter.value === 'fake' ? scenario.value : undefined,
    })
    notice.value = lastEval.value.verdict === 'passed'
      ? `Qualification réussie pour ${lastEval.value.model} (${lastEval.value.prompt_id}).`
      : `Qualification échouée : ${(lastEval.value.failure_codes || []).join(', ') || 'voir le rapport'}.`
  } catch (e) {
    error.value = errorText(e)
  } finally {
    evalBusy.value = false
  }
}
</script>

<template>
  <div>
    <StepUpDialog />
    <header class="page-head">
      <h1>Assistant IA</h1>
      <p>
        L’assistant aide à rédiger une demande et à comprendre un échec. Il fonctionne avec un serveur Ollama
        de votre réseau : aucune donnée ne part vers un service cloud. Il ne soumet, n’approuve ni ne déploie rien.
      </p>
    </header>

    <p v-if="error" class="banner bad" role="alert">{{ error }}</p>
    <p
      v-if="ollama?.url?.startsWith('https://') && ollama?.verify_certificate === false"
      class="banner warn" role="status" data-testid="ollama-tls-disabled"
    >
      <strong>Vérification du certificat désactivée.</strong> L’identité du serveur Ollama n’est pas garantie.
      Importez son autorité puis réactivez la vérification.
    </p>
    <p v-if="notice" class="banner ok" role="status" data-testid="assistant-saved">{{ notice }}</p>

    <section class="card" aria-labelledby="ollama-titre" data-testid="ollama-admin">
      <h2 id="ollama-titre">
        Serveur Ollama
        <span v-if="ollama?.ollama_configured" class="badge ok">configuré</span>
        <span v-else class="badge neutral">non configuré</span>
      </h2>
      <p v-if="ollama?.from_environment" class="hint">
        Un serveur est défini par l’environnement de l’appliance ; une adresse enregistrée ici le remplace.
      </p>
      <form novalidate data-testid="ollama-form" @submit.prevent="save">
        <div class="grid-2">
          <div class="field">
            <label for="ol-url">Adresse du serveur</label>
            <input
              id="ol-url" v-model="form.url" type="url" inputmode="url" autocomplete="off" spellcheck="false"
              placeholder="http://ia.exemple.lan:11434" required data-testid="ollama-url"
              :aria-invalid="Boolean(fieldErrors.url)" aria-describedby="ol-url-hint ol-url-err"
            >
            <p id="ol-url-hint" class="hint">Port 11434 par défaut. Sur le serveur, Ollama doit écouter sur le réseau (OLLAMA_HOST=0.0.0.0).</p>
            <p v-if="fieldErrors.url" id="ol-url-err" class="field-error">{{ fieldErrors.url }}</p>
          </div>
          <div class="field">
            <label for="ol-model">Modèle</label>
            <div class="model-row">
              <select
                v-if="useSelect" id="ol-model" v-model="form.model" data-testid="ollama-model-select"
                :aria-invalid="Boolean(fieldErrors.model)" aria-describedby="ol-model-hint ol-model-err"
              >
                <option v-for="m in modelOptions" :key="m" :value="m">
                  {{ m }}{{ modelList.includes(m) ? '' : ' (absent du serveur)' }}
                </option>
              </select>
              <input
                v-else id="ol-model" v-model="form.model" type="text" autocomplete="off" spellcheck="false"
                placeholder="llama3.1:8b" data-testid="ollama-model"
                :aria-invalid="Boolean(fieldErrors.model)" aria-describedby="ol-model-hint ol-model-err"
              >
              <button
                type="button" class="icon-btn" :disabled="loadingModels || !savedUrl || urlDirty"
                data-testid="ollama-models-refresh" :aria-label="loadingModels ? 'Lecture en cours' : 'Rafraîchir la liste'"
                :title="'Rafraîchir la liste des modèles'" @click="refreshModels"
              >
                <span aria-hidden="true" :class="{ spin: loadingModels }">↻</span>
              </button>
            </div>
            <p id="ol-model-hint" class="hint" data-testid="ollama-models-hint">
              <template v-if="!savedUrl">Enregistrez d’abord l’adresse : la liste des modèles installés sera lue sur le serveur.</template>
              <template v-else-if="urlDirty">Adresse modifiée : enregistrez-la pour lire ses modèles.</template>
              <template v-else-if="loadingModels">Lecture des modèles installés…</template>
              <template v-else-if="useSelect">
                {{ modelList.length }} modèle{{ modelList.length > 1 ? 's' : '' }} installé{{ modelList.length > 1 ? 's' : '' }} sur le serveur<template v-if="models?.at">, liste lue à <span data-testid="ollama-models-at">{{ time(models.at) }}</span></template>.
                <button type="button" class="linklike" data-testid="ollama-model-manual" @click="manualModel = true">Saisir un autre nom</button>
              </template>
              <template v-else-if="models && models.status !== 'ok'">
                <span class="field-error" data-testid="ollama-models-error">Liste indisponible<template v-if="models.at"> (lue à <span data-testid="ollama-models-at">{{ time(models.at) }}</span>)</template> : {{ models.message }}</span>
                Saisissez le nom exact affiché par <code>ollama list</code>.
              </template>
              <template v-else>
                Nom exact tel qu’affiché par <code>ollama list</code>.
                <button v-if="modelList.length" type="button" class="linklike" @click="manualModel = false">Choisir dans la liste</button>
              </template>
            </p>
            <p v-if="modelAbsent && useSelect" class="field-error">Ce modèle n’est pas installé sur le serveur (ollama pull {{ form.model }}).</p>
            <p v-if="fieldErrors.model" id="ol-model-err" class="field-error">{{ fieldErrors.model }}</p>
          </div>
        </div>
        <TlsVerifyToggle v-if="isHttps" id="ollama" v-model="form.verify" server="du serveur Ollama" :saved="savedVerify" />
        <div v-if="isHttps" class="field">
          <label for="ol-ca">
            Certificat de l’autorité (PEM, facultatif)
            <span v-if="ollama?.ca_imported" class="badge ok">importé</span>
          </label>
          <textarea id="ol-ca" v-model="form.caPem" rows="4" spellcheck="false" class="mono" placeholder="-----BEGIN CERTIFICATE-----" />
          <p class="hint">Nécessaire si le certificat du serveur est signé par une autorité interne.</p>
          <p v-if="fieldErrors.ca_pem" class="field-error">{{ fieldErrors.ca_pem }}</p>
        </div>
        <div class="field">
          <label for="ol-token">
            Jeton d’accès (facultatif)
            <span v-if="ollama?.api_token" class="badge ok" data-testid="ollama-token-set">défini</span>
          </label>
          <input
            id="ol-token" v-model="form.token" type="password" autocomplete="new-password" spellcheck="false"
            data-testid="ollama-token" :disabled="!isHttps" aria-describedby="ol-token-hint ol-token-err"
            :aria-invalid="Boolean(fieldErrors.api_token)"
            :placeholder="ollama?.api_token ? 'laisser vide pour conserver' : ''"
          >
          <p id="ol-token-hint" class="hint">
            <template v-if="!isHttps">Un jeton ne s’envoie qu’à une adresse https : en HTTP, il circulerait en clair.</template>
            <template v-else>
              Si Ollama est derrière un proxy qui exige une clé API : collez le jeton seul, il sera envoyé en en-tête
              <code>Authorization: Bearer</code>. Chiffré côté serveur, jamais réaffiché.
            </template>
          </p>
          <p v-if="ollama?.api_token && urlDirty" class="field-error" data-testid="ollama-token-moved">
            Adresse modifiée : le jeton enregistré sera effacé. Ressaisissez-le pour le nouveau serveur.
          </p>
          <label v-if="ollama?.api_token && !form.token" class="check">
            <input v-model="form.clearToken" type="checkbox" data-testid="ollama-token-clear">
            Effacer le jeton enregistré
          </label>
          <p v-if="fieldErrors.api_token" id="ol-token-err" class="field-error">{{ fieldErrors.api_token }}</p>
          <p v-if="fieldErrors.clear_api_token" class="field-error">{{ fieldErrors.clear_api_token }}</p>
        </div>
        <p v-if="ollama?.unencrypted" class="banner warn" data-testid="ollama-unencrypted">
          Liaison en HTTP : les échanges avec Ollama ne sont pas chiffrés. Acceptable sur un réseau d’administration
          maîtrisé ; sinon placez Ollama derrière HTTPS.
        </p>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy" data-testid="ollama-save">Enregistrer</button>
          <button type="button" :disabled="testing || busy || (!ollama?.url && !form.url.trim())" data-testid="ollama-test" @click="test">
            {{ testing ? 'Test en cours…' : pending ? 'Enregistrer et tester' : 'Tester la connexion' }}
          </button>
        </div>
      </form>
      <div v-if="lastTest" class="result-line" role="status" data-testid="ollama-test-result">
        <span class="badge" :class="testUnverified ? 'warn' : lastTest.status === 'ok' ? 'ok' : 'bad'">
          {{ testUnverified ? 'connexion non vérifiée' : lastTest.status === 'ok' ? 'connexion vérifiée' : 'échec' }}
        </span>
        <span>{{ lastTest.message }}</span>
        <span class="muted small">{{ dateTime(ollama?.last_test_at) }}</span>
        <button
          v-if="testOk && !active" type="button" class="primary" :disabled="busy"
          data-testid="ollama-activate" @click="saveAssistant('ollama')"
        >Activer l’assistant</button>
      </div>
    </section>

    <section v-if="assistant" id="activation" class="card" aria-labelledby="assistant-admin-title" data-testid="assistant-admin">
      <h2 id="assistant-admin-title">
        Activation
        <span v-if="active" class="badge ok" data-testid="assistant-state">actif (Ollama sur site)</span>
        <SimBadge v-else-if="assistant.simulated" label="Assistant fictif" />
        <span v-else class="badge neutral" data-testid="assistant-state">désactivé</span>
      </h2>
      <p class="small" data-testid="assistant-activation-state">
        <template v-if="active">
          Les opérateurs utilisent l’assistant avec votre serveur Ollama{{ ollama?.model ? ` (modèle ${ollama.model})` : '' }}.
          Aucun repli cloud.
        </template>
        <template v-else-if="!canActivate">
          Enregistrez d’abord l’adresse du serveur Ollama ci-dessus : l’assistant ne fonctionne qu’avec un modèle sur site.
        </template>
        <template v-else-if="assistant.simulated">
          L’assistant fictif de démonstration est actif. Activez Ollama pour utiliser votre serveur.
        </template>
        <template v-else-if="testOk">
          Le serveur Ollama répond. Il reste à activer l’assistant pour le rendre disponible aux opérateurs.
        </template>
        <template v-else>
          Le serveur Ollama est enregistré, mais l’assistant n’est pas encore activé. Testez la connexion, puis activez-le.
        </template>
      </p>
      <div class="actions">
        <button
          v-if="!active" type="button" class="primary" :disabled="busy || !canActivate"
          data-testid="assistant-activate" @click="saveAssistant('ollama')"
        >Activer l’assistant</button>
        <button
          v-if="assistant.adapter !== 'disabled'" type="button" :disabled="busy"
          data-testid="assistant-deactivate" @click="saveAssistant('disabled')"
        >Désactiver l’assistant</button>
      </div>
      <div v-if="assistant.simulated" class="field">
        <label for="assistant-scenario">Scénario de démonstration</label>
        <select id="assistant-scenario" v-model="scenario" data-testid="assistant-scenario">
          <option v-for="s in assistant.scenarios" :key="s" :value="s">{{ s }}</option>
        </select>
      </div>
      <p class="hint">Désactivé ou indisponible, le formulaire de demande reste complet ; les contrôles et l’approbation sont les mêmes.</p>
      <form @submit.prevent="saveAssistant()">
        <div class="field">
          <label class="check">
            <input v-model="analysisDisabled" type="checkbox" data-testid="analysis-disabled">
            Désactiver l’analyse (explications et diagnostics) ; la rédaction reste disponible
          </label>
        </div>
        <button type="submit" :disabled="busy" data-testid="assistant-save">Enregistrer l’option</button>
      </form>
      <p v-if="assistant.routing" class="small muted" data-testid="assistant-routing">
        Routage serveur : rédaction {{ assistant.routing.routes?.draft?.available === false ? 'indisponible' : 'ok' }},
        analyse {{ assistant.routing.routes?.explain?.available === false ? 'indisponible' : 'ok' }}.
        Aucun repli cloud.
      </p>

      <h3 id="assistant-eval-title">Banc d’évaluation</h3>
      <p class="hint">
        Rejoue des conversations de référence avant de changer de modèle (<code>{{ assistant.prompt_id || '—' }}</code>).
        N’écrit ni demande, ni approbation, ni job.
      </p>
      <div class="actions">
        <button type="button" :disabled="evalBusy || adapter === 'disabled'" data-testid="assistant-eval-run" @click="runEval">
          {{ evalBusy ? 'Évaluation en cours…' : 'Lancer l’évaluation' }}
        </button>
      </div>
      <div v-if="lastEval" class="small eval" data-testid="assistant-eval-report">
        <span class="badge" :class="lastEval.verdict === 'passed' ? 'ok' : 'bad'" data-testid="assistant-eval-verdict">
          {{ lastEval.verdict === 'passed' ? 'qualifié' : 'échoué' }}
        </span>
        <span class="muted"> · {{ lastEval.model }} · {{ lastEval.prompt_id }}</span>
        <span v-if="lastEval.failure_codes?.length" class="muted"> · {{ lastEval.failure_codes.join(', ') }}</span>
        <div class="muted">
          questions inutiles {{ lastEval.metrics?.unnecessary_questions ?? 0 }},
          besoin résolu {{ lastEval.metrics?.need_resolved ?? 0 }}/{{ lastEval.metrics?.fixtures ?? 0 }},
          prod par défaut {{ lastEval.metrics?.production_defaults ?? 0 }},
          VLAN {{ lastEval.metrics?.vlan_questions ?? 0 }}
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.card h2 { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.mono { font-family: var(--font-mono); font-size: 0.64rem; }
.result-line { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin: 0.9rem 0 0; overflow-wrap: anywhere; }
.model-row { display: flex; gap: 0.5rem; align-items: stretch; }
.model-row > select, .model-row > input { flex: 1; min-width: 0; }
.icon-btn { flex: none; min-width: 2.5rem; padding: 0 0.6rem; font-size: 0.84rem; }
.spin { display: inline-block; animation: spin 0.9s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .spin { animation: none; } }
.linklike { background: none; border: 0; padding: 0; min-height: 0; color: var(--primary-text); text-decoration: underline; cursor: pointer; font: inherit; }
label.check { display: flex; gap: 0.5rem; align-items: flex-start; font-weight: 450; }
label.check input { margin-top: 0.2rem; }
.result-line .primary { margin-left: auto; }
#activation .actions { margin: 0.75rem 0; }
h3 { margin: 1.5rem 0 0.25rem; font-size: 0.8rem; }
.eval { margin-top: 0.75rem; display: grid; gap: 0.25rem; }
</style>
