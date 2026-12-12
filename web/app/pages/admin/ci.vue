<script setup lang="ts">
// Intégration continue et analyse (ADR-0022, vague 4) :
//  - émetteurs OIDC de CI : URL, audience, noms des revendications, clés publiques seulement ;
//    chaque modification montre l'instantané en vigueur et la comparaison (clés ajoutées / retirées) ;
//  - sources d'analyse (Scanoria) : jeton de dépôt des verdicts montré une seule fois, révocable ;
//  - organisations GitHub autorisées et gabarits de dépôt (vague 4b, DP14).
// Administrateur réauthentifié, motif obligatoire, audit ; le serveur revalide tout.
const api = useApi()
const { guarded } = useStepUp()
const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)

const steps = [
  { id: 'emetteur', title: 'Émetteur' },
  { id: 'cles', title: 'Clés publiques' },
  { id: 'verifier', title: 'Vérifier et publier' },
]
const step = ref(0)
const editing = ref<any | null>(null)
const preview = ref<any | null>(null)
const newSource = reactive({ slug: 'scanoria', title: 'Scanoria', reason: '' })
const revealed = ref<any | null>(null)
const revoking = ref<any | null>(null)

const github = ref<any | null>(null)
const orgEdit = ref<{ text: string; reason: string } | null>(null)
const orgPreview = ref<any | null>(null)

async function load() {
  const [ci, gh] = await Promise.all([api.get('/admin/ci'), api.get('/admin/github')])
  data.value = ci
  github.value = gh
}

