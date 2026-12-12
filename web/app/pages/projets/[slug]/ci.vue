<script setup lang="ts">
// Intégration continue du projet (ADR-0022, vague 4, DP13). La CI ne détient aucun secret long :
// elle échange son jeton OIDC contre une session courte qui ne sait que proposer une nouvelle image
// pour une application et un environnement déclarés ici. Une personne habilitée approuve toujours.
// Parcours guidé : dépôts et branches, puis portée, puis instantané et comparaison avant publication.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const preview = ref<any | null>(null)
const reason = ref('')
const detail = ref<any | null>(null)
const restoring = ref<any | null>(null)
const prefillFrom = ref<string | null>(null)
const form = reactive<{ trusts: any[] }>({ trusts: [] })

const schema = computed<any>(() => data.value?.schema || { steps: [], issuers: [], environments: [], apps: [] })
const steps = computed(() => schema.value.steps.map((s: any) => ({ id: s.id, title: s.title })))
const stepId = computed(() => steps.value[step.value]?.id)
const isReview = computed(() => stepId.value === 'verifier')

function fill(decl: any | null) {
  form.trusts = (decl?.trusts || []).map((t: any) => ({ ...t, refsText: t.refs.join('\n'), environments: [...t.environments], apps: [...t.apps] }))
}
function declaration() {
  return {
    trusts: form.trusts.map((t: any) => ({
      issuer: t.issuer,
      repository: (t.repository || '').trim(),
      refs: String(t.refsText || '').split(/[\n,]/).map((x: string) => x.trim()).filter(Boolean),
      environments: t.environments,
      apps: t.apps,
    })),
  }
}
// ADR-0023 : brouillon et accompagnement (la suggestion vise le dernier dépôt de la liste).
const draft = useDraft({
  wizard: 'ci_trust',
  project: () => slug.value,
  step,
  snapshot: () => JSON.parse(JSON.stringify(form)),
  restore: (d, st) => {
    form.trusts = (d.trusts || []).map((t: any) => ({ ...t, environments: [...(t.environments || [])], apps: [...(t.apps || [])] }))
    step.value = Math.min(st, Math.max(0, steps.value.length - 2))
  },
  title: () => 'Confiance CI',
  enabled: () => !!data.value?.can_edit,
})
const lastTrust = computed(() => form.trusts[form.trusts.length - 1] || null)
const coachValues = computed(() => {
  const t = lastTrust.value
  if (!t) return {}
  return { repository: t.repository, refs: String(t.refsText || '').split(/[\n,]/).map((x: string) => x.trim()).filter(Boolean), environments: t.environments }
})
function applyCoach(field: string, value: any) {
  if (!lastTrust.value) addTrust()
  const t = lastTrust.value
  if (!t) return
  if (field === 'repository') t.repository = value
  else if (field === 'refs') {
    const refs = String(t.refsText || '').split(/[\n,]/).map((x: string) => x.trim()).filter(Boolean)
    if (!refs.includes(value)) t.refsText = [...refs, value].join('\n')
  } else if (field === 'environments') t.environments = [...value]
}

function addTrust() {
  form.trusts.push({ issuer: schema.value.issuers[0]?.slug || '', repository: '', refsText: 'refs/heads/main', environments: [], apps: [] })
}
function toggle(list: string[], value: string) {
  const i = list.indexOf(value)
  if (i >= 0) list.splice(i, 1)
  else list.push(value)
}

