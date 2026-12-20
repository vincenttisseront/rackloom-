<script setup lang="ts">
// Retour arrière en un clic (ADR-0023, vague 3, évolution 9). Un clic prépare une demande ordinaire de
// retour à l'état précédent (livraison N-1 d'une application, besoin précédent d'une machine) ; elle suit le
// dépôt, le plan et l'approbation habituels. Rien ne revient en arrière tout seul, rien n'est supprimé.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))

const data = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const step = ref(0)
const preview = ref<any | null>(null)
const result = ref<any | null>(null)
const form = reactive<{ item: string; reason: string }>({ item: '', reason: '' })
const steps = [
  { id: 'element', title: 'Élément' },
  { id: 'verifier', title: 'Vérifier et préparer' },
]
const stepId = computed(() => steps[step.value]!.id)
const eligible = computed(() => (data.value?.items || []).filter((i: any) => i.eligible))
const others = computed(() => (data.value?.items || []).filter((i: any) => !i.eligible))
const chosen = computed(() => (data.value?.items || []).find((i: any) => i.id === form.item) || null)
const STATE: Record<string, string> = {
  draft: 'à soumettre', plan_ready: 'à approuver', approved: 'approuvée', succeeded: 'réussie', rejected: 'refusée',
  cancelled: 'annulée', executing: 'en cours', planning: 'plan en cours', validated: 'validée',
}

