<script setup lang="ts">
// Import de rôles AWX, voie A (ADR-0022, vague 5, DP15). Les fichiers d'un rôle sont lus par le serveur,
// jamais exécutés ; le dossier rendu entre au catalogue par le dépôt et une publication distincte.
// Rien n'est conservé du contenu : l'historique garde noms, tailles, empreintes et constats.
const api = useApi()

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const source = ref<'pasted' | 'demo'>('demo')
const demo = ref('')
const files = ref<{ path: string; content: string }[]>([{ path: 'tasks/main.yml', content: '' }])
const analysis = ref<any | null>(null)
const choices = ref<any | null>(null)
const dossier = ref<any | null>(null)
const shown = ref<string | null>(null)
const recorded = ref<any | null>(null)
const perimeter = ref<any | null>(null)

const steps = computed(() => (data.value?.steps || []).map((s: any) => ({ id: s.id, title: s.title })))
const stepId = computed(() => steps.value[step.value]?.id || 'source')
const demos = computed<any[]>(() => data.value?.sources.find((s: any) => s.id === 'demo')?.demos || [])
const SEVERITY: Record<string, { label: string; tone: string }> = {
  blocking: { label: 'Bloquant', tone: 'bad' },
  warning: { label: 'À revoir', tone: 'warn' },
  info: { label: 'Information', tone: 'info' },
}
const TYPES: Record<string, string> = { boolean: 'Booléen', integer: 'Entier', string: 'Texte', enum: 'Liste de valeurs' }
const variables = computed<any[]>(() => analysis.value?.variables || [])
const shownFile = computed(() => dossier.value?.files.find((f: any) => f.path === shown.value) || null)

