<script setup lang="ts">
// Parcours express « Déployer une application » : une phrase, six étapes. Tout est calculé par le serveur
// (lecture de la phrase, questions, prérequis, plan) ; la page n'affiche que ce qu'il renvoie et ne décide
// rien. L'envoi ouvre la demande de livraison ordinaire ; l'approbation et l'exécution sont celles de la
// demande, suivies ici et sur sa page.
const api = useApi()
const route = useRoute()

const STEPS = [
  { id: 'besoin', title: 'Comprendre le besoin' },
  { id: 'prerequis', title: 'Vérifier les prérequis' },
  { id: 'complements', title: 'Compléter' },
  { id: 'plan', title: 'Plan de déploiement' },
  { id: 'approbation', title: 'Valider et approuver' },
  { id: 'execution', title: 'Exécuter et vérifier' },
]
const step = ref(0)
const text = ref('')
const selection = reactive<Record<string, any>>({})
const notBeforeLocal = ref('')
const result = ref<any | null>(null)
const submitted = ref<{ change_id: string; ref: string } | null>(null)
const change = ref<any | null>(null)
const busy = ref(false)
const error = ref<string | null>(null)

const EXAMPLE = 'Déploie la nouvelle version de mon application de facturation sur la VM de staging déjà utilisée par l’équipe Finance.'
const originTone: Record<string, string> = { explicit: 'ok', known: 'info', proposed: 'warn', chosen: 'ok', missing: 'bad' }
const statusTone: Record<string, string> = {
  validated: 'ok', to_confirm: 'warn', to_complete: 'warn', blocking: 'bad',
  unavailable: 'neutral', unverified: 'neutral', simulated: 'sim',
}

const reading = computed(() => result.value?.reading || null)
const hasSecret = computed(() => !!reading.value?.has_secret)
const checks = computed<any[]>(() => result.value?.checks || [])
const counts = computed(() => {
  const out: Record<string, number> = {}
  for (const c of checks.value) out[c.status] = (out[c.status] || 0) + 1
  return out
})
const confirmChecks = computed(() => checks.value.filter(c => (c.id === 'replace' || c.id === 'post_checks')))

// Brouillon : la phrase n'est jamais gardée quand le serveur y a vu un secret.
const draft = useDraft({
  wizard: 'deployer',
  step,
  snapshot: () => ({ text: hasSecret.value ? '' : text.value, selection: { ...selection }, not_before: notBeforeLocal.value }),
  restore: (data, s) => {
    text.value = String(data.text || '')
    for (const k of Object.keys(selection)) delete selection[k]
    Object.assign(selection, data.selection || {})
    notBeforeLocal.value = String(data.not_before || '')
    step.value = Math.min(Number(s) || 0, 3)
    if (text.value.trim()) void evaluate()
  },
  title: () => reading.value?.summary || text.value.slice(0, 80),
  enabled: () => !submitted.value,
})

onMounted(async () => {
  const q = route.query.demande
  if (typeof q === 'string' && /^[0-9a-f-]{36}$/.test(q)) {
    submitted.value = { change_id: q, ref: '' }
    await loadChange()
    step.value = change.value?.deployment_brief?.execution?.final ? 5 : 4
    return
  }
  await draft.check()
})

function localToIso(value: string): string | null {
  if (!value) return null
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? null : d.toISOString()
}

function body() {
  const sel: Record<string, any> = {}
  for (const [k, v] of Object.entries(selection)) if (v !== undefined && v !== null && v !== '') sel[k] = v
  if (sel.moment === 'not_before') {
    const iso = localToIso(notBeforeLocal.value)
    if (iso) sel.not_before = iso
  } else {
    delete sel.not_before
  }
  return { text: text.value, selection: sel }
}

