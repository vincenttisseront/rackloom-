<script setup lang="ts">
// Lecture du dépôt (ADR-0022, vague 4b, DP03). Des analyseurs déterministes tirent des faits de
// quelques fichiers (Dockerfile, Compose, .env.example, manifestes). Le contenu n'est jamais conservé
// et la valeur d'une variable n'est jamais lue. Un fait n'est qu'une suggestion : la personne coche
// ce qu'elle reprend, puis termine dans l'assistant habituel (instantané, comparaison, publication).
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const errorField = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const source = ref<'pasted' | 'demo'>('demo')
const demoId = ref('vitrine-node')
const files = ref<{ path: string; content: string }[]>([{ path: 'Dockerfile', content: '' }])
const result = ref<any | null>(null)
const selected = ref<string[]>([])
const recorded = ref<any | null>(null)
const suggestion = ref<any | null>(null)
const appTarget = ref('nouvelle')
const apps = ref<any[]>([])

const steps = [
  { id: 'source', title: 'Source' },
  { id: 'fichiers', title: 'Fichiers' },
  { id: 'faits', title: 'Faits à reprendre' },
]
const help: Record<string, string[]> = {
  source: [
    'Rackloom lit quelques fichiers seulement : Dockerfile, Compose, .env.example et les manifestes de dépendances.',
    'La lecture directe sur GitHub attend la définition de l’accès de l’appliance à GitHub.',
    'Un exemple de démonstration est marqué « Simulé ».',
  ],
  fichiers: [
    'Collez le contenu tel qu’il est dans le dépôt. Un fichier de valeurs (.env, clé .pem) est refusé.',
    'Rien n’est conservé : seuls le nom, la taille et l’empreinte de chaque fichier sont gardés.',
  ],
  faits: [
    'Chaque fait indique sa source (fichier et ligne). Cochez ce que vous reprenez.',
    'Un réglage que Rackloom refuse (port publié, mode privilégié, socket du moteur) est affiché mais jamais repris.',
    'La reprise ouvre l’assistant de l’application ou de la fiche : vous comparez avec l’instantané avant de publier.',
  ],
}
const stepId = computed(() => steps[step.value]?.id || 'source')
const demos = computed<any[]>(() => data.value?.sources?.find((s: any) => s.id === 'demo')?.demos || [])
const github = computed<any>(() => data.value?.sources?.find((s: any) => s.id === 'github'))
const facts = computed<any[]>(() => (result.value?.facts || []).filter((f: any) => f.selectable))
const infos = computed<any[]>(() => (result.value?.facts || []).filter((f: any) => !f.selectable))
const usedPaths = computed(() => new Set(files.value.map(f => f.path)))

// ADR-0023 : brouillon sans contenu de fichier (seuls la source et les chemins sont repris).
const draft = useDraft({
  wizard: 'repo_read',
  project: () => slug.value,
  step,
  snapshot: () => ({ source: source.value, demo: demoId.value, paths: files.value.map(f => f.path) }),
  restore: (d, st) => {
    if (d.source === 'demo' || d.source === 'pasted') source.value = d.source
    if (d.demo) demoId.value = d.demo
    if (Array.isArray(d.paths) && d.paths.length) files.value = d.paths.map((p: string) => ({ path: p, content: '' }))
    step.value = Math.min(st, 1)
  },
  title: () => 'Lecture du dépôt',
})

function body() {
  return source.value === 'demo'
    ? { source: 'demo', demo: demoId.value }
    : { source: 'pasted', files: files.value.filter(f => f.content.trim()) }
}
function where(f: any): string {
  return f.sources.map((s: any) => (s.line ? `${s.path}:${s.line}` : s.path)).join(', ')
}
function addFile() {
  const free = (data.value?.allowed_files || []).find((p: string) => !usedPaths.value.has(p))
  if (free) files.value.push({ path: free, content: '' })
}
function toggle(f: any) {
  const i = selected.value.indexOf(f.id)
  if (i >= 0) {
    selected.value.splice(i, 1)
    return
  }
  if (f.exclusive) selected.value = selected.value.filter(id => facts.value.find((x: any) => x.id === id)?.kind !== f.kind)
  selected.value.push(f.id)
}