async function load() {
  data.value = await api.get(`/projects/${slug.value}/ci`)
  fill(data.value.current?.declaration || null)
}
onMounted(async () => {
  try {
    await load()
    const pre = takePrefill('ci', slug.value)
    const v = pre?.values
    if (v && data.value?.can_edit) {
      const issuer = schema.value.issuers.find((i: any) => i.issuer === 'https://token.actions.githubusercontent.com') || schema.value.issuers[0]
      form.trusts.push({ issuer: issuer?.slug || '', repository: v.repository, refsText: (v.refs || []).join('\n'), environments: [...(v.environments || [])], apps: [...(v.apps || [])] })
      prefillFrom.value = pre?.from || 'le dossier de dépôts'
    } else await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

async function next() {
  error.value = null
  if (step.value < steps.value.length - 2) {
    step.value += 1
    return
  }
  busy.value = true
  try {
    preview.value = await api.post(`/projects/${slug.value}/ci/preview`, { declaration: declaration() })
    step.value = steps.value.length - 1
  } catch (e: any) {
    error.value = errorText(e)
    step.value = /\/(environments|apps)/.test(e?.field || '') ? 1 : 0
  } finally {
    busy.value = false
  }
}

async function publish() {
  if (!preview.value) return
  busy.value = true
  error.value = null
  try {
    const row = await api.post(`/projects/${slug.value}/ci`, {
      declaration: declaration(), reason: reason.value, expected_version: preview.value.snapshot?.version ?? 0,
    })
    notice.value = row.previous_version
      ? `Version ${row.version} publiée. L’instantané de la version ${row.previous_version} reste consultable et rétablissable.`
      : `Version ${row.version} publiée. La CI peut maintenant échanger son jeton OIDC.`
    reason.value = ''
    preview.value = null
    step.value = 0
    await draft.clear()
    await load()
  } catch (e: any) {
    error.value = errorText(e)
    if (e?.code === 'stale_snapshot') preview.value = await api.post(`/projects/${slug.value}/ci/preview`, { declaration: declaration() }).catch(() => null)
  } finally {
    busy.value = false
  }
}

async function openVersion(v: number) {
  try {
    detail.value = await api.get(`/projects/${slug.value}/ci/versions/${v}`)
  } catch (e) {
    error.value = errorText(e)
  }
}
async function prepareRestore(v: number) {
  try {
    const old = await api.get(`/projects/${slug.value}/ci/versions/${v}`)
    restoring.value = { version: v, reason: '', preview: await api.post(`/projects/${slug.value}/ci/preview`, { declaration: old.version.declaration }) }
  } catch (e) {
    error.value = errorText(e)
  }
}
async function confirmRestore() {
  if (!restoring.value) return
  busy.value = true
  try {
    const row = await api.post(`/projects/${slug.value}/ci/restore`, {
      version: restoring.value.version, reason: restoring.value.reason, expected_version: restoring.value.preview.snapshot?.version ?? 0,
    })
    notice.value = `Version ${restoring.value.version} rétablie : nouvelle version ${row.version}.`
    restoring.value = null
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

const envName = (s: string) => schema.value.environments.find((e: any) => e.slug === s)?.name || s
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Intégration continue
        </div>
        <h1>Intégration continue</h1>
        <p class="small muted">
          Quels dépôts peuvent proposer une nouvelle image, depuis quelles branches, pour quelles applications et quels
          environnements. Aucun secret n’est stocké dans la CI : son jeton OIDC est échangé contre une session de
          {{ data?.session_minutes || 15 }} minutes qui ne sait que proposer. Une personne habilitée approuve.
        </p>
      </div>
    </div>

    <div v-if="error" class="banner bad" role="alert" data-testid="ci-error">{{ error }}</div>
    <DraftBanner :draft="draft" :steps="steps" />
    <div v-if="notice" class="banner ok" role="status" data-testid="ci-notice">{{ notice }}</div>
    <div v-if="prefillFrom" class="banner info" role="status" data-testid="prefill-banner">
      Un dépôt a été ajouté depuis « {{ prefillFrom }} » : vérifiez les références et la portée, puis comparez avec l’instantané avant de publier.
    </div>

    <section class="card" aria-labelledby="cur-title" data-testid="ci-current">
      <h2 id="cur-title">Confiance en vigueur</h2>
      <p v-if="!data?.current" class="empty">Aucune confiance publiée : aucune CI ne peut obtenir de session.</p>
      <template v-else>
        <p class="small muted">Version {{ data.current.version }} · {{ dateTime(data.current.created_at) }} · {{ data.current.author || '—' }}</p>
        <div class="table-scroll">
          <table>
            <thead>
              <tr><th scope="col">Dépôt</th><th scope="col">Émetteur</th><th scope="col">Références autorisées</th><th scope="col">Applications</th><th scope="col">Environnements</th></tr>
            </thead>
            <tbody>
              <tr v-for="t in data.current.trusts" :key="t.key" :data-testid="`ci-trust-${t.repository}`">
                <th scope="row" class="mono">{{ t.repository }}</th>
                <td>{{ t.issuer }}</td>
                <td class="mono small">{{ t.refs.join(', ') }}</td>
                <td>{{ t.apps.join(', ') }}</td>
                <td>{{ t.environments.map(envName).join(', ') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>

    <section v-if="data?.can_edit" class="card" aria-labelledby="wiz-title" data-testid="ci-wizard">
      <h2 id="wiz-title">{{ data?.current ? 'Modifier la confiance' : 'Déclarer la confiance CI' }}</h2>
      <p v-if="!schema.issuers.length" class="banner warn" data-testid="ci-no-issuer">
        Aucun émetteur CI n’est déclaré : un administrateur le fait dans « Intégration continue et analyse ».
      </p>
      <p v-if="!schema.apps.length" class="banner warn">Aucune application définie dans ce projet : la CI n’aurait rien à proposer.</p>
      <WizardSteps :steps="steps" :current="step" label="Étapes de la confiance CI" @go="i => (step = i)" />

      <div v-if="!isReview" class="question" :data-testid="`ci-step-${stepId}`">
        <div class="q-main">
          <p v-if="!form.trusts.length" class="empty">Aucun dépôt. Ajoutez celui dont la CI construit les images.</p>
          <div v-else class="table-scroll">
            <table class="edit-table">
              <thead v-if="stepId === 'depots'">
                <tr><th scope="col">Émetteur</th><th scope="col">Dépôt</th><th scope="col">Références (une par ligne)</th><th scope="col"><span class="sr-only">Actions</span></th></tr>
              </thead>
              <thead v-else>
                <tr><th scope="col">Dépôt</th><th scope="col">Applications</th><th scope="col">Environnements</th></tr>
              </thead>
              <tbody>
                <tr v-for="(t, i) in form.trusts" :key="i" :data-testid="`ci-row-${i}`">
                  <template v-if="stepId === 'depots'">
                    <td>
                      <select v-model="t.issuer" :aria-label="`Émetteur du dépôt ${i + 1}`" :data-testid="`ci-issuer-${i}`">
                        <option v-for="is in schema.issuers" :key="is.slug" :value="is.slug">{{ is.title }}</option>
                      </select>
                    </td>
                    <td><input v-model="t.repository" type="text" placeholder="equipe/depot" :aria-label="`Dépôt ${i + 1}`" :data-testid="`ci-repo-${i}`"><FieldCheck kind="ci_repo" :value="t.repository" :testid="`live-ci-repo-${i}`" @fix="v => (t.repository = v)" /></td>
                    <td><textarea v-model="t.refsText" rows="2" class="mono" :aria-label="`Références du dépôt ${i + 1}`" :data-testid="`ci-refs-${i}`" /></td>
                    <td><button type="button" @click="form.trusts.splice(i, 1)">Retirer</button></td>
                  </template>
                  <template v-else>
                    <th scope="row" class="mono">{{ t.repository || '—' }}</th>
                    <td>
                      <fieldset class="checks">
                        <legend class="sr-only">Applications de {{ t.repository }}</legend>
                        <label v-for="a in schema.apps" :key="a.slug" class="check">
                          <input type="checkbox" :checked="t.apps.includes(a.slug)" :data-testid="`ci-app-${i}-${a.slug}`" @change="toggle(t.apps, a.slug)"> {{ a.slug }}
                        </label>
                      </fieldset>
                    </td>
                    <td>
                      <fieldset class="checks">
                        <legend class="sr-only">Environnements de {{ t.repository }}</legend>
                        <label v-for="e in schema.environments" :key="e.slug" class="check">
                          <input type="checkbox" :checked="t.environments.includes(e.slug)" :data-testid="`ci-env-${i}-${e.slug}`" @change="toggle(t.environments, e.slug)">
                          {{ e.name }} <span v-if="e.kind === 'prod'" class="badge warn">production</span>
                        </label>
                      </fieldset>
                    </td>
                  </template>
                </tr>
              </tbody>
            </table>
          </div>
          <button v-if="stepId === 'depots'" type="button" data-testid="ci-add" :disabled="!schema.issuers.length" @click="addTrust">Ajouter un dépôt</button>
        </div>
        <StepCoach
          wizard="ci_trust" :step="stepId || 'depots'" :title="steps[step]?.title" :project="slug"
          :help="schema.steps[step]?.help" :values="coachValues" :readonly="!data?.can_edit" @apply="applyCoach"
        />
      </div>

      <div v-else data-testid="ci-step-verifier">
        <template v-if="preview">
          <div class="banner info" data-testid="ci-snapshot-banner">
            <template v-if="preview.snapshot">
              Instantané avant modification : version {{ preview.snapshot.version }} du {{ dateTime(preview.snapshot.created_at) }},
              empreinte <span class="mono">{{ preview.snapshot.digest.slice(0, 12) }}</span>. Elle reste consultable et rétablissable.
            </template>
            <template v-else>Première confiance CI : aucun instantané antérieur.</template>
          </div>
          <p><strong>{{ preview.changed }}</strong> ligne(s) modifiée(s). Publier ne crée ni session ni demande.</p>
          <CompareTable :rows="preview.rows" testid="ci-compare" />
          <label for="ci-reason" class="q-label">Motif de la modification</label>
          <input id="ci-reason" v-model="reason" type="text" maxlength="500" placeholder="Ex. : pipeline de l’équipe portail" data-testid="ci-reason">
        </template>
        <StepCoach wizard="ci_trust" step="verifier" title="Vérifier et publier" :project="slug" :values="coachValues" class="step-coach-wide" />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button v-if="!isReview" type="button" class="primary" :disabled="busy" data-testid="ci-next" @click="next">
          {{ step === steps.length - 2 ? 'Comparer avec l’instantané' : 'Suivant' }}
        </button>
        <button
          v-else type="button" class="primary" :disabled="busy || !preview || !reason.trim() || preview.changed === 0"
          data-testid="ci-publish" @click="publish"
        >Publier la nouvelle version</button>
      </div>
    </section>

    <section class="card" aria-labelledby="ses-title" data-testid="ci-sessions">
      <h2 id="ses-title">Sessions CI récentes</h2>
      <p v-if="!data?.activity?.sessions?.length" class="empty">Aucune session : la CI n’a encore rien échangé.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Date</th><th scope="col">Dépôt</th><th scope="col">Référence</th><th scope="col">Commit</th>
              <th scope="col">Portée</th><th scope="col">Livraisons proposées</th><th scope="col">Confiance</th><th scope="col">État</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in data.activity.sessions" :key="s.id">
              <td class="small">{{ dateTime(s.created_at) }}</td>
              <td class="mono small">{{ s.repository }}</td>
              <td class="mono small">{{ s.ref }}</td>
              <td class="mono small">{{ s.sha || '—' }}</td>
              <td class="small">{{ s.apps.join(', ') }} · {{ s.environments.map(envName).join(', ') }}</td>
              <td>{{ s.deliveries }}</td>
              <td>v{{ s.ci_version }}</td>
              <td><span class="badge" :class="s.active ? 'info' : 'neutral'">{{ s.active ? 'Active' : 'Expirée' }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" aria-labelledby="ref-title" data-testid="ci-refusals">
      <h2 id="ref-title">Refus consignés</h2>
      <p class="small muted">La CI reçoit toujours le même refus, sans détail ; le motif précis n’est visible qu’ici.</p>
      <p v-if="!data?.activity?.refusals?.length" class="empty">Aucun refus.</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">Date</th><th scope="col">Émetteur</th><th scope="col">Dépôt</th><th scope="col">Référence</th><th scope="col">Motif</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in data.activity.refusals" :key="i" :data-testid="`ci-refusal-${r.code}`">
              <td class="small">{{ dateTime(r.created_at) }}</td>
              <td>{{ r.issuer || '—' }}</td>
              <td class="mono small">{{ r.repository || '—' }}</td>
              <td class="mono small">{{ r.ref || '—' }}</td>
              <td><span class="badge warn">{{ r.label }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" aria-labelledby="wf-title" data-testid="ci-workflow">
      <h2 id="wf-title">Exemple de pipeline (GitHub Actions)</h2>
      <p class="small muted">À copier dans le dépôt. Aucun secret Rackloom ; seule la permission <span class="mono">id-token: write</span> est nécessaire.</p>
      <pre class="file-view">{{ data?.workflow_example }}</pre>
    </section>

    <section v-if="data?.versions?.length" class="card" aria-labelledby="ver-title" data-testid="ci-history">
      <h2 id="ver-title">Historique des versions</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Version</th><th scope="col">Date</th><th scope="col">Auteur</th><th scope="col">Dépôts</th><th scope="col">Motif</th><th scope="col">Actions</th></tr></thead>
          <tbody>
            <tr v-for="v in data.versions" :key="v.version" :data-testid="`ci-version-${v.version}`">
              <td>{{ v.version }}<span v-if="v.restored_from" class="small muted"> (retour à {{ v.restored_from }})</span></td>
              <td class="small">{{ dateTime(v.created_at) }}</td>
              <td>{{ v.author || '—' }}</td>
              <td>{{ v.trusts }}</td>
              <td>{{ v.reason }}</td>
              <td class="actions">
                <button type="button" :data-testid="`ci-open-version-${v.version}`" @click="openVersion(v.version)">Voir les changements</button>
                <button v-if="data.can_edit && v.version !== data.current?.version" type="button" @click="prepareRestore(v.version)">Revenir à cette version</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="detail" class="sub" data-testid="ci-version-detail">
        <h3>Version {{ detail.version.version }} : changements par rapport à l’instantané précédent</h3>
        <CompareTable :rows="detail.rows" only-changed testid="ci-version-compare" />
        <button type="button" @click="detail = null">Fermer</button>
      </div>
      <div v-if="restoring" class="sub" data-testid="ci-restore-preview">
        <h3>Revenir à la version {{ restoring.version }}</h3>
        <p class="small muted">Instantané avant modification : version {{ restoring.preview.snapshot?.version }}. Le retour crée une nouvelle version.</p>
        <CompareTable :rows="restoring.preview.rows" only-changed testid="ci-restore-compare" />
        <label for="ci-restore-reason" class="q-label">Motif</label>
        <input id="ci-restore-reason" v-model="restoring.reason" type="text" maxlength="500">
        <div class="actions">
          <button type="button" @click="restoring = null">Annuler</button>
          <button type="button" class="primary" :disabled="busy || !restoring.reason.trim() || restoring.preview.changed === 0" @click="confirmRestore">Confirmer le retour</button>
        </div>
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
.edit-table { margin-bottom: 0.5rem; }
.edit-table select, .edit-table input[type='text'], .edit-table textarea { width: 100%; min-width: 9rem; }
.edit-table td:last-child { width: 1%; white-space: nowrap; }
.checks { border: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 0.2rem 0.8rem; }
.check { display: inline-flex; align-items: center; gap: 0.3rem; white-space: nowrap; }
td { overflow-wrap: anywhere; }
td button { white-space: nowrap; }
thead th { white-space: nowrap; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
.file-view { max-height: 26rem; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; background: var(--surface-2); padding: 0.75rem; border-radius: var(--radius); font-size: 0.85em; }
.table-scroll { overflow-x: auto; }
@media (max-width: 760px) {
  .question { grid-template-columns: minmax(0, 1fr); }
  .card { overflow-x: auto; }
  table { min-width: 34rem; }
  td { overflow-wrap: normal; }
}
</style>