async function load() {
  data.value = await api.get('/admin/awx-imports')
  if (!demo.value) demo.value = demos.value[0]?.id || ''
}
// ADR-0023 : brouillon sans contenu de fichier (source, exemple et chemins seulement).
const draft = useDraft({
  wizard: 'awx_import',
  step,
  snapshot: () => ({ source: source.value, demo: demo.value, paths: files.value.map(f => f.path) }),
  restore: (d, st) => {
    if (d.source === 'demo' || d.source === 'pasted') source.value = d.source
    if (d.demo) demo.value = d.demo
    if (Array.isArray(d.paths) && d.paths.length) files.value = d.paths.map((p: string) => ({ path: p, content: '' }))
    step.value = Math.min(st, 1)
  },
  title: () => 'Import d’un rôle AWX',
})
const coachValues = computed(() => (choices.value?.slug ? { component: choices.value.slug } : {}))
const coachObserved = computed<string[]>(() => (analysis.value?.findings || []).filter((f: any) => f.severity === 'blocking').map((f: any) => f.code))
onMounted(async () => {
  try {
    await load()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function body(withChoices = false) {
  const b: any = source.value === 'demo' ? { source: 'demo', demo: demo.value } : { source: 'pasted', files: files.value.filter(f => f.path.trim()) }
  if (withChoices) b.choices = choicesBody()
  return b
}
function choicesBody() {
  const params: Record<string, any> = {}
  for (const [name, p] of Object.entries<any>(choices.value.parameters)) {
    if (!p.expose) continue
    const spec: any = { expose: true, type: p.type }
    if (p.label) spec.label = p.label
    if (p.type === 'integer') {
      if (p.min !== '' && p.min !== undefined && p.min !== null) spec.min = Number(p.min)
      if (p.max !== '' && p.max !== undefined && p.max !== null) spec.max = Number(p.max)
    }
    if (p.type === 'enum') spec.values = String(p.valuesText || '').split(',').map((v: string) => v.trim()).filter(Boolean)
    if (p.default !== undefined && p.default !== null && p.default !== '') {
      spec.default = p.type === 'integer' ? Number(p.default) : p.type === 'boolean' ? p.default === true || p.default === 'true' : p.default
    }
    params[name] = spec
  }
  return { slug: choices.value.slug, version: choices.value.version, title: choices.value.title, parameters: params }
}

function addFile() {
  files.value.push({ path: '', content: '' })
}
function removeFile(i: number) {
  files.value.splice(i, 1)
}

async function analyze() {
  busy.value = true
  error.value = null
  notice.value = null
  recorded.value = null
  try {
    analysis.value = await api.post('/admin/awx-imports/analyze', body())
    const c = analysis.value.choices
    const params: Record<string, any> = {}
    for (const v of variables.value) {
      const d = c.parameters[v.name]
      params[v.name] = {
        expose: !!d?.expose, type: d?.type || 'string', label: d?.label || '', default: d?.default ?? '',
        min: d?.min ?? '', max: d?.max ?? '', valuesText: '', exposable: v.exposable,
      }
    }
    choices.value = { slug: c.slug, version: c.version, title: c.title, parameters: params }
    step.value = 2
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function render() {
  busy.value = true
  error.value = null
  try {
    dossier.value = await api.post('/admin/awx-imports/preview', body(true))
    shown.value = dossier.value.files.find((f: any) => f.path.endsWith('component.yaml'))?.path || null
    step.value = 4
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function record() {
  busy.value = true
  error.value = null
  try {
    recorded.value = await api.post('/admin/awx-imports', body(true))
    notice.value = recorded.value.blocked
      ? 'Import consigné comme bloqué : corrigez le rôle à la source, puis relisez-le.'
      : `Import de ${recorded.value.component} consigné (empreinte ${recorded.value.digest.slice(0, 12)}). Téléchargez le dossier pour l’ajouter au dépôt.`
    await draft.clear()
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function download() {
  error.value = null
  try {
    const blob = await api.download('/admin/awx-imports/archive', body(true))
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${choices.value.slug}-${choices.value.version}-import-awx.tar.gz`
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    error.value = errorText(e)
  }
}

async function showPerimeter() {
  try {
    perimeter.value = await api.get('/admin/awx-perimeter')
  } catch (e) {
    error.value = errorText(e)
  }
}

function go(i: number) {
  if (i < step.value) step.value = i
}
function next() {
  if (stepId.value === 'source') step.value = 1
  else if (stepId.value === 'fichiers') void analyze()
  else if (stepId.value === 'analyse') step.value = 3
  else if (stepId.value === 'composant') void render()
}
const nextLabel = computed(() => ({ source: 'Suivant', fichiers: 'Analyser le rôle', analyse: 'Choisir les paramètres', composant: 'Rendre le dossier' } as Record<string, string>)[stepId.value])
const sourceText = (f: any) => (f.sources || []).map((s: any) => (s.line ? `${s.path}:${s.line}` : s.path)).join(', ')
const fmtDefault = (v: any) => (v === null || v === undefined ? '—' : typeof v === 'object' ? JSON.stringify(v) : String(v))
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">Catalogue › Import de rôles AWX</div>
        <h1>Import de rôles AWX</h1>
        <p class="small muted">
          Voie A : un rôle Ansible déjà utilisé dans AWX devient un composant Rackloom. Le serveur lit les fichiers sans
          les exécuter, cite chaque constat avec son fichier et sa ligne, et rend un dossier de catalogue. Le rôle
          d’origine est gardé tel quel ; le dossier entre au catalogue par le dépôt, puis par une publication distincte.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="awx-error">{{ error }}</div>
    <DraftBanner :draft="draft" :steps="steps" />
    <div v-if="notice" class="banner ok" role="status" data-testid="awx-notice">{{ notice }}</div>

    <section v-if="data" class="card" aria-labelledby="src-title" data-testid="awx-sources">
      <h2 id="src-title">Sources</h2>
      <table>
        <thead><tr><th scope="col">Source</th><th scope="col">Disponibilité</th><th scope="col">Précision</th></tr></thead>
        <tbody>
          <tr v-for="s in data.sources" :key="s.id" :data-testid="`awx-source-${s.id}`">
            <th scope="row">{{ s.label }}</th>
            <td>
              <span v-if="!s.available" class="badge neutral">Non disponible</span>
              <span v-else-if="s.simulated" class="badge warn">Simulé</span>
              <span v-else class="badge ok">Disponible</span>
            </td>
            <td class="small">
              <template v-if="s.id === 'pasted'">Jusqu’à {{ data.limits.files }} fichiers de {{ data.limits.file_kib }} Kio : {{ data.layout.join(', ') }}</template>
              <template v-else-if="s.id === 'demo'">{{ s.demos.map((d: any) => d.title).join(' ; ') }}</template>
              <template v-else>{{ s.reason }}</template>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="small muted">{{ data.publication.label }} : {{ data.publication.reason }}</p>
    </section>

    <p v-if="data && !data.can_import" class="banner info" data-testid="awx-readonly">
      Le rôle « auteur de templates » est requis pour importer un rôle. L’historique et le périmètre restent consultables.
    </p>

    <section v-if="data?.can_import" class="card" aria-labelledby="wiz-title" data-testid="awx-wizard">
      <h2 id="wiz-title">Importer un rôle</h2>
      <WizardSteps :steps="steps" :current="step" label="Étapes de l’import" @go="go" />
      <div class="question" :class="{ wide: stepId === 'analyse' || stepId === 'composant' || stepId === 'dossier' }" :data-testid="`awx-step-${stepId}`">
        <div class="q-main">
          <template v-if="stepId === 'source'">
            <fieldset class="choices">
              <legend class="q-label">D’où vient le rôle ?</legend>
              <label class="check"><input v-model="source" type="radio" value="pasted" data-testid="awx-src-pasted"> Fichiers du rôle collés</label>
              <label class="check"><input v-model="source" type="radio" value="demo" data-testid="awx-src-demo"> Export AWX de démonstration <span class="badge warn">Simulé</span></label>
              <label class="check disabled"><input type="radio" disabled> Lecture directe dans AWX <span class="badge neutral">Non disponible</span></label>
            </fieldset>
            <label v-if="source === 'demo'" class="q-label" for="awx-demo">Exemple</label>
            <select v-if="source === 'demo'" id="awx-demo" v-model="demo" data-testid="awx-demo">
              <option v-for="d in demos" :key="d.id" :value="d.id">{{ d.title }}</option>
            </select>
          </template>

          <template v-else-if="stepId === 'fichiers'">
            <p v-if="source === 'demo'" class="small">
              Les fichiers de l’exemple sont fournis par le serveur. L’analyse les liste avec leur taille et leur empreinte.
            </p>
            <template v-else>
              <div v-for="(f, i) in files" :key="i" class="file-row" :data-testid="`awx-file-${i}`">
                <label :for="`awx-path-${i}`" class="sr-only">Chemin du fichier {{ i + 1 }}</label>
                <input :id="`awx-path-${i}`" v-model="f.path" type="text" maxlength="200" placeholder="tasks/main.yml" class="mono" :data-testid="`awx-path-${i}`">
                <label :for="`awx-content-${i}`" class="sr-only">Contenu du fichier {{ i + 1 }}</label>
                <textarea :id="`awx-content-${i}`" v-model="f.content" rows="8" class="mono" spellcheck="false" :data-testid="`awx-content-${i}`" />
                <button v-if="files.length > 1" type="button" @click="removeFile(i)">Retirer</button>
              </div>
              <button type="button" data-testid="awx-add-file" @click="addFile">Ajouter un fichier</button>
            </template>
          </template>

          <template v-else-if="stepId === 'analyse' && analysis">
            <p>
              <span class="badge" :class="analysis.counts.blocking ? 'bad' : 'ok'" data-testid="awx-count-blocking">{{ analysis.counts.blocking }} bloquant(s)</span>
              <span class="badge warn">{{ analysis.counts.warning }} à revoir</span>
              <span class="badge info">{{ analysis.counts.info }} information(s)</span>
              <span v-if="analysis.simulated" class="badge warn">Simulé</span>
            </p>
            <p class="small muted">{{ analysis.label }}
            </p>
            <h3>Constats</h3>
            <p v-if="!analysis.findings.length" class="empty">Aucun constat.</p>
            <div v-else class="table-scroll">
              <table data-testid="awx-findings">
                <thead><tr><th scope="col">N°</th><th scope="col">Gravité</th><th scope="col">Constat</th><th scope="col">Où</th><th scope="col">Code</th></tr></thead>
                <tbody>
                  <tr v-for="f in analysis.findings" :key="f.id" :data-testid="`awx-finding-${f.code}`">
                    <td class="mono">{{ f.id }}</td>
                    <td><span class="badge" :class="SEVERITY[f.severity]?.tone">{{ f.severity_label }}</span></td>
                    <td>{{ f.message }}</td>
                    <td class="mono small">{{ sourceText(f) }}</td>
                    <td class="mono small">{{ f.code }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="grid2">
              <div>
                <h3>Modules utilisés</h3>
                <table data-testid="awx-modules">
                  <thead><tr><th scope="col">Module</th><th scope="col">Nom complet</th><th scope="col">Tâches</th></tr></thead>
                  <tbody>
                    <tr v-for="m in analysis.modules" :key="m.module"><th scope="row" class="mono">{{ m.module }}</th><td class="mono small">{{ m.fqcn }}</td><td>{{ m.count }}</td></tr>
                  </tbody>
                </table>
              </div>
              <div>
                <h3>Effets attendus</h3>
                <table data-testid="awx-effects">
                  <tbody>
                    <tr><th scope="row">Paquets</th><td class="mono small">{{ analysis.effects.packages.join(', ') || '—' }}</td></tr>
                    <tr><th scope="row">Services</th><td class="mono small">{{ analysis.effects.services.map((s: any) => `${s.unit}${s.enabled ? ' (au démarrage)' : ''}`).join(', ') || '—' }}</td></tr>
                    <tr><th scope="row">Fichiers posés</th><td class="mono small">{{ analysis.effects.files.join(', ') || '—' }}</td></tr>
                    <tr><th scope="row">Ports</th><td class="mono small">{{ analysis.effects.ports.map((p: any) => `${p.port}/${p.proto}`).join(', ') || '—' }}</td></tr>
                    <tr><th scope="row">Redémarrage</th><td>{{ analysis.effects.reboot === 'may' ? 'Possible' : 'Jamais' }}</td></tr>
                    <tr><th scope="row">Élévation</th><td>{{ analysis.effects.become ? 'Oui (become)' : 'Non' }}</td></tr>
                  </tbody>
                </table>
              </div>
            </div>
            <h3>Variables</h3>
            <div class="table-scroll">
              <table data-testid="awx-variables">
                <thead><tr><th scope="col">Variable</th><th scope="col">Origine</th><th scope="col">Type</th><th scope="col">Valeur par défaut</th><th scope="col">Utilisée</th></tr></thead>
                <tbody>
                  <tr v-for="v in variables" :key="v.name">
                    <th scope="row" class="mono">{{ v.name }}</th>
                    <td>{{ v.origin === 'awx' ? 'Fournie par AWX' : 'Valeur du rôle' }}</td>
                    <td>{{ v.type_label }} <span v-if="v.secret" class="badge warn">Secret</span></td>
                    <td class="mono small">{{ v.secret ? 'masquée' : fmtDefault(v.default) }}</td>
                    <td>{{ v.used ? 'Oui' : 'Non' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <h3>Fichiers lus</h3>
            <table data-testid="awx-files">
              <thead><tr><th scope="col">Chemin</th><th scope="col">Lignes</th><th scope="col">Octets</th><th scope="col">Empreinte</th></tr></thead>
              <tbody>
                <tr v-for="f in analysis.files" :key="f.path"><th scope="row" class="mono">{{ f.path }}</th><td>{{ f.lines }}</td><td>{{ f.bytes }}</td><td class="mono small">{{ f.sha256.slice(0, 12) }}</td></tr>
              </tbody>
            </table>
          </template>

          <template v-else-if="stepId === 'composant' && choices">
            <div class="fields-row">
              <label class="field">Nom du composant<input v-model="choices.slug" type="text" maxlength="40" class="mono" data-testid="awx-slug"></label>
              <label class="field">Version<input v-model="choices.version" type="text" maxlength="20" class="mono" data-testid="awx-version"></label>
              <label class="field grow">Titre<input v-model="choices.title" type="text" maxlength="120" data-testid="awx-title"></label>
            </div>
            <h3>Paramètres exposés</h3>
            <div class="table-scroll">
              <table class="edit-table" data-testid="awx-params">
                <thead><tr><th scope="col">Variable</th><th scope="col">Exposer</th><th scope="col">Type</th><th scope="col">Libellé</th><th scope="col">Par défaut</th><th scope="col">Bornes ou valeurs</th></tr></thead>
                <tbody>
                  <tr v-for="v in variables" :key="v.name" :class="{ dropped: !choices.parameters[v.name].expose }" :data-testid="`awx-param-${v.name}`">
                    <th scope="row" class="mono">{{ v.name }}<div class="small muted">{{ v.origin === 'awx' ? 'fournie par AWX' : 'valeur du rôle' }}</div></th>
                    <td>
                      <input v-model="choices.parameters[v.name].expose" type="checkbox" :disabled="!v.exposable" :aria-label="`Exposer ${v.name}`" :data-testid="`awx-expose-${v.name}`">
                      <div v-if="!v.exposable" class="small muted">{{ v.secret ? 'secret : jamais un paramètre' : 'non exposable' }}</div>
                    </td>
                    <td>
                      <select v-model="choices.parameters[v.name].type" :disabled="!choices.parameters[v.name].expose" :aria-label="`Type de ${v.name}`">
                        <option v-for="(label, t) in TYPES" :key="t" :value="t">{{ label }}</option>
                      </select>
                    </td>
                    <td><input v-model="choices.parameters[v.name].label" type="text" maxlength="80" :disabled="!choices.parameters[v.name].expose" :aria-label="`Libellé de ${v.name}`"></td>
                    <td>
                      <select v-if="choices.parameters[v.name].type === 'boolean'" v-model="choices.parameters[v.name].default" :disabled="!choices.parameters[v.name].expose" :aria-label="`Valeur par défaut de ${v.name}`">
                        <option :value="true">Oui</option><option :value="false">Non</option>
                      </select>
                      <input v-else v-model="choices.parameters[v.name].default" type="text" :disabled="!choices.parameters[v.name].expose || v.secret" :aria-label="`Valeur par défaut de ${v.name}`" :data-testid="`awx-default-${v.name}`">
                    </td>
                    <td>
                      <template v-if="choices.parameters[v.name].type === 'integer'">
                        <input v-model="choices.parameters[v.name].min" type="number" class="num" :aria-label="`Minimum de ${v.name}`" :disabled="!choices.parameters[v.name].expose">
                        <input v-model="choices.parameters[v.name].max" type="number" class="num" :aria-label="`Maximum de ${v.name}`" :disabled="!choices.parameters[v.name].expose">
                      </template>
                      <input v-else-if="choices.parameters[v.name].type === 'enum'" v-model="choices.parameters[v.name].valuesText" type="text" placeholder="valeur1, valeur2" :aria-label="`Valeurs de ${v.name}`" :disabled="!choices.parameters[v.name].expose">
                      <span v-else class="small muted">—</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>

          <template v-else-if="stepId === 'dossier' && dossier">
            <div v-if="dossier.blocked.length" class="banner bad" data-testid="awx-blocked">
              <strong>Dossier bloqué :</strong>
              <ul><li v-for="(b, i) in dossier.blocked" :key="i"><span class="mono small">{{ b.code }}</span> {{ b.message }}</li></ul>
            </div>
            <div v-else class="banner ok" data-testid="awx-ready">
              Dossier prêt : {{ dossier.component.slug }} {{ dossier.component.version }} (rôle {{ dossier.component.role }}),
              empreinte <span class="mono">{{ dossier.digest.slice(0, 12) }}</span>.
            </div>
            <div class="banner info">
              Avant modification : le rôle d’origine est conservé à l’identique dans <span class="mono">tasks/awx-main.yml</span> ;
              Rackloom n’ajoute qu’un contrôle des paramètres en tête et un fichier de correspondance des variables.
            </div>
            <div class="grid2">
              <div>
                <h3>Paramètres du composant</h3>
                <p v-if="!dossier.parameters.length" class="empty">Aucun paramètre.</p>
                <table v-else data-testid="awx-dossier-params">
                  <thead><tr><th scope="col">Paramètre</th><th scope="col">Type</th><th scope="col">Par défaut</th></tr></thead>
                  <tbody>
                    <tr v-for="p in dossier.parameters" :key="p.name"><th scope="row" class="mono">{{ p.name }}</th><td>{{ TYPES[p.type] }}</td><td class="mono small">{{ fmtDefault(p.default) }}</td></tr>
                  </tbody>
                </table>
              </div>
              <div>
                <h3>Valeurs fixes du rôle</h3>
                <p class="mono small">{{ dossier.fixed.join(', ') || '—' }}</p>
              </div>
            </div>
            <h3>Fichiers du dossier</h3>
            <div class="table-scroll">
              <table data-testid="awx-dossier-files">
                <thead><tr><th scope="col">Chemin</th><th scope="col">Provenance</th><th scope="col">Octets</th><th scope="col">Empreinte</th><th scope="col">Action</th></tr></thead>
                <tbody>
                  <tr v-for="f in dossier.files" :key="f.path" :class="{ selected: f.path === shown }">
                    <th scope="row" class="mono small">{{ f.path }}</th>
                    <td><span class="badge" :class="f.generated ? 'info' : 'neutral'">{{ f.generated ? 'Généré par Rackloom' : 'Repris du rôle' }}</span></td>
                    <td>{{ f.bytes }}</td>
                    <td class="mono small">{{ f.sha256.slice(0, 12) }}</td>
                    <td><button type="button" @click="shown = f.path">Voir</button></td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-if="shownFile" class="sub">
              <h3 class="mono">{{ shownFile.path }}</h3>
              <pre class="file" data-testid="awx-file-view">{{ shownFile.content }}</pre>
            </div>
            <div class="actions">
              <button type="button" :disabled="busy" data-testid="awx-record" @click="record">Consigner l’import</button>
              <button type="button" class="primary" :disabled="busy || dossier.blocked.length > 0" data-testid="awx-download" @click="download">Télécharger le dossier</button>
              <span class="badge neutral">{{ data.publication.label }}</span>
            </div>
          </template>
        </div>
        <StepCoach
          wizard="awx_import" :step="stepId" :title="steps[step]?.title" :help="data.steps[step]?.help"
          :values="coachValues" :observed="coachObserved"
          @apply="(f: string, v: any) => { if (f === 'component' && choices) choices.slug = v }"
        />
      </div>
      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button v-if="nextLabel" type="button" class="primary" :disabled="busy || (stepId === 'source' && source === 'demo' && !demo)" data-testid="awx-next" @click="next">{{ nextLabel }}</button>
      </div>
    </section>

    <section v-if="data" class="card" aria-labelledby="hist-title" data-testid="awx-history">
      <h2 id="hist-title">Historique des imports</h2>
      <p v-if="!data.imports.length" class="empty">Aucun import consigné.</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">Date</th><th scope="col">Composant</th><th scope="col">Source</th><th scope="col">Constats</th><th scope="col">État</th><th scope="col">Empreinte</th><th scope="col">Auteur</th></tr></thead>
          <tbody>
            <tr v-for="r in data.imports" :key="r.id">
              <td class="small nowrap">{{ dateTime(r.created_at) }}</td>
              <th scope="row" class="mono">{{ r.component }}</th>
              <td class="small">{{ r.label }} <span v-if="r.simulated" class="badge warn">Simulé</span></td>
              <td class="small">{{ r.counts.blocking }} bloquant(s), {{ r.counts.warning }} à revoir</td>
              <td><span class="badge" :class="r.blocked ? 'bad' : 'ok'">{{ r.blocked ? 'Bloqué' : 'Prêt' }}</span></td>
              <td class="mono small">{{ r.digest.slice(0, 12) }}</td>
              <td>{{ r.author || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="data?.can_see_perimeter" class="card" aria-labelledby="per-title" data-testid="awx-perimeter">
      <h2 id="per-title">Périmètre à retirer d’AWX</h2>
      <p class="small muted">
        Une machine gérée par Rackloom n’a qu’un seul chemin d’écriture. Ce groupe d’inventaire liste les machines à
        exclure des modèles de job AWX.
      </p>
      <button v-if="!perimeter" type="button" data-testid="awx-show-perimeter" @click="showPerimeter">Afficher le périmètre</button>
      <template v-else>
        <p v-if="!perimeter.hosts.length" class="empty">Aucune machine gérée.</p>
        <table v-else>
          <thead><tr><th scope="col">Machine</th><th scope="col">Projet</th><th scope="col">Environnement</th><th scope="col">État</th></tr></thead>
          <tbody>
            <tr v-for="h in perimeter.hosts" :key="h.name"><th scope="row" class="mono">{{ h.name }}</th><td>{{ h.project }}</td><td>{{ h.environment }}</td><td>{{ h.state }}</td></tr>
          </tbody>
        </table>
        <pre class="file" data-testid="awx-perimeter-inventory">{{ perimeter.inventory }}</pre>
      </template>
    </section>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; padding: 0.85rem 0; border-top: 1px solid var(--border); }
.question.wide { grid-template-columns: minmax(0, 1fr); }
.question.wide .q-help { order: -1; }
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-main { min-width: 0; overflow-x: auto; }
.q-help { background: var(--surface-2); border-radius: var(--radius); padding: 0.6rem 0.8rem; align-self: start; }
.q-help p { margin: 0 0 0.4rem; }
.choices { border: none; padding: 0; margin: 0; display: grid; gap: 0.35rem; }
.check { display: flex; align-items: center; gap: 0.4rem; }
.check.disabled { opacity: 0.6; }
.file-row { display: grid; gap: 0.35rem; margin-bottom: 0.75rem; }
.file-row textarea { width: 100%; }
.grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr)); gap: 1rem; }
.fields-row { display: flex; flex-wrap: wrap; gap: 0.75rem; }
.field { display: inline-flex; flex-direction: column; gap: 0.2rem; font-size: 0.9em; }
.field.grow { flex: 1; min-width: 14rem; }
.num { width: 6rem; }
.badge + .badge { margin-left: 0.3rem; }
tr.dropped > * { background: var(--surface-2); }
tr.selected th { color: var(--accent); }
pre.file { background: var(--surface-2); border-radius: var(--radius); padding: 0.6rem 0.8rem; overflow-x: auto; max-height: 24rem; font-size: 0.85em; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
.sub { margin-top: 1rem; }
td { overflow-wrap: anywhere; }
td button { white-space: nowrap; }
thead th { white-space: nowrap; }
.nowrap { white-space: nowrap; }
.table-scroll { overflow-x: auto; }
@media (max-width: 760px) {
  .question { grid-template-columns: minmax(0, 1fr); }
  .card { overflow-x: auto; }
  table { min-width: 30rem; }
}
</style>
