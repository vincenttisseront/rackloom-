<script setup lang="ts">
// Administration › Assistant IA : serveur Ollama sur site (URL, modèle, test), puis activation.
// L'assistant propose des brouillons ; il ne soumet, n'approuve ni ne déploie rien. Aucun repli cloud.
import { StepUpCancelled } from '~/composables/useStepUp'

interface TestResult { status: string; code?: string; message: string; models?: string[]; model_present?: boolean }
interface OllamaView {
  ollama_configured: boolean
  model: string | null
  url: string | null
  ca_imported: boolean
  unencrypted: boolean
  from_environment: boolean
  last_test_at: string | null
  last_test_result: TestResult | null
  assistant: { adapter: string; available: boolean }
  profile: string
}

const api = useApi()
const { guarded } = useStepUp()
const ollama = ref<OllamaView | null>(null)
const assistant = ref<any | null>(null)
const form = reactive({ url: '', model: 'llama3.1:8b', caPem: '' })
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

const ADAPTERS: Record<string, string> = {
  ollama: 'Ollama (serveur sur site)',
  disabled: 'Désactivé',
  fake: 'Adaptateur fictif (démonstration)',
}
const adapters = computed(() =>
  (assistant.value?.adapters || ['ollama', 'disabled']).filter((a: string) => a !== 'fake' || ollama.value?.profile !== 'production'),
)
const isHttps = computed(() => form.url.trim().toLowerCase().startsWith('https://'))
const lastTest = computed(() => ollama.value?.last_test_result || null)