async function load() {
  data.value = await api.get(`/projects/${slug.value}/rollback`)
}
const draft = useDraft({
  wizard: 'rollback',
  project: () => slug.value,
  step,
  snapshot: () => ({ item: form.item, reason: form.reason }),
  restore: (d) => {
    Object.assign(form, { item: d.item || '', reason: d.reason || '' })
    step.value = 0
    if (d.item) notice.value = 'Brouillon repris : choisissez de nouveau l’élément pour relire ce qui changerait.'
  },
  title: () => chosen.value ? `Retour : ${chosen.value.label}` : 'Retour arrière',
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

async function pick(item: any) {
  busy.value = true
  error.value = null
  try {
    form.item = item.id
    preview.value = await api.post(`/projects/${slug.value}/rollback/preview`, { item: item.id })
    if (!form.reason.trim()) {
      form.reason = `Retour à ${item.target} de ${item.label} en ${item.environment_name}`
    }
    step.value = 1
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
async function prepare() {
  busy.value = true
  error.value = null
  try {
    result.value = await api.post(`/projects/${slug.value}/rollback`, {
      item: form.item, reason: form.reason.trim(), digest: preview.value.digest,
    })
    await draft.clear()
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
function restart() {
  result.value = null
  preview.value = null
  form.item = ''
  form.reason = ''
  step.value = 0
}
const coachValues = computed(() => (form.reason ? { reason: form.reason } : {}))
function applyCoach(field: string, value: any) {
  if (field === 'reason') form.reason = value
}
const observed = computed(() => (preview.value?.blocked || []).map((b: any) => b.code) as string[])
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Retour arrière
        </div>
        <h1>Retour arrière</h1>
        <p class="small muted">
          Un clic prépare la demande de retour à l’état précédent. Elle suit ensuite le dépôt, le plan et
          l’approbation habituels : rien ne revient en arrière tout seul et aucune machine n’est supprimée.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="rb-error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status">{{ notice }}</div>
    <DraftBanner :draft="draft" :steps="steps" />

    <section v-if="result" class="card" aria-labelledby="rb-done-title" data-testid="rb-result">
      <h2 id="rb-done-title">Demande de retour {{ result.change_ref }} préparée</h2>
      <p>
        Elle est {{ STATE[result.state] || result.state }}. Ouvrez-la pour la soumettre : l’approbation se fait
        comme pour toute demande, par un approbateur{{ chosen?.is_production ? ' distinct (production)' : '' }}.
      </p>
      <div class="actions">
        <NuxtLink class="button primary" :to="`/demandes/${result.change_id}`" data-testid="rb-open-change">Ouvrir la demande</NuxtLink>
        <button type="button" data-testid="rb-restart" @click="restart">Préparer un autre retour</button>
      </div>
    </section>

    <section v-else-if="data" class="card" aria-labelledby="rb-wiz-title" data-testid="rb-wizard">
      <h2 id="rb-wiz-title">Assistant de retour arrière</h2>
      <p v-if="!data.can_edit" class="banner info">Lecture seule : les opérateurs du projet préparent un retour arrière.</p>
      <WizardSteps :steps="steps" :current="step" label="Étapes du retour arrière" @go="i => { if (i < step) step = i }" />

      <div v-if="stepId === 'element'" class="question wide" data-testid="rb-step-element">
        <div class="q-main">
          <p v-if="!data.items.length" class="empty">Rien n’est en service dans ce projet : aucune application livrée ni machine active.</p>
          <div v-else class="table-scroll">
            <table data-testid="rb-items">
              <thead>
                <tr>
                  <th scope="col">Élément</th><th scope="col">Environnement</th><th scope="col">En place</th>
                  <th scope="col">Retour vers</th><th scope="col"><span class="sr-only">Action</span></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="it in [...eligible, ...others]" :key="it.id" :class="{ dropped: !it.eligible }" :data-testid="`rb-item-${it.id}`">
                  <th scope="row">{{ it.label }}<div class="small muted">{{ it.kind_label }}<template v-if="it.reason"> · {{ it.reason }}</template></div></th>
                  <td>{{ it.environment_name }}<span v-if="it.is_production" class="badge warn prod-badge">Production</span></td>
                  <td class="small">{{ it.current || '—' }} <SimBadge v-if="it.current_simulated" title="Point de départ simulé : cet état vient d'une exécution simulée" /></td>
                  <td class="small">{{ it.target || '—' }} <SimBadge v-if="it.target_simulated" title="Cet état vient d'une exécution simulée" /></td>
                  <td>
                    <button
                      v-if="it.eligible" type="button" :class="{ primary: form.item !== it.id }"
                      :disabled="busy || !data.can_edit" :data-testid="`rb-pick-${it.id}`" @click="pick(it)"
                    >Revenir à {{ it.target }}</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <h3>Documents du projet</h3>
          <p class="small muted">Chaque document garde son historique : « Revenir à cette version » publie une nouvelle version, comparée à l’instantané.</p>
          <ul class="docs" data-testid="rb-documents">
            <li v-for="d in data.documents" :key="d.id">
              <NuxtLink v-if="d.available" :to="`/projets/${slug}/${d.page}`">{{ d.label }}</NuxtLink>
              <span v-else>{{ d.label }}</span>
              <span class="small muted"> · {{ d.versions }} version(s){{ d.available ? '' : ' : rien à reprendre' }}</span>
            </li>
          </ul>
        </div>
        <StepCoach wizard="rollback" step="element" title="Élément" :project="slug" :values="{}" class="step-coach-wide" :readonly="!data.can_edit" />
      </div>

      <div v-else class="question wide" data-testid="rb-step-verifier">
        <div v-if="preview" class="q-main">
          <div class="banner" :class="preview.outcome === 'ready' ? 'info' : 'bad'" data-testid="rb-preview-outcome">
            <template v-if="preview.outcome === 'ready'">{{ preview.label }} en {{ preview.environment_name }} : {{ preview.current }} → {{ preview.target }}. {{ preview.note }}</template>
            <template v-else>Ce retour est bloqué : {{ preview.blocked.map((b: any) => b.message).join(' ; ') }}</template>
          </div>
          <p v-if="preview.simulated_note" class="banner warn small" role="status" data-testid="rb-simulated-start">{{ preview.simulated_note }}</p>
          <h3>Ce qui changerait</h3>
          <CompareTable :rows="preview.rows" testid="rb-compare" />
          <label for="rb-reason" class="q-label">Motif <span class="small muted">(requis, visible de l’approbateur)</span></label>
          <input id="rb-reason" v-model="form.reason" type="text" maxlength="500" data-testid="rb-reason">
        </div>
        <StepCoach
          wizard="rollback" step="verifier" title="Vérifier et préparer" :project="slug" :values="coachValues" :observed="observed"
          class="step-coach-wide" :readonly="!data.can_edit" @apply="applyCoach"
        />
      </div>

      <div class="actions wizard-actions">
        <DraftStatus :draft="draft" />
        <button type="button" :disabled="step === 0 || busy" @click="step -= 1">Précédent</button>
        <button
          v-if="stepId === 'verifier'" type="button" class="primary"
          :disabled="busy || !preview || preview.outcome !== 'ready' || !form.reason.trim() || !data.can_edit"
          data-testid="rb-prepare" @click="prepare"
        >Préparer la demande de retour</button>
      </div>
    </section>

    <section v-if="data?.history?.length" class="card" aria-labelledby="rb-hist-title" data-testid="rb-history">
      <h2 id="rb-hist-title">Retours arrière préparés</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Date</th><th scope="col">Élément</th><th scope="col">De → vers</th><th scope="col">Motif</th><th scope="col">Demande</th><th scope="col">Par</th></tr></thead>
          <tbody>
            <tr v-for="h in data.history" :key="h.id">
              <td>{{ dateTime(h.at) }}</td><td>{{ h.subject }} <span class="small muted">({{ h.environment }})</span></td>
              <td class="small">{{ h.from }} → {{ h.to }}</td><td class="small">{{ h.reason }}</td>
              <td><NuxtLink :to="`/demandes/${h.change_id}`">{{ h.change_ref }}</NuxtLink> <span class="small muted">{{ h.change_simulated ? 'terminée en simulation' : STATE[h.change_state] || h.change_state }}</span></td>
              <td>{{ h.by || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.question { padding: 0.85rem 0; border-top: 1px solid var(--border); }
.q-main { min-width: 0; overflow-x: auto; }
td { overflow-wrap: anywhere; }
thead th { white-space: nowrap; }
tr.dropped > * { background: var(--surface-2); color: var(--muted); }
.docs { list-style: none; padding: 0; margin: 0.25rem 0 0; display: grid; gap: 0.25rem; }
.badge.warn { margin-left: 0.35rem; }
</style>