async function load() {
  data.value = await api.get(`/projects/${slug.value}/repo-profiles`)
  const list = await api.get(`/projects/${slug.value}/apps`).catch(() => null)
  apps.value = list?.apps || []
}
onMounted(async () => {
  try {
    await load()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

async function next() {
  error.value = null
  errorField.value = null
  if (step.value === 0) {
    step.value = 1
    return
  }
  busy.value = true
  try {
    result.value = await api.post(`/projects/${slug.value}/repo-profiles/analyze`, body())
    selected.value = facts.value.filter((f: any) => f.preselected).map((f: any) => f.id)
    recorded.value = null
    suggestion.value = null
    step.value = 2
  } catch (e: any) {
    error.value = errorText(e)
    errorField.value = e?.field || null
  } finally {
    busy.value = false
  }
}

async function keep() {
  busy.value = true
  error.value = null
  try {
    recorded.value = recorded.value || (await api.post(`/projects/${slug.value}/repo-profiles`, body()))
    suggestion.value = await api.post(`/projects/${slug.value}/repo-profiles/${recorded.value.id}/suggest`, { facts: selected.value })
    notice.value = 'Lecture enregistrée. Ouvrez l’assistant pour relire et publier les suggestions.'
    await draft.clear()
    data.value = await api.get(`/projects/${slug.value}/repo-profiles`)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function openProfile(id: string) {
  try {
    const row = await api.get(`/projects/${slug.value}/repo-profiles/${id}`)
    result.value = row
    recorded.value = row
    selected.value = row.facts.filter((f: any) => f.preselected && f.selectable).map((f: any) => f.id)
    suggestion.value = null
    step.value = 2
  } catch (e) {
    error.value = errorText(e)
  }
}

function openApp() {
  if (!suggestion.value) return
  putPrefill('app', slug.value, { from: recorded.value?.label, values: suggestion.value.app })
  navigateTo(`/projets/${slug.value}/applications/${appTarget.value}`)
}
function openFiche() {
  if (!suggestion.value?.fiche_merged) return
  putPrefill('fiche', slug.value, { from: `la lecture du dépôt ${recorded.value?.label || ''}`.trim(), values: suggestion.value.fiche_merged })
  navigateTo(`/projets/${slug.value}/cadrage`)
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Lecture du dépôt
        </div>
        <h1>Lecture du dépôt</h1>
        <p class="small muted">
          Rackloom lit le Dockerfile, le fichier Compose, le .env.example et les manifestes de dépendances pour proposer le
          port, la sonde de santé, les variables, les secrets attendus, les données conservées et les dépendances. Il ne
          garde aucun contenu ; vous confirmez chaque suggestion.
        </p>
      </div>
    </div>

    <div v-if="error" class="banner bad" role="alert" data-testid="rp-error">{{ error }}</div>
    <DraftBanner :draft="draft" :steps="steps" />
    <div v-if="notice" class="banner ok" role="status" data-testid="rp-notice">{{ notice }}</div>

    <section class="card" aria-labelledby="src-title" data-testid="rp-sources">
      <h2 id="src-title">Sources de lecture</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Source</th><th scope="col">État</th><th scope="col">Remarque</th></tr></thead>
          <tbody>
            <tr v-for="s in data?.sources || []" :key="s.id" :data-testid="`rp-source-${s.id}`">
              <th scope="row">{{ s.label }}</th>
              <td>
                <span v-if="!s.available" class="badge neutral">Non disponible</span>
                <span v-else-if="s.simulated" class="badge warn">Simulé</span>
                <span v-else class="badge ok">Disponible</span>
              </td>
              <td class="small">
                <template v-if="s.id === 'github'">{{ s.reason }}</template>
                <template v-else-if="s.id === 'demo'">{{ s.demos.map((d: any) => d.title).join(' · ') }}</template>
                <template v-else>Jusqu’à {{ data.limits.files }} fichiers de {{ data.limits.file_kib }} Kio : {{ data.allowed_files.join(', ') }}</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="data?.repository" class="small muted">Dépôt déclaré dans la fiche : <span class="mono">{{ data.repository }}</span></p>
    </section>

    <section v-if="data?.can_edit" class="card" aria-labelledby="wiz-title" data-testid="rp-wizard">
      <h2 id="wiz-title">Lire des fichiers</h2>
      <WizardSteps :steps="steps" :current="step" label="Étapes de la lecture" @go="i => (step = i)" />

      <div class="question" :class="{ wide: stepId === 'faits' }" :data-testid="`rp-step-${stepId}`">
        <div class="q-main">
          <template v-if="stepId === 'source'">
            <fieldset class="choices">
              <legend class="q-label">D’où viennent les fichiers ?</legend>
              <label class="choice"><input v-model="source" type="radio" value="pasted" data-testid="rp-source-pick-pasted"> Je colle les fichiers du dépôt</label>
              <label class="choice"><input v-model="source" type="radio" value="demo" data-testid="rp-source-pick-demo"> Exemple de démonstration <span class="badge warn">Simulé</span></label>
              <label class="choice disabled"><input type="radio" disabled> Lire directement sur GitHub <span class="badge neutral">Non disponible</span></label>
            </fieldset>
            <p v-if="github" class="small muted">{{ github.reason }}</p>
          </template>

          <template v-else-if="stepId === 'fichiers'">
            <template v-if="source === 'demo'">
              <label for="rp-demo" class="q-label">Exemple</label>
              <select id="rp-demo" v-model="demoId" data-testid="rp-demo">
                <option v-for="d in demos" :key="d.id" :value="d.id">{{ d.title }}</option>
              </select>
            </template>
            <template v-else>
              <div v-for="(f, i) in files" :key="i" class="file-input" :data-testid="`rp-file-${i}`">
                <div class="file-head">
                  <select v-model="f.path" :aria-label="`Nom du fichier ${i + 1}`" :data-testid="`rp-file-path-${i}`">
                    <option v-for="p in data.allowed_files" :key="p" :value="p" :disabled="p !== f.path && usedPaths.has(p)">{{ p }}</option>
                  </select>
                  <button type="button" :disabled="files.length === 1" @click="files.splice(i, 1)">Retirer</button>
                </div>
                <textarea
                  v-model="f.content" rows="8" class="mono" spellcheck="false" :aria-label="`Contenu de ${f.path}`"
                  :aria-invalid="errorField?.startsWith(`/files/${i}`) || undefined" :data-testid="`rp-file-content-${i}`"
                />
              </div>
              <button type="button" :disabled="files.length >= (data?.limits?.files || 10)" data-testid="rp-add-file" @click="addFile">Ajouter un fichier</button>
            </template>
          </template>

          <template v-else-if="result">
            <p class="small muted">
              {{ result.label }}
              <span v-if="result.simulated" class="badge warn">Simulé</span> ·
              {{ result.files.length }} fichier(s) lu(s), contenu non conservé.
            </p>
            <div class="table-scroll">
              <table data-testid="rp-facts">
                <thead>
                  <tr>
                    <th scope="col"><span class="sr-only">Reprendre</span></th><th scope="col">Pour</th><th scope="col">Élément</th>
                    <th scope="col">Valeur proposée</th><th scope="col">Source</th><th scope="col">Remarque</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="f in facts" :key="f.id" :data-testid="`rp-fact-${f.kind}-${f.id}`">
                    <td><input type="checkbox" :checked="selected.includes(f.id)" :aria-label="`Reprendre ${f.kind_label} ${f.display}`" @change="toggle(f)"></td>
                    <td><span class="badge" :class="f.target === 'app' ? 'info' : 'neutral'">{{ f.target_label }}</span></td>
                    <td>{{ f.kind_label }}</td>
                    <td class="mono">{{ f.display }}</td>
                    <td class="mono small"><span v-for="(s, j) in f.sources" :key="j" class="src">{{ s.line ? `${s.path}:${s.line}` : s.path }}</span></td>
                    <td class="small">{{ f.reason || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <template v-if="infos.length">
              <h3>Informations et réglages ignorés</h3>
              <ul class="info-list" data-testid="rp-infos">
                <li v-for="f in infos" :key="f.id">
                  <span class="badge" :class="f.kind === 'ignored' ? 'warn' : 'neutral'">{{ f.kind_label }}</span>
                  {{ f.display }} <span class="mono small muted">({{ where(f) }})</span>
                  <span v-if="f.reason" class="small muted"> · {{ f.reason }}</span>
                </li>
              </ul>
            </template>
            <h3>Fichiers lus</h3>
            <div class="table-scroll">
              <table>
                <thead><tr><th scope="col">Fichier</th><th scope="col">Lignes</th><th scope="col">Taille</th><th scope="col">Empreinte SHA-256</th></tr></thead>
                <tbody>
                  <tr v-for="f in result.files" :key="f.path">
                    <th scope="row" class="mono">{{ f.path }}</th><td>{{ f.lines }}</td><td>{{ f.bytes }} o</td>
                    <td class="mono small">{{ f.sha256.slice(0, 16) }}…</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div v-if="suggestion" class="sub" data-testid="rp-suggestion">
              <h3>Suggestions prêtes</h3>
              <p class="small muted">{{ suggestion.notice }}</p>
              <div class="table-scroll">
                <table>
                  <thead><tr><th scope="col">Assistant</th><th scope="col">Champs préremplis</th><th scope="col">Action</th></tr></thead>
                  <tbody>
                    <tr>
                      <th scope="row">Application</th>
                      <td class="small">{{ Object.keys(suggestion.app).join(', ') || 'aucun' }}</td>
                      <td class="actions">
                        <select v-model="appTarget" aria-label="Application à préremplir" data-testid="rp-app-target">
                          <option value="nouvelle">Nouvelle application</option>
                          <option v-for="a in apps" :key="a.slug" :value="a.slug">{{ a.title || a.slug }}</option>
                        </select>
                        <button type="button" class="primary" :disabled="!Object.keys(suggestion.app).length" data-testid="rp-open-app" @click="openApp">Ouvrir l’assistant</button>
                      </td>
                    </tr>
                    <tr>
                      <th scope="row">Fiche projet</th>
                      <td class="small">{{ Object.keys(suggestion.fiche).join(', ') || 'aucun' }}</td>
                      <td>
                        <button type="button" :disabled="!suggestion.fiche_merged" data-testid="rp-open-fiche" @click="openFiche">Ouvrir l’assistant de la fiche</button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>
        </div>
        <StepCoach wizard="repo_read" :step="stepId" :title="steps[step]?.title" :project="slug" :help="help[stepId]" />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button v-if="step < 2" type="button" class="primary" :disabled="busy" data-testid="rp-next" @click="next">
          {{ step === 1 ? 'Lire les fichiers' : 'Suivant' }}
        </button>
        <button v-else type="button" class="primary" :disabled="busy || !selected.length" data-testid="rp-keep" @click="keep">
          Reprendre les {{ selected.length }} fait(s) cochés
        </button>
      </div>
    </section>

    <section class="card" aria-labelledby="hist-title" data-testid="rp-history">
      <h2 id="hist-title">Lectures enregistrées</h2>
      <p v-if="!data?.profiles?.length" class="empty">Aucune lecture enregistrée.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Date</th><th scope="col">Source</th><th scope="col">Fichiers</th><th scope="col">Application</th>
              <th scope="col">Fiche</th><th scope="col">Informations</th><th scope="col">Auteur</th><th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in data.profiles" :key="p.id" :data-testid="`rp-profile-${p.id}`">
              <td class="small">{{ dateTime(p.created_at) }}</td>
              <td>{{ p.label }} <span v-if="p.simulated" class="badge warn">Simulé</span></td>
              <td class="mono small">{{ p.files.map((f: any) => f.path).join(', ') }}</td>
              <td>{{ p.counts.app }}</td>
              <td>{{ p.counts.fiche }}</td>
              <td>{{ p.counts.info }}</td>
              <td>{{ p.author || '—' }}</td>
              <td><button v-if="data.can_edit" type="button" @click="openProfile(p.id)">Reprendre des faits</button></td>
            </tr>
          </tbody>
        </table>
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
.question.wide { grid-template-columns: minmax(0, 1fr); }
.question.wide .q-help { order: -1; }
.src { display: block; white-space: nowrap; }
.choices { border: none; padding: 0; margin: 0; display: grid; gap: 0.4rem; }
.choice { display: inline-flex; align-items: center; gap: 0.4rem; }
.choice.disabled { color: var(--text-muted); }
.file-input { margin-bottom: 0.75rem; }
.file-head { display: flex; gap: 0.5rem; margin-bottom: 0.35rem; }
.file-input textarea { width: 100%; font-size: 0.85em; }
.info-list { list-style: none; padding: 0; margin: 0 0 0.75rem; display: grid; gap: 0.35rem; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
td { overflow-wrap: anywhere; }
td button { white-space: nowrap; }
thead th { white-space: nowrap; }
.table-scroll { overflow-x: auto; }
@media (max-width: 760px) {
  .question { grid-template-columns: minmax(0, 1fr); }
  .card { overflow-x: auto; }
  table { min-width: 34rem; }
  td { overflow-wrap: normal; }
}
</style>