async function evaluate() {
  if (!text.value.trim()) return
  busy.value = true
  error.value = null
  try {
    result.value = await api.post('/express/deploy/evaluate', body())
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function understand() {
  await evaluate()
}

function choose(field: string, value: any) {
  selection[field] = value
  // Changer de projet ou d'environnement invalide les choix qui en dépendent : le serveur relit tout.
  if (field === 'project') for (const k of ['application', 'environment', 'host', 'version']) delete selection[k]
  if (field === 'application') delete selection.version
  if (field === 'environment') delete selection.host
  void evaluate()
}

function confirm(key: 'confirm_replace' | 'confirm_controls', value: boolean) {
  selection[key] = value
  void evaluate()
}

function goTo(target: string | null | undefined) {
  const i = STEPS.findIndex(s => s.id === target)
  if (i >= 0) step.value = i
}

async function next() {
  if (step.value === 0) {
    await evaluate()
    if (!result.value || error.value) return
  }
  step.value = Math.min(step.value + 1, 3)
}

async function submit() {
  if (!result.value?.plan) return
  busy.value = true
  error.value = null
  try {
    submitted.value = await api.post('/express/deploy/submit', { ...body(), expected_digest: result.value.plan.digest })
    await draft.clear()
    await loadChange()
    step.value = 4
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot' || e?.code === 'express_not_ready') await evaluate()
  } finally {
    busy.value = false
  }
}

async function loadChange() {
  if (!submitted.value) return
  try {
    change.value = await api.get(`/changes/${submitted.value.change_id}`)
    if (!submitted.value.ref) submitted.value.ref = change.value.ref
  } catch (e) {
    error.value = errorText(e)
  }
}

// Une question à laquelle la personne a répondu reste affichée, pour qu'elle puisse changer d'avis ; elle
// disparaît seulement quand la phrase fournit l'information ou quand Rackloom la connaît.
const asked = ref<Record<string, any>>({})
watch(reading, (r) => {
  if (!r) return
  const next: Record<string, any> = {}
  for (const q of r.questions || []) next[q.field] = q
  for (const [field, q] of Object.entries(asked.value)) {
    const f = (r.fields || []).find((x: any) => x.id === field)
    if (!next[field] && f?.origin === 'chosen') next[field] = q
  }
  asked.value = next
})
const momentQuestion = computed(() => asked.value.moment || null)
const otherQuestions = computed(() => Object.values(asked.value).filter((q: any) => q.field !== 'moment'))
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Déployer une application</h1>
        <p class="small muted">
          Décrivez en une phrase le déploiement d’une application sur une VM qui existe déjà. Rackloom retrouve ce
          qu’il sait, pose seulement les questions manquantes, vérifie les prérequis et prépare la demande à approuver.
          Aucune VM n’est créée.
        </p>
      </div>
    </div>
    <DraftBanner :draft="draft" :steps="STEPS" />
    <div v-if="error" class="banner bad" role="alert" data-testid="deployer-error">{{ error }}</div>

    <section class="card" aria-labelledby="deployer-title" data-testid="deployer">
      <h2 id="deployer-title" class="sr-only">Étapes du déploiement</h2>
      <WizardSteps :steps="STEPS" :current="step" label="Étapes du déploiement" @go="i => (step = i)" />

      <!-- 1. Comprendre le besoin -->
      <div v-if="step === 0" data-testid="deployer-step-besoin">
        <div class="question wide">
          <div class="q-main">
            <label for="d-text" class="q-label">Votre demande</label>
            <textarea
              id="d-text" v-model="text" rows="3" maxlength="500" :placeholder="EXAMPLE" data-testid="deployer-text"
              aria-describedby="d-text-help"
            />
            <p id="d-text-help" class="small muted">
              En mots de métier : l’application, l’environnement, la VM déjà utilisée, le moment souhaité. N’écrivez
              jamais de secret, d’adresse ni de chemin : Rackloom ne les reprend pas.
            </p>
            <div class="actions">
              <button type="button" :disabled="busy || !text.trim()" data-testid="deployer-understand" @click="understand">Comprendre la demande</button>
              <button v-if="!text.trim()" type="button" class="small-btn" data-testid="deployer-example" @click="text = EXAMPLE">Utiliser l’exemple</button>
            </div>
          </div>
          <StepCoach
            wizard="deployer" step="besoin" title="Comprendre le besoin" :values="{ request_text: text }"
            help="L’assistant peut reformuler ou demander une précision ; une proposition reste un brouillon que vous appliquez ou écartez."
            @apply="(f: string, v: any) => { if (f === 'request_text') text = String(v) }"
          />
        </div>

        <template v-if="reading">
          <div v-for="w in reading.warnings" :key="w.code" class="banner warn" role="alert" :data-testid="`deployer-warning-${w.code}`">{{ w.message }}</div>
          <div v-for="(inc, i) in reading.incoherences" :key="i" class="banner warn" :data-testid="`deployer-incoherence-${inc.code}`">{{ inc.message }}</div>
          <h3>Ce que Rackloom a compris</h3>
          <p class="small" data-testid="deployer-summary">{{ reading.summary }}</p>
          <div class="table-scroll">
            <table data-testid="deployer-reading">
              <thead><tr><th scope="col">Information</th><th scope="col">Valeur</th><th scope="col">Origine</th></tr></thead>
              <tbody>
                <tr v-for="f in reading.fields" :key="f.id" :data-testid="`reading-${f.id}`">
                  <th scope="row">{{ f.label }}</th>
                  <td>{{ f.display || '—' }}<div v-if="f.note" class="small muted">{{ f.note }}</div></td>
                  <td><span class="badge" :class="originTone[f.origin]" :data-testid="`origin-${f.id}`">{{ f.origin_label }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </div>

      <!-- 2. Vérifier les prérequis -->
      <div v-else-if="step === 1 && result" data-testid="deployer-step-prerequis">
        <p class="small">
          <span v-for="(n, s) in counts" :key="s" class="count-chip"><span class="badge" :class="statusTone[s]">{{ result.status_labels[s] }}</span> {{ n }}</span>
        </p>
        <div class="table-scroll">
          <table data-testid="deployer-checks">
            <thead><tr><th scope="col">Contrôle</th><th scope="col">État</th><th scope="col">Détail</th><th scope="col">Action suivante</th></tr></thead>
            <tbody>
              <tr v-for="c in checks" :key="c.id" :data-testid="`check-${c.id}`">
                <th scope="row">{{ c.label }}</th>
                <td><span class="badge" :class="statusTone[c.status]" :data-testid="`check-status-${c.id}`">{{ c.status_label }}</span></td>
                <td class="small">{{ c.detail }}</td>
                <td class="small">
                  <template v-if="c.next">
                    <NuxtLink v-if="c.next.to" :to="c.next.to">{{ c.next.label }}</NuxtLink>
                    <button v-else-if="c.next.step" type="button" class="small-btn" @click="goTo(c.next.step)">{{ c.next.label }}</button>
                    <span v-else>{{ c.next.label }}</span>
                  </template>
                  <span v-else class="muted">—</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="small muted">
          « Non vérifié », « Non disponible » et « Simulé » sont des limitations : elles restent affichées et ne
          deviennent jamais un succès. Vous pouvez enregistrer le brouillon et revenir plus tard.
        </p>
        <StepCoach wizard="deployer" step="prerequis" title="Vérifier les prérequis" :observed="result.blockers.map((b: any) => b.id)" />
      </div>

      <!-- 3. Compléter les informations manquantes -->
      <div v-else-if="step === 2 && result" data-testid="deployer-step-complements">
        <p v-if="!otherQuestions.length && !momentQuestion && !confirmChecks.length" class="small" data-testid="deployer-nothing-missing">
          Rien ne manque : Rackloom a retrouvé toutes les informations nécessaires.
        </p>
        <fieldset v-for="q in otherQuestions" :key="q.field" class="choice-set" :data-testid="`question-${q.field}`">
          <legend>{{ q.text }}</legend>
          <p v-if="q.note" class="small muted">{{ q.note }}</p>
          <label v-for="c in q.choices" :key="String(c.value)" class="check">
            <input
              type="radio" :name="`q-${q.field}`" :value="c.value" :checked="selection[q.field] === c.value"
              :data-testid="`choice-${q.field}-${c.value}`" @change="choose(q.field, c.value)"
            >
            {{ c.label }}<span v-if="q.proposed === c.value" class="badge warn">Proposé</span>
          </label>
        </fieldset>
        <fieldset v-if="momentQuestion" class="choice-set" data-testid="question-moment">
          <legend>{{ momentQuestion.text }}</legend>
          <p v-if="momentQuestion.note" class="small muted">{{ momentQuestion.note }}</p>
          <label v-for="c in momentQuestion.choices" :key="c.value" class="check">
            <input type="radio" name="q-moment" :value="c.value" :checked="selection.moment === c.value" :data-testid="`choice-moment-${c.value}`" @change="choose('moment', c.value)">
            {{ c.label }}<span v-if="momentQuestion.proposed === c.value" class="badge warn">Proposé</span>
          </label>
          <div v-if="selection.moment === 'not_before'">
            <label for="d-not-before" class="q-label">Pas avant</label>
            <input id="d-not-before" v-model="notBeforeLocal" type="datetime-local" data-testid="deployer-not-before" @change="evaluate">
          </div>
        </fieldset>
        <fieldset v-for="c in confirmChecks" :key="c.id" class="choice-set" :data-testid="`confirm-${c.id}`">
          <legend>{{ c.label }}</legend>
          <p class="small">{{ c.detail }}</p>
          <label class="check">
            <input
              type="checkbox" :checked="c.id === 'replace' ? !!selection.confirm_replace : !!selection.confirm_controls"
              :data-testid="`confirm-input-${c.id}`"
              @change="(e: Event) => confirm(c.id === 'replace' ? 'confirm_replace' : 'confirm_controls', (e.target as HTMLInputElement).checked)"
            >
            {{ c.id === 'replace' ? 'Je confirme le remplacement de la version en service' : 'Je confirme les contrôles prévus après le déploiement' }}
          </label>
        </fieldset>
        <StepCoach wizard="deployer" step="complements" title="Compléter les informations manquantes" />
      </div>

      <!-- 4. Plan de déploiement -->
      <div v-else-if="step === 3 && result" data-testid="deployer-step-plan">
        <div v-if="!result.plan" class="banner warn" data-testid="deployer-no-plan">
          <p><strong>Le plan ne peut pas encore être présenté.</strong> Points à régler :</p>
          <ul><li v-for="b in result.blockers" :key="b.id">{{ b.label }} : {{ b.detail }}</li></ul>
        </div>
        <template v-else>
          <p class="small" data-testid="plan-nature"><strong>{{ result.plan.nature }}</strong></p>
          <dl class="kv" data-testid="deployer-plan">
            <dt>Ce qui sera déployé</dt><dd>{{ result.plan.what }} <span class="badge prov">{{ result.plan.origins.application }}</span></dd>
            <dt>Depuis</dt><dd>{{ result.plan.source }}<div v-if="result.plan.repository" class="small muted">Dépôt déclaré : {{ result.plan.repository }} (accès non vérifié)</div></dd>
            <dt>Vers la VM</dt><dd>{{ result.plan.target }} <span class="badge prov">{{ result.plan.origins.host }}</span></dd>
            <dt>Environnement</dt><dd>{{ result.plan.environment }} <span v-if="result.plan.is_production" class="badge warn prod-badge">Production</span></dd>
            <dt>Version en service</dt><dd data-testid="plan-current">{{ result.plan.current_version ? `Version ${result.plan.current_version}` : 'Rien en service' }}<span v-if="result.plan.current_simulated" class="muted"> (livraison simulée)</span></dd>
            <dt>Version mise en service</dt><dd data-testid="plan-new">Version {{ result.plan.new_version }} <span class="badge prov">{{ result.plan.origins.version }}</span></dd>
            <dt>Fenêtre prévue</dt><dd>{{ result.plan.window }}</dd>
            <dt>Approbation</dt><dd>{{ result.plan.approvers.join(', ') }}<div class="small muted">{{ result.plan.approval_rule }}</div></dd>
            <dt>Retour arrière</dt><dd data-testid="plan-rollback">{{ result.plan.rollback }}</dd>
          </dl>
          <div class="plan-grid">
            <div><h3>Ce qui sera modifié</h3><ul data-testid="plan-modified"><li v-for="(m, i) in result.plan.modified" :key="i">{{ m }}</li></ul><p class="small muted">{{ result.plan.interruption }}</p></div>
            <div><h3>Ce qui restera inchangé</h3><ul data-testid="plan-unchanged"><li v-for="(m, i) in result.plan.unchanged" :key="i">{{ m }}</li></ul></div>
            <div><h3>Sauvegardé avant modification</h3><ul data-testid="plan-saved"><li v-for="(m, i) in result.plan.saved" :key="i">{{ m }}</li></ul></div>
            <div><h3>Contrôles prévus</h3><ul><li v-for="(m, i) in result.plan.controls" :key="i">{{ m }}</li></ul></div>
          </div>
          <div class="banner info" data-testid="plan-limitations">
            <p><strong>Limites et éléments non vérifiés</strong></p>
            <ul><li v-for="(l, i) in result.plan.limitations" :key="i"><span class="badge" :class="statusTone[l.status]">{{ l.status_label }}</span> {{ l.label }} : {{ l.detail }}</li></ul>
          </div>
          <div v-if="!result.can_submit" class="banner warn" data-testid="deployer-blockers">
            <p><strong>Envoi impossible pour l’instant :</strong></p>
            <ul><li v-for="b in result.blockers" :key="b.id">{{ b.label }} : {{ b.detail }}</li></ul>
          </div>
          <p class="small muted">Empreinte du plan : <span class="mono">{{ result.plan.digest.slice(0, 16) }}</span>. C’est elle que l’approbation engagera.</p>
        </template>
        <StepCoach wizard="deployer" step="plan" title="Présenter le plan de déploiement" />
      </div>

      <!-- 5. Faire valider et approuver -->
      <div v-else-if="step === 4 && submitted" data-testid="deployer-step-approbation">
        <div class="banner ok" role="status" data-testid="deployer-submitted">
          Demande {{ submitted.ref }} envoyée en approbation. Personne n’a encore approuvé : une seule approbation
          humaine est requise.
          <NuxtLink :to="`/demandes/${submitted.change_id}`" data-testid="deployer-change-link">Ouvrir la page d’approbation</NuxtLink>
        </div>
        <dl v-if="change?.status_line" class="kv">
          <dt>Où en est la demande</dt><dd data-testid="deployer-where">{{ change.status_line.where }}</dd>
          <dt>Qui doit agir</dt><dd>{{ change.status_line.who }}<template v-if="change.status_line.who_names?.length"> ({{ change.status_line.who_names.join(', ') }})</template></dd>
          <dt>Suite</dt><dd>{{ change.status_line.next }}</dd>
        </dl>
        <DeploymentBrief v-if="change?.deployment_brief" :brief="change.deployment_brief" part="approval" />
        <StepCoach wizard="deployer" step="approbation" title="Faire valider et approuver" />
      </div>

      <!-- 6. Exécuter et vérifier -->
      <div v-else-if="step === 5 && submitted" data-testid="deployer-step-execution">
        <p class="small">État de la demande : <strong data-testid="deployer-state">{{ change?.state_label }}</strong></p>
        <DeploymentBrief v-if="change?.deployment_brief" :brief="change.deployment_brief" part="execution" />
        <StepCoach wizard="deployer" step="execution" title="Exécuter et vérifier" />
      </div>

      <div class="actions wizard-actions">
        <button v-if="step > 0 && step <= 3" type="button" :disabled="busy" @click="step -= 1">Précédent</button>
        <button v-if="step < 3" type="button" class="primary" :disabled="busy || !text.trim()" data-testid="deployer-next" @click="next">Continuer</button>
        <button
          v-else-if="step === 3" type="button" class="primary" :disabled="busy || !result?.can_submit"
          data-testid="deployer-submit" @click="submit"
        >Envoyer en approbation</button>
        <template v-else>
          <button type="button" :disabled="busy" data-testid="deployer-refresh" @click="loadChange">Actualiser</button>
          <button v-if="step === 4" type="button" class="primary" data-testid="deployer-follow" @click="step = 5">Suivre l’exécution</button>
        </template>
        <button v-if="step <= 3 && text.trim()" type="button" class="small-btn" :disabled="hasSecret" data-testid="deployer-save-draft" @click="draft.save()">Enregistrer le brouillon</button>
        <DraftStatus :draft="draft" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.choice-set { border: 1px solid var(--border); border-radius: 8px; padding: 0.6rem 0.9rem; margin: 0 0 0.75rem; }
.choice-set legend { font-weight: 600; padding: 0 0.3rem; }
.choice-set .badge { margin-left: 0.4rem; }
.count-chip { margin-right: 0.8rem; white-space: nowrap; }
.plan-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: 0.75rem 1.5rem; margin-top: 0.75rem; }
.plan-grid ul, .banner ul { margin: 0.25rem 0 0; padding-left: 1.1rem; }
textarea { width: 100%; }
</style>
