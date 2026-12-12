<script setup lang="ts">
// Duplication vers un autre environnement (ADR-0023, vague 2, évolution 6). On reprend le besoin de ce qui
// tourne dans la source ; Rackloom recalcule la technique pour la cible et ouvre des demandes ordinaires,
// approuvées comme les autres. Rien ne s'exécute à la création ; la production se confirme.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const inventory = ref<any | null>(null)
const preview = ref<any | null>(null)
const result = ref<any | null>(null)
const form = reactive<{ source: string; target: string; items: string[]; confirm_production: boolean; reason: string }>({
  source: '', target: '', items: [], confirm_production: false, reason: '',
})
const steps = [
  { id: 'environnements', title: 'Source et cible' },
  { id: 'elements', title: 'Éléments' },
  { id: 'verifier', title: 'Vérifier et créer' },
]
const stepId = computed(() => steps[step.value]!.id)
const envOf = (s: string) => data.value?.environments.find((e: any) => e.slug === s)
const targetProd = computed(() => !!envOf(form.target)?.is_production)
const STATE_TONE: Record<string, string> = { absent: 'info', present: 'warn', same: 'neutral', other: 'warn' }

async function load() {
  data.value = await api.get(`/projects/${slug.value}/duplication`)
  const envs = data.value.environments
  if (!form.source) form.source = envs[0]?.slug || ''
  if (!form.target) form.target = envs.find((e: any) => e.slug !== form.source && !e.is_production)?.slug || ''
}
const draft = useDraft({
  wizard: 'duplicate',
  project: () => slug.value,
  step,
  snapshot: () => ({ source: form.source, target: form.target, items: [...form.items], reason: form.reason }),
  restore: (d, st) => {
    Object.assign(form, { source: d.source || '', target: d.target || '', items: d.items || [], reason: d.reason || '' })
    step.value = 0
    if (st > 0) notice.value = 'Brouillon repris : relancez la lecture de la source pour retrouver vos éléments.'
  },
  title: () => (form.source && form.target ? `${form.source} → ${form.target}` : 'Duplication'),
  enabled: () => !!data.value?.can_edit,
})
onMounted(async () => {
  try {
    await load()
    await draft.check()
  } catch (e) {
    error.value = errorText(e)
  }
})