async function loadOllama() {
  const v = await api.get<OllamaView>('/admin/ollama')
  ollama.value = v
  if (v.url) form.url = v.url
  if (v.model) form.model = v.model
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

async function save() {
  clearMessages()
  busy.value = true
  try {
    const body: Record<string, string> = { url: form.url.trim(), model: form.model.trim() }
    if (isHttps.value && form.caPem.trim()) body.ca_pem = form.caPem.trim()
    ollama.value = await guarded('enregistrer le serveur Ollama', () => api.put<OllamaView>('/admin/ollama', body))
    form.caPem = ''
    notice.value = 'Serveur Ollama enregistré. Testez-le, puis activez l’assistant.'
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
    await api.post('/admin/ollama/test')
    await loadOllama()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    testing.value = false
  }
}

function pick(model: string) {
  form.model = model
}

async function saveAssistant() {
  clearMessages()
  busy.value = true
  try {
    await api.put('/admin/assistant', {
      adapter: adapter.value,
      scenario: scenario.value,
      routing: { disabled_roles: analysisDisabled.value ? ['analysis'] : [] },
    })
    await Promise.all([loadAssistant(), loadOllama()])
    notice.value = `Assistant : ${ADAPTERS[adapter.value] || adapter.value}${analysisDisabled.value ? ' ; analyse indisponible' : ''}.`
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
            <input
              id="ol-model" v-model="form.model" type="text" autocomplete="off" spellcheck="false"
              placeholder="llama3.1:8b" required data-testid="ollama-model"
              :aria-invalid="Boolean(fieldErrors.model)" aria-describedby="ol-model-hint ol-model-err"
            >
            <p id="ol-model-hint" class="hint">Nom exact tel qu’affiché par <code>ollama list</code>.</p>
            <p v-if="fieldErrors.model" id="ol-model-err" class="field-error">{{ fieldErrors.model }}</p>
          </div>
        </div>
        <div v-if="isHttps" class="field">
          <label for="ol-ca">
            Certificat de l’autorité (PEM, facultatif)
            <span v-if="ollama?.ca_imported" class="badge ok">importé</span>
          </label>
          <textarea id="ol-ca" v-model="form.caPem" rows="4" spellcheck="false" class="mono" placeholder="-----BEGIN CERTIFICATE-----" />
          <p class="hint">Nécessaire si le certificat du serveur est signé par une autorité interne.</p>
          <p v-if="fieldErrors.ca_pem" class="field-error">{{ fieldErrors.ca_pem }}</p>
        </div>
        <p v-if="ollama?.unencrypted" class="banner warn" data-testid="ollama-unencrypted">
          Liaison en HTTP : les échanges avec Ollama ne sont pas chiffrés. Acceptable sur un réseau d’administration
          maîtrisé ; sinon placez Ollama derrière HTTPS.
        </p>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy" data-testid="ollama-save">Enregistrer</button>
          <button type="button" :disabled="testing || !ollama?.url" data-testid="ollama-test" @click="test">
            {{ testing ? 'Test en cours…' : 'Tester la connexion' }}
          </button>
        </div>
      </form>
      <div v-if="lastTest" class="result-line" role="status" data-testid="ollama-test-result">
        <span class="badge" :class="lastTest.status === 'ok' ? 'ok' : 'bad'">
          {{ lastTest.status === 'ok' ? 'connexion vérifiée' : 'échec' }}
        </span>
        <span>{{ lastTest.message }}</span>
        <span class="muted small">{{ dateTime(ollama?.last_test_at) }}</span>
      </div>
      <div v-if="lastTest?.models?.length" class="models">
        <span class="small muted">Modèles installés :</span>
        <button
          v-for="m in lastTest.models" :key="m" type="button" class="chip"
          :aria-pressed="m === form.model" @click="pick(m)"
        >{{ m }}</button>
      </div>
    </section>

    <section v-if="assistant" class="card" aria-labelledby="assistant-admin-title" data-testid="assistant-admin">
      <h2 id="assistant-admin-title">
        Activation
        <span v-if="assistant.adapter === 'ollama'" class="badge ok" data-testid="assistant-state">actif (Ollama)</span>
        <SimBadge v-else-if="assistant.simulated" label="Assistant fictif" />
        <span v-else class="badge neutral" data-testid="assistant-state">désactivé</span>
      </h2>
      <p class="hint">Désactivé ou indisponible, le formulaire de demande reste complet ; les contrôles et l’approbation sont les mêmes.</p>
      <form @submit.prevent="saveAssistant">
        <div class="grid-2">
          <div class="field">
            <label for="assistant-adapter">Adaptateur</label>
            <select id="assistant-adapter" v-model="adapter" data-testid="assistant-adapter">
              <option v-for="a in adapters" :key="a" :value="a" :disabled="a === 'ollama' && !ollama?.ollama_configured">
                {{ ADAPTERS[a] || a }}{{ a === 'ollama' && !ollama?.ollama_configured ? ' — configurez d’abord le serveur' : '' }}
              </option>
            </select>
          </div>
          <div v-if="adapter === 'fake'" class="field">
            <label for="assistant-scenario">Scénario de démonstration</label>
            <select id="assistant-scenario" v-model="scenario">
              <option v-for="s in assistant.scenarios" :key="s" :value="s">{{ s }}</option>
            </select>
          </div>
        </div>
        <div class="field">
          <label class="check">
            <input v-model="analysisDisabled" type="checkbox" data-testid="analysis-disabled">
            Désactiver l’analyse (explications et diagnostics) ; la rédaction reste disponible
          </label>
        </div>
        <button type="submit" class="primary" :disabled="busy" data-testid="assistant-save">Enregistrer</button>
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
.mono { font-family: var(--font-mono); font-size: 0.8rem; }
.result-line { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin: 0.9rem 0 0; overflow-wrap: anywhere; }
.models { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem; margin-top: 0.75rem; }
.chip { font-family: var(--font-mono); font-size: 0.8rem; min-height: 28px; padding: 0.15rem 0.6rem; border-radius: 999px; }
.chip[aria-pressed="true"] { border-color: var(--primary-hover); color: var(--text); background: var(--info-soft); }
label.check { display: flex; gap: 0.5rem; align-items: flex-start; font-weight: 450; }
label.check input { margin-top: 0.2rem; }
h3 { margin: 1.5rem 0 0.25rem; font-size: 1rem; }
.eval { margin-top: 0.75rem; display: grid; gap: 0.25rem; }
</style>