function orgList(): string[] {
  return String(orgEdit.value?.text || '').split(/[\n,]/).map(x => x.trim()).filter(Boolean)
}
function startOrgs() {
  orgEdit.value = { text: (github.value?.current?.settings?.organizations || []).join('\n'), reason: '' }
  orgPreview.value = null
}
async function compareOrgs() {
  error.value = null
  try {
    orgPreview.value = await api.post('/admin/github/preview', { settings: { organizations: orgList() } })
  } catch (e) {
    error.value = errorText(e)
  }
}
async function publishOrgs() {
  if (!orgEdit.value || !orgPreview.value) return
  busy.value = true
  error.value = null
  try {
    const row: any = await guarded('autoriser des organisations GitHub', () =>
      api.post('/admin/github', {
        settings: { organizations: orgList() }, reason: orgEdit.value?.reason, expected_version: orgPreview.value?.snapshot?.version ?? 0,
      }))
    notice.value = `Organisations GitHub : version ${row.version} publiée.`
    orgEdit.value = null
    orgPreview.value = null
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
function settingValue(t: any, key: string): string {
  return t.settings.find((x: any) => x.key === key)?.value || '—'
}
// ADR-0023 : l'émetteur en cours de saisie (clés publiques comprises) est repris sur un autre appareil.
const draft = useDraft({
  wizard: 'ci_issuer',
  step,
  snapshot: () => (editing.value ? { editing: JSON.parse(JSON.stringify(editing.value)) } : {}),
  restore: (d, st) => {
    if (!d.editing) return
    editing.value = { ...d.editing, reason: d.editing.reason || '' }
    step.value = Math.min(st, 1)
    preview.value = null
  },
  title: () => editing.value?.title || 'Émetteur OIDC',
})
const issuerStepIds = ['emetteur', 'cles', 'verifier']
onMounted(async () => {
  try {
    await load()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

function startIssuer(row: any | null) {
  const preset = data.value?.presets?.[0]
  editing.value = row
    ? { slug: row.slug, title: row.title, issuer: row.issuer, audience: row.audience, claims: { ...row.claims }, jwks: JSON.stringify(row.definition.jwks, null, 2), expected: row.version, reason: '', existing: true }
    : { slug: 'github-actions', title: preset?.label || '', issuer: preset?.issuer || '', audience: 'rackloom', claims: { ...(preset?.claims || {}) }, jwks: '', expected: 0, reason: '', existing: false }
  step.value = 0
  preview.value = null
}
function applyPreset(value: string) {
  const p = data.value?.presets?.find((x: any) => x.value === value)
  if (!p || !editing.value) return
  editing.value.claims = { ...p.claims }
  if (p.issuer) editing.value.issuer = p.issuer
  if (!editing.value.existing) editing.value.title = p.label
}
function definition() {
  const e = editing.value
  let jwks: any = null
  try {
    jwks = JSON.parse(e.jwks)
  } catch {
    jwks = e.jwks
  }
  return { title: e.title, issuer: e.issuer.trim(), audience: e.audience.trim(), claims: e.claims, jwks }
}
async function nextIssuer() {
  error.value = null
  if (step.value === 0) {
    step.value = 1
    return
  }
  busy.value = true
  try {
    preview.value = await api.post('/admin/ci/issuers/preview', { slug: editing.value.slug, definition: definition() })
    step.value = 2
  } catch (e: any) {
    error.value = errorText(e)
    step.value = (e?.field || '').startsWith('/definition/jwks') ? 1 : 0
  } finally {
    busy.value = false
  }
}
async function publishIssuer() {
  busy.value = true
  error.value = null
  try {
    const row: any = await guarded('déclarer un émetteur CI', () =>
      api.post('/admin/ci/issuers', {
        slug: editing.value.slug, definition: definition(), reason: editing.value.reason, expected_version: preview.value?.snapshot?.version ?? 0,
      }))
    notice.value = `Émetteur ${row.slug} : version ${row.version} publiée.`
    editing.value = null
    await draft.clear()
    preview.value = null
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function createSource() {
  busy.value = true
  error.value = null
  try {
    revealed.value = await guarded('déclarer une source d’analyse', () => api.post('/admin/quality/sources', { ...newSource }))
    newSource.reason = ''
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function revokeSource() {
  if (!revoking.value) return
  busy.value = true
  try {
    await guarded('révoquer une source d’analyse', () => api.post(`/admin/quality/sources/${revoking.value.slug}/revoke`, { reason: revoking.value.reason }))
    notice.value = `Source ${revoking.value.slug} révoquée : ses verdicts ne comptent plus pour la porte de qualité.`
    revoking.value = null
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
const claimLabels: Record<string, string> = { repository: 'Dépôt', ref: 'Branche ou étiquette', sha: 'Commit', workflow: 'Pipeline' }
const contractRows = [
  ['image', 'Image analysée, épinglée : registre/chemin[:étiquette]@sha256:…'],
  ['verdict', 'pass, warn ou fail'],
  ['counts', 'Compteurs critical, high, medium, low (entiers)'],
  ['scanned_at', 'Date de l’analyse, ISO 8601 avec fuseau'],
  ['report_ref', 'Référence du rapport (80 caractères, sans URL), facultative'],
]
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">Configuration › Intégration continue et analyse</div>
        <h1>Intégration continue et analyse</h1>
        <p class="small muted">
          Les émetteurs OIDC permettent à une CI d’obtenir une session courte sans aucun secret stocké. Les sources d’analyse
          déposent un verdict par empreinte d’image, que la porte de qualité de chaque environnement peut exiger. Les
          organisations GitHub autorisées et les gabarits encadrent les dépôts déclarés par les projets.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="admin-ci-error">{{ error }}</div>
    <DraftBanner :draft="draft" :steps="issuerStepIds.map(id => ({ title: id === 'emetteur' ? 'Émetteur' : id === 'cles' ? 'Clés publiques' : 'Vérifier' }))" />
    <div v-if="notice" class="banner ok" role="status" data-testid="admin-ci-notice">{{ notice }}</div>

    <section class="card" aria-labelledby="iss-title" data-testid="ci-issuers">
      <div class="field-head">
        <h2 id="iss-title">Émetteurs OIDC de CI</h2>
        <button type="button" data-testid="ci-issuer-new" @click="startIssuer(null)">Déclarer un émetteur</button>
      </div>
      <p v-if="!data?.issuers?.length" class="empty">Aucun émetteur : aucune CI ne peut échanger de jeton.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr><th scope="col">Identifiant</th><th scope="col">Titre</th><th scope="col">Émetteur</th><th scope="col">Audience</th><th scope="col">Clés publiques</th><th scope="col">Version</th><th scope="col"><span class="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="i in data.issuers" :key="i.slug" :data-testid="`ci-issuer-${i.slug}`">
              <th scope="row" class="mono">{{ i.slug }}</th>
              <td>{{ i.title }}</td>
              <td class="mono small">{{ i.issuer }}</td>
              <td class="mono small">{{ i.audience }}</td>
              <td class="small"><span v-for="k in i.keys" :key="k.kid" class="mono key">{{ k.kid }} · {{ k.fingerprint }}</span></td>
              <td class="small">v{{ i.version }} · {{ dateTime(i.created_at) }}</td>
              <td><button type="button" :data-testid="`ci-issuer-edit-${i.slug}`" @click="startIssuer(i)">Modifier</button></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="editing" class="sub" data-testid="ci-issuer-wizard">
        <WizardSteps :steps="steps" :current="step" label="Étapes de l’émetteur" @go="i => (step = i)" />
        <div v-if="step === 0" class="question">
          <div class="q-main form-grid">
            <label for="is-preset">Modèle</label>
            <select id="is-preset" data-testid="ci-issuer-preset" @change="applyPreset(($event.target as HTMLSelectElement).value)">
              <option value="">Choisir…</option>
              <option v-for="p in data.presets" :key="p.value" :value="p.value">{{ p.label }}</option>
            </select>
            <label for="is-slug">Identifiant</label>
            <input id="is-slug" v-model="editing.slug" type="text" class="mono" :disabled="editing.existing" data-testid="ci-issuer-slug">
            <label for="is-title">Titre</label>
            <input id="is-title" v-model="editing.title" type="text" data-testid="ci-issuer-title">
            <label for="is-url">URL de l’émetteur (https)</label>
            <input id="is-url" v-model="editing.issuer" type="text" class="mono" data-testid="ci-issuer-url">
            <label for="is-aud">Audience attendue</label>
            <input id="is-aud" v-model="editing.audience" type="text" class="mono" data-testid="ci-issuer-audience">
            <table class="claims">
              <thead><tr><th scope="col">Information</th><th scope="col">Revendication du jeton</th></tr></thead>
              <tbody>
                <tr v-for="(label, key) in claimLabels" :key="key">
                  <th scope="row">{{ label }}</th>
                  <td><input v-model="editing.claims[key]" type="text" class="mono" :aria-label="`Revendication ${label}`"></td>
                </tr>
              </tbody>
            </table>
          </div>
          <StepCoach
            wizard="ci_issuer" step="emetteur" title="Émetteur" :values="{ title: editing.title }"
            :help="[
              'L’émetteur est l’URL qui signe les jetons de la CI (pour GitHub Actions : token.actions.githubusercontent.com).',
              'L’audience est la valeur que le pipeline demande ; un jeton émis pour une autre audience est refusé.',
              'Les revendications disent où lire le dépôt et la branche dans le jeton ; le modèle les remplit.',
            ]"
            @apply="(f: string, v: any) => { if (f === 'title') editing.title = v }"
          />
        </div>
        <div v-else-if="step === 1" class="question">
          <div class="q-main">
            <label for="is-jwks" class="q-label">Clés publiques (JWKS)</label>
            <textarea id="is-jwks" v-model="editing.jwks" rows="12" class="mono" placeholder="{&quot;keys&quot;: [ … ]}" data-testid="ci-issuer-jwks" />
            <FieldCheck kind="yaml" :value="editing.jwks" testid="live-jwks" />
          </div>
          <StepCoach
            wizard="ci_issuer" step="cles" title="Clés publiques"
            :help="[
              'Collez le document JWKS publié par l’émetteur (adresse « jwks_uri » de sa configuration OIDC).',
              'Seules des clés publiques sont acceptées : une clé privée est refusée et n’est pas enregistrée.',
              'Récupération automatique des clés : non disponible ; une rotation se fait ici, avec comparaison.',
            ]"
          />
        </div>
        <div v-else-if="preview" data-testid="ci-issuer-review">
          <div class="banner info" data-testid="ci-issuer-snapshot">
            <template v-if="preview.snapshot">
              Instantané avant modification : version {{ preview.snapshot.version }} du {{ dateTime(preview.snapshot.created_at) }},
              empreinte <span class="mono">{{ preview.snapshot.digest.slice(0, 12) }}</span>.
            </template>
            <template v-else>Nouvel émetteur : aucun instantané antérieur.</template>
          </div>
          <CompareTable :rows="preview.rows" testid="ci-issuer-compare" />
          <label for="is-reason" class="q-label">Motif</label>
          <input id="is-reason" v-model="editing.reason" type="text" maxlength="500" data-testid="ci-issuer-reason">
          <StepCoach
            wizard="ci_issuer" step="verifier" title="Vérifier et publier" :values="{ reason: editing.reason }" class="step-coach-wide"
            @apply="(f: string, v: any) => { if (f === 'reason') editing.reason = v }"
          />
        </div>
        <div class="actions wizard-actions">
          <DraftStatus :draft="draft" />
          <button type="button" :disabled="busy" @click="step === 0 ? (editing = null) : (step -= 1)">{{ step === 0 ? 'Annuler' : 'Précédent' }}</button>
          <button v-if="step < 2" type="button" class="primary" :disabled="busy" data-testid="ci-issuer-next" @click="nextIssuer">
            {{ step === 1 ? 'Comparer avec l’instantané' : 'Suivant' }}
          </button>
          <button v-else type="button" class="primary" :disabled="busy || !editing.reason.trim() || !preview?.changed" data-testid="ci-issuer-publish" @click="publishIssuer">Publier</button>
        </div>
      </div>
    </section>

    <section class="card" aria-labelledby="src-title" data-testid="quality-sources">
      <h2 id="src-title">Sources d’analyse des images</h2>
      <div v-if="revealed" class="banner warn" role="status" data-testid="quality-token">
        <p><strong>Jeton de la source {{ revealed.slug }}</strong> : copiez-le maintenant dans la configuration de la source, il ne sera plus affiché.</p>
        <p class="mono token">{{ revealed.token }}</p>
        <button type="button" @click="revealed = null">J’ai copié le jeton</button>
      </div>
      <p v-if="!data?.sources?.length" class="empty">Aucune source : la porte de qualité ne peut pas être satisfaite.</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">Identifiant</th><th scope="col">Titre</th><th scope="col">Verdicts reçus</th><th scope="col">Dernier verdict</th><th scope="col">État</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
          <tbody>
            <tr v-for="s in data.sources" :key="s.slug" :data-testid="`quality-source-${s.slug}`">
              <th scope="row" class="mono">{{ s.slug }}</th>
              <td>{{ s.title }} <SimBadge v-if="s.simulated" /></td>
              <td>{{ s.verdicts }}</td>
              <td class="small">{{ s.last_received_at ? dateTime(s.last_received_at) : '—' }}</td>
              <td><span class="badge" :class="s.revoked_at ? 'neutral' : 'ok'">{{ s.revoked_at ? 'Révoquée' : 'Active' }}</span></td>
              <td><button v-if="!s.revoked_at" type="button" @click="revoking = { slug: s.slug, reason: '' }">Révoquer</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="revoking" class="sub">
        <label for="rv-reason" class="q-label">Motif de la révocation de {{ revoking.slug }}</label>
        <input id="rv-reason" v-model="revoking.reason" type="text" maxlength="500">
        <div class="actions">
          <button type="button" @click="revoking = null">Annuler</button>
          <button type="button" class="danger" :disabled="busy || !revoking.reason.trim()" @click="revokeSource">Révoquer</button>
        </div>
      </div>
      <div class="sub">
        <h3>Déclarer une source</h3>
        <div class="form-grid">
          <label for="qs-slug">Identifiant</label>
          <input id="qs-slug" v-model="newSource.slug" type="text" class="mono" data-testid="quality-source-slug">
          <label for="qs-title">Titre</label>
          <input id="qs-title" v-model="newSource.title" type="text" data-testid="quality-source-title">
          <label for="qs-reason">Motif</label>
          <input id="qs-reason" v-model="newSource.reason" type="text" maxlength="500" data-testid="quality-source-reason">
        </div>
        <div class="actions">
          <button type="button" class="primary" :disabled="busy || !newSource.reason.trim()" data-testid="quality-source-create" @click="createSource">Créer la source et son jeton</button>
        </div>
      </div>
    </section>

    <section class="card" aria-labelledby="ctr-title" data-testid="quality-contract">
      <h2 id="ctr-title">Contrat de dépôt d’un verdict</h2>
      <p class="small muted">
        <span class="mono">POST {{ data?.verdict_contract?.path }}</span> avec le jeton de la source en « Authorization: Bearer ».
        Le verdict est une donnée non fiable : schéma strict, aucun champ supplémentaire, aucune URL. Adaptateur Scanoria : non vérifié.
      </p>
      <table>
        <thead><tr><th scope="col">Champ</th><th scope="col">Contenu</th></tr></thead>
        <tbody>
          <tr v-for="[k, v] in contractRows" :key="k"><th scope="row" class="mono">{{ k }}</th><td>{{ v }}</td></tr>
        </tbody>
      </table>
    </section>
    <section class="card" aria-labelledby="gh-title" data-testid="github-settings">
      <h2 id="gh-title">Dépôts GitHub : organisations autorisées et gabarits</h2>
      <div class="banner info" data-testid="github-creation">
        <strong>{{ github?.creation?.label }}.</strong> {{ github?.creation?.reason }}
      </div>
      <p v-if="!github?.current" class="empty">Aucune organisation autorisée : aucun projet ne peut déclarer de dépôt.</p>
      <template v-else>
        <p class="small muted">Version {{ github.current.version }} · {{ dateTime(github.current.created_at) }} · {{ github.current.author || '—' }} · {{ github.current.reason }}</p>
        <table data-testid="github-orgs">
          <thead><tr><th scope="col">Organisation</th><th scope="col">Dépôts créés</th></tr></thead>
          <tbody>
            <tr v-for="o in github.current.settings.organizations" :key="o"><th scope="row" class="mono">{{ o }}</th><td>Privés, par gabarit</td></tr>
          </tbody>
        </table>
      </template>
      <button v-if="!orgEdit" type="button" data-testid="github-orgs-edit" @click="startOrgs">{{ github?.current ? 'Modifier les organisations' : 'Autoriser une organisation' }}</button>
      <div v-else class="sub question" data-testid="github-orgs-editor">
        <div class="q-main">
          <label for="gh-orgs" class="q-label">Organisations (une par ligne)</label>
          <textarea id="gh-orgs" v-model="orgEdit.text" rows="3" class="mono" data-testid="github-orgs-text" />
          <button type="button" data-testid="github-orgs-compare" @click="compareOrgs">Comparer avec l’instantané</button>
          <template v-if="orgPreview">
            <div class="banner info" data-testid="github-snapshot">
              <template v-if="orgPreview.snapshot">Instantané avant modification : version {{ orgPreview.snapshot.version }}, empreinte <span class="mono">{{ orgPreview.snapshot.digest.slice(0, 12) }}</span>.</template>
              <template v-else>Première déclaration : aucun instantané antérieur.</template>
            </div>
            <CompareTable :rows="orgPreview.rows" testid="github-compare" />
            <label for="gh-reason" class="q-label">Motif</label>
            <input id="gh-reason" v-model="orgEdit.reason" type="text" maxlength="500" data-testid="github-reason">
          </template>
          <div class="actions wizard-actions">
            <button type="button" @click="orgEdit = null">Annuler</button>
            <button type="button" class="primary" :disabled="busy || !orgPreview || !orgEdit.reason.trim() || orgPreview.changed === 0" data-testid="github-publish" @click="publishOrgs">Publier</button>
          </div>
        </div>
        <aside class="q-help" aria-label="Accompagnement : organisations GitHub">
          <p class="small">Seules ces organisations peuvent recevoir un dépôt déclaré par un projet.</p>
          <p class="small">Retirer une organisation bloque le rendu des dépôts qui la visent ; rien n’est supprimé sur GitHub.</p>
          <p class="small">Les gabarits fixent la visibilité (jamais public), la protection de la branche et les fichiers posés.</p>
        </aside>
      </div>
      <h3>Gabarits de dépôt chargés</h3>
      <p v-if="!github?.templates?.length" class="empty">Aucun gabarit chargé (catalog/repos).</p>
      <div v-else class="table-scroll">
        <table data-testid="github-templates">
          <thead>
            <tr><th scope="col">Gabarit</th><th scope="col">Titre</th><th scope="col">Visibilité</th><th scope="col">Revue</th><th scope="col">Contrôles requis</th><th scope="col">Fichiers</th><th scope="col">Empreinte</th></tr>
          </thead>
          <tbody>
            <tr v-for="t in github.templates" :key="t.ref">
              <th scope="row" class="mono nowrap">{{ t.ref }}</th>
              <td>{{ t.title }}</td>
              <td>{{ settingValue(t, 'visibility') }}</td>
              <td>{{ settingValue(t, 'protection.required_reviews') }}</td>
              <td>{{ settingValue(t, 'protection.required_checks') }}</td>
              <td class="mono small">{{ t.files.map((f: any) => f.path).join(', ') }}</td>
              <td class="mono small nowrap">{{ t.digest.slice(0, 12) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <StepUpDialog />
  </div>
</template>

<style scoped>
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; padding: 0.85rem 0; }
.q-main { min-width: 0; }
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-help { background: var(--surface-2); border-radius: var(--radius); padding: 0.6rem 0.8rem; align-self: start; }
.q-help p { margin: 0 0 0.4rem; }
.form-grid { display: grid; gap: 0.4rem; max-width: 42rem; }
.form-grid input, .form-grid select, textarea { width: 100%; }
.claims { margin-top: 0.6rem; }
.claims input { width: 100%; }
.key { display: block; }
.token { overflow-wrap: anywhere; user-select: all; }
td { overflow-wrap: anywhere; }
td button { white-space: nowrap; }
thead th { white-space: nowrap; }
.nowrap { white-space: nowrap; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
.table-scroll { overflow-x: auto; }
@media (max-width: 760px) { .question { grid-template-columns: minmax(0, 1fr); } }
</style>