async function readSource() {
  busy.value = true
  error.value = null
  try {
    const out = await api.get(`/projects/${slug.value}/duplication?source=${encodeURIComponent(form.source)}&target=${encodeURIComponent(form.target)}`)
    inventory.value = out.inventory
    const eligible = new Set(out.inventory.items.filter((i: any) => i.eligible).map((i: any) => i.id))
    form.items = form.items.filter(i => eligible.has(i))
    if (!form.items.length) form.items = [...eligible] as string[]
    step.value = 1
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function toReview() {
  busy.value = true
  error.value = null
  try {
    preview.value = await api.post(`/projects/${slug.value}/duplication/preview`, {
      source: form.source, target: form.target, items: form.items, ...(targetProd.value ? { confirm_production: form.confirm_production } : {}),
    })
    step.value = 2
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function next() {
  if (stepId.value === 'environnements') await readSource()
  else await toReview()
}
const blockedCount = computed(() => (preview.value?.items || []).filter((i: any) => i.outcome === 'blocked').length)
async function create() {
  busy.value = true
  error.value = null
  try {
    const digests: Record<string, string> = {}
    for (const it of preview.value.items) if (it.digest) digests[it.id] = it.digest
    result.value = await api.post(`/projects/${slug.value}/duplication`, {
      source: form.source, target: form.target, items: form.items, reason: form.reason.trim(), digests,
      ...(targetProd.value ? { confirm_production: form.confirm_production } : {}),
    })
    await draft.clear()
    data.value = await api.get(`/projects/${slug.value}/duplication`)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
function restart() {
  result.value = null
  preview.value = null
  inventory.value = null
  form.items = []
  form.reason = ''
  step.value = 0
}
const coachValues = computed(() => {
  const v: Record<string, any> = {}
  if (form.target && (!targetProd.value || form.confirm_production)) v.environment = form.target
  if (form.reason) v.reason = form.reason
  return v
})
function applyCoach(field: string, value: any) {
  if (field === 'environment') form.target = value
  else if (field === 'reason') form.reason = value
}
const observed = computed(() => [...new Set((preview.value?.items || []).flatMap((i: any) => i.blocked.map((b: any) => b.code)))] as string[])
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Dupliquer vers un autre environnement
        </div>
        <h1>Dupliquer vers un autre environnement</h1>
        <p class="small muted">
          La cible reçoit le même besoin que la source. Rackloom recalcule toute la technique pour elle (réseau, nom,
          taille, exposition) et ouvre des demandes ordinaires, approuvées comme les autres. Rien ne s’exécute ici.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="dup-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status">{{ notice }}</div>
    <DraftBanner :draft="draft" :steps="steps" />

    <section v-if="result" class="card" aria-labelledby="dup-done-title" data-testid="dup-result">
      <h2 id="dup-done-title">{{ result.created }} demande(s) ouverte(s) en {{ result.target.name }}</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Élément</th><th scope="col">Résultat</th><th scope="col">Suite</th></tr></thead>
          <tbody>
            <tr v-for="r in result.results" :key="r.id" :data-testid="`dup-result-${r.id}`">
              <th scope="row">{{ r.label }}</th>
              <td>
                <span class="badge" :class="r.outcome === 'created' ? 'ok' : 'bad'">{{ r.outcome === 'created' ? 'Demande ouverte' : 'Refusé' }}</span>
                <div v-if="r.message" class="small muted">{{ r.message }}</div>
              </td>
              <td>
                <NuxtLink v-if="r.change_id" :to="`/demandes/${r.change_id}`">{{ r.ref || 'Ouvrir la demande' }}</NuxtLink>
                <span v-else class="small muted">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="small muted">Chaque demande suit son circuit habituel : plan, approbation, admission au démarrage.</p>
      <button type="button" data-testid="dup-restart" @click="restart">Nouvelle duplication</button>
    </section>

    <section v-else-if="data" class="card" aria-labelledby="dup-wiz-title" data-testid="dup-wizard">
      <h2 id="dup-wiz-title">Assistant de duplication</h2>
      <p v-if="!data.can_edit" class="banner info">Lecture seule : les opérateurs du projet dupliquent un environnement.</p>
      <WizardSteps :steps="steps" :current="step" label="Étapes de la duplication" @go="i => { if (i < step) step = i }" />

      <div v-if="stepId === 'environnements'" class="question" data-testid="dup-step-environnements">
        <div class="q-main">
          <div class="pair">
            <div>
              <label for="dup-source" class="q-label">Source</label>
              <select id="dup-source" v-model="form.source" data-testid="dup-source">
                <option v-for="e in data.environments" :key="e.slug" :value="e.slug">{{ e.name }}{{ e.is_production ? ' (production)' : '' }}</option>
              </select>
            </div>
            <span class="arrow" aria-hidden="true">→</span>
            <div>
              <label for="dup-target" class="q-label">Cible</label>
              <select id="dup-target" v-model="form.target" data-testid="dup-target">
                <option v-for="e in data.environments.filter((x: any) => x.slug !== form.source)" :key="e.slug" :value="e.slug">
                  {{ e.name }}{{ e.is_production ? ' (production)' : '' }}
                </option>
              </select>
            </div>
          </div>
          <label v-if="targetProd" class="check prod-confirm">
            <input v-model="form.confirm_production" type="checkbox" data-testid="dup-confirm-prod">
            Je demande explicitement la production comme cible.
          </label>
        </div>
        <StepCoach
          wizard="duplicate" step="environnements" title="Source et cible" :project="slug" :values="coachValues"
          :readonly="!data.can_edit" @apply="applyCoach"
        />
      </div>

      <div v-else-if="stepId === 'elements'" class="question wide" data-testid="dup-step-elements">
        <div class="q-main">
          <p v-if="!inventory?.items.length" class="empty">Rien ne tourne en {{ envOf(form.source)?.name }} : aucune machine active ni application livrée.</p>
          <div v-else class="table-scroll">
            <table data-testid="dup-items">
              <thead>
                <tr>
                  <th scope="col"><span class="sr-only">Reprendre</span></th><th scope="col">Élément</th><th scope="col">Type</th>
                  <th scope="col">Dans la source</th><th scope="col">Dans la cible</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="it in inventory.items" :key="it.id" :class="{ dropped: !it.eligible }" :data-testid="`dup-item-${it.id}`">
                  <td><input v-model="form.items" type="checkbox" :value="it.id" :disabled="!it.eligible" :aria-label="`Reprendre ${it.label}`" :data-testid="`dup-check-${it.id}`"></td>
                  <th scope="row">{{ it.label }}<div v-if="it.reason" class="small muted">{{ it.reason }}</div></th>
                  <td>{{ it.kind_label }}</td>
                  <td class="small">
                    <template v-if="it.kind === 'vm'"><NuxtLink :to="`/demandes/${it.source.change_id}`">{{ it.source.ref }}</NuxtLink></template>
                    <template v-else>Version {{ it.source.version }}<span v-if="it.source.hostname" class="mono"> · {{ it.source.hostname }}</span></template>
                  </td>
                  <td><span class="badge" :class="STATE_TONE[it.target_state]">{{ it.target_state_label }}</span><span v-if="it.target_version" class="small muted"> (v{{ it.target_version }})</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <StepCoach wizard="duplicate" step="elements" title="Éléments" :project="slug" :values="{}" class="step-coach-wide" :readonly="!data.can_edit" />
      </div>

      <div v-else class="question wide" data-testid="dup-step-verifier">
        <div v-if="preview" class="q-main">
          <div class="banner info">
            {{ preview.items.length }} élément(s) de {{ preview.source.name }} vers {{ preview.target.name }}.
            <template v-if="blockedCount"> {{ blockedCount }} bloqué(s) dans la cible : ils seront refusés avec leur motif.</template>
          </div>
          <div class="table-scroll">
            <table data-testid="dup-preview">
              <thead><tr><th scope="col">Élément</th><th scope="col">Dans la cible</th><th scope="col">Ce que la cible reçoit</th></tr></thead>
              <tbody>
                <tr v-for="it in preview.items" :key="it.id" :data-testid="`dup-preview-${it.id}`">
                  <th scope="row">{{ it.label }}<div class="small muted">{{ it.note }}</div></th>
                  <td>
                    <span class="badge" :class="it.outcome === 'blocked' ? 'warn' : it.outcome === 'incomplete' ? 'info' : 'ok'">
                      {{ it.outcome === 'blocked' ? 'Bloqué' : it.outcome === 'incomplete' ? 'À compléter' : 'Possible' }}
                    </span>
                    <ul v-if="it.blocked.length" class="small plain">
                      <li v-for="b in it.blocked" :key="b.code">{{ b.message }}</li>
                    </ul>
                    <div v-if="it.hostname" class="small mono">{{ it.hostname }}</div>
                  </td>
                  <td class="small">
                    <template v-if="it.rows?.length">
                      <div v-for="r in it.rows" :key="r.field">{{ r.label }} : <span class="muted">{{ r.before }}</span> → <strong>{{ r.after }}</strong></div>
                    </template>
                    <template v-else-if="it.kind === 'vm'">
                      <span class="muted">Entrées reprises :</span>
                      {{ (it.inputs || []).map((r: any) => `${r.label} : ${r.value}`).join(' · ') || 'aucune' }}
                    </template>
                    <span v-else class="muted">Même rendu que la source</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <label for="dup-reason" class="q-label">Motif <span class="small muted">(requis, visible de l’approbateur)</span></label>
          <input id="dup-reason" v-model="form.reason" type="text" maxlength="500" placeholder="Ex. : mise en recette de la version validée" data-testid="dup-reason">
        </div>
        <StepCoach
          wizard="duplicate" step="verifier" title="Vérifier et créer" :project="slug" :values="coachValues" :observed="observed"
          class="step-coach-wide" :readonly="!data.can_edit" @apply="applyCoach"
        />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button
          v-if="stepId !== 'verifier'" type="button" class="primary"
          :disabled="busy || !data.can_edit || !form.source || !form.target || (stepId === 'elements' && !form.items.length) || (targetProd && !form.confirm_production)"
          data-testid="dup-next" @click="next"
        >{{ stepId === 'environnements' ? 'Lire la source' : 'Voir ce que la cible recevra' }}</button>
        <button
          v-else type="button" class="primary" :disabled="busy || !preview || !form.reason.trim() || blockedCount === preview.items.length"
          data-testid="dup-create" @click="create"
        >Ouvrir les demandes</button>
      </div>
    </section>

    <section v-if="data?.history?.length" class="card" aria-labelledby="dup-hist-title" data-testid="dup-history">
      <h2 id="dup-hist-title">Duplications précédentes</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Date</th><th scope="col">De → vers</th><th scope="col">Motif</th><th scope="col">Résultat</th><th scope="col">Par</th></tr></thead>
          <tbody>
            <tr v-for="h in data.history" :key="h.id">
              <td>{{ dateTime(h.at) }}</td><td>{{ h.source }} → {{ h.target }}</td><td class="small">{{ h.reason }}</td>
              <td class="small">{{ h.results.filter((r: any) => r.outcome === 'created').length }} ouverte(s), {{ h.results.filter((r: any) => r.outcome !== 'created').length }} refusée(s)</td>
              <td>{{ h.by || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; padding: 0.85rem 0; border-top: 1px solid var(--border); }
.question.wide { grid-template-columns: minmax(0, 1fr); }
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-main { min-width: 0; overflow-x: auto; }
.checks { border: none; padding: 0; margin: 0.6rem 0 0; display: flex; flex-wrap: wrap; gap: 0.2rem 0.75rem; }
.check { display: inline-flex; align-items: center; gap: 0.35rem; }
.wizard-actions { margin-top: 1rem; display: flex; justify-content: space-between; }
td { overflow-wrap: anywhere; }
thead th { white-space: nowrap; }
@media (max-width: 760px) {
  .question { grid-template-columns: minmax(0, 1fr); }
}
.pair { display: flex; align-items: flex-end; gap: 0.75rem; flex-wrap: wrap; }
.pair select { min-width: 12rem; }
.arrow { font-size: 1.2em; padding-bottom: 0.4rem; color: var(--muted); }
.prod-confirm { margin-top: 0.75rem; }
tr.dropped > * { background: var(--surface-2); color: var(--muted); }
.plain { list-style: none; padding: 0; margin: 0.25rem 0 0; }
.table-scroll { overflow-x: auto; }
</style>
