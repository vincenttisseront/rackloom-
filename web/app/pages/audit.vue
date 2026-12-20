<script setup lang="ts">
// Journal d'audit (T14) : périmètre dit en clair, filtres projet / demande / personne / action / période,
// noms et libellés fonctionnels. Le serveur filtre par périmètre ; l'écran ne fait que lire.
const api = useApi()
const route = useRoute()
const router = useRouter()

const data = ref<any>(null)
const entries = ref<any[]>([])
const error = ref<string | null>(null)
const loading = ref(false)
const open = ref<Record<number, boolean>>({})

const KEYS = ['project', 'change', 'actor', 'action', 'family', 'since', 'until'] as const
type Key = typeof KEYS[number]
const form = reactive<Record<Key, string>>({ project: '', change: '', actor: '', action: '', family: '', since: '', until: '' })
// Le choix d'action combine une action précise ou une famille entière.
const actionChoice = ref('')

function fromRoute() {
  for (const k of KEYS) form[k] = typeof route.query[k] === 'string' ? String(route.query[k]) : ''
  actionChoice.value = form.action ? `a:${form.action}` : form.family ? `f:${form.family}` : ''
}

function query(before?: number | null): string {
  const q = new URLSearchParams()
  for (const k of KEYS) if (form[k]) q.set(k, form[k])
  if (before) q.set('before', String(before))
  q.set('limit', '100')
  return q.toString()
}

async function load(before?: number | null) {
  loading.value = true
  error.value = null
  try {
    const res = await api.get(`/audit?${query(before)}`)
    data.value = res
    entries.value = before ? [...entries.value, ...res.entries] : res.entries
  } catch (e) {
    error.value = errorText(e)
    if (!before) entries.value = []
  } finally {
    loading.value = false
  }
}

function apply() {
  form.action = actionChoice.value.startsWith('a:') ? actionChoice.value.slice(2) : ''
  form.family = actionChoice.value.startsWith('f:') ? actionChoice.value.slice(2) : ''
  const q: Record<string, string> = {}
  for (const k of KEYS) if (form[k].trim()) q[k] = form[k].trim()
  router.replace({ query: q })
}

function reset() {
  router.replace({ query: {} })
}

watch(() => route.query, () => { fromRoute(); open.value = {}; load() })
onMounted(() => { fromRoute(); load() })

const filtered = computed(() => Object.keys(data.value?.filters || {}).length > 0)
const summary = computed(() => {
  const f = data.value?.filters || {}
  const parts: string[] = []
  if (f.project) parts.push(`projet « ${f.project.name} »`)
  if (f.change) parts.push(`demande ${f.change.ref}${f.change.title ? ` « ${f.change.title} »` : ''}`)
  if (f.actor) parts.push(`personne : ${f.actor.name}`)
  if (f.action) parts.push(`action : ${f.action.label}`)
  if (f.family) parts.push(`famille : ${f.family.label}`)
  if (f.since) parts.push(`depuis le ${day(f.since)}`)
  if (f.until) parts.push(`jusqu'au ${day(f.until)}`)
  return parts.join(' · ')
})
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Journal d’audit</h1>
        <p class="small muted">Qui a fait quoi, quand, sur quel projet et quelle demande. Journal en ajout seul, chaîné par hachage ; aucun secret ni aucune saisie n’y figure.</p>
      </div>
      <span v-if="data" class="badge" :class="data.chain.ok ? 'ok' : 'bad'" data-testid="audit-chain">
        {{ data.chain.ok
          ? (data.chain.checked != null ? `Chaîne intègre (${data.chain.checked} entrées)` : 'Chaîne intègre')
          : `Chaîne rompue à l'entrée ${data.chain.first_bad_id}` }}
      </span>
    </div>

    <div v-if="data" class="banner info" data-testid="audit-scope">
      <strong>Périmètre :</strong> {{ data.scope.label }}
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="audit-error">{{ error }}</div>

    <section v-if="data" class="card">
      <form class="filters" data-testid="audit-filters" @submit.prevent="apply">
        <div class="field">
          <label for="af-project">Projet</label>
          <select id="af-project" v-model="form.project" data-testid="af-project">
            <option value="">Tout mon périmètre</option>
            <option v-for="p in data.options.projects" :key="p.id" :value="p.slug">{{ p.name }}</option>
          </select>
        </div>
        <div class="field">
          <label for="af-change">Demande</label>
          <input id="af-change" v-model="form.change" type="text" placeholder="CHG-0012" autocomplete="off" data-testid="af-change">
        </div>
        <div class="field">
          <label for="af-actor">Personne</label>
          <select id="af-actor" v-model="form.actor" data-testid="af-actor">
            <option value="">Toutes</option>
            <option v-for="p in data.options.people" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
        </div>
        <div class="field">
          <label for="af-action">Action</label>
          <select id="af-action" v-model="actionChoice" data-testid="af-action">
            <option value="">Toutes</option>
            <optgroup v-for="g in data.options.actions" :key="g.label" :label="g.label">
              <option :value="`f:${g.families.join(',')}`">{{ g.label }} : toutes</option>
              <option v-for="a in g.actions" :key="a.code" :value="`a:${a.code}`">{{ a.label }}</option>
            </optgroup>
          </select>
        </div>
        <div class="field">
          <label for="af-since">Du</label>
          <input id="af-since" v-model="form.since" type="date" data-testid="af-since">
        </div>
        <div class="field">
          <label for="af-until">Au</label>
          <input id="af-until" v-model="form.until" type="date" data-testid="af-until">
        </div>
        <div class="actions">
          <button type="submit" class="primary" data-testid="af-apply">Filtrer</button>
          <button v-if="filtered" type="button" data-testid="af-reset" @click="reset">Effacer les filtres</button>
        </div>
      </form>
      <p v-if="filtered" class="small muted" data-testid="audit-summary">Filtres appliqués : {{ summary }}</p>

      <p v-if="!entries.length" class="empty" data-testid="audit-empty">{{ data.empty_notice }}</p>
      <div v-else class="table-scroll">
        <table data-testid="audit-table">
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Personne</th>
              <th scope="col">Action</th>
              <th scope="col">Projet</th>
              <th scope="col">Demande</th>
              <th scope="col">Résultat</th>
              <th scope="col"><span class="sr-only">Détail</span></th>
            </tr>
          </thead>
          <tbody>
            <template v-for="e in entries" :key="e.id">
              <tr :data-testid="`audit-row-${e.id}`">
                <td class="small when">{{ dateTime(e.at) }}</td>
                <td class="small">
                  {{ e.actor.name }}
                  <div v-if="e.actor.type !== 'user'" class="muted">{{ e.actor.type_label }}</div>
                </td>
                <td>
                  <span data-testid="audit-action">{{ e.action_label }}</span>
                  <span v-if="e.ai" class="badge info ai">IA</span>
                  <SimBadge v-if="e.simulated" />
                  <div class="muted small">{{ e.family_label }}</div>
                </td>
                <td class="small">
                  <NuxtLink v-if="e.project" :to="`/projets/${e.project.slug}`">{{ e.project.name }}</NuxtLink>
                  <span v-else class="muted">Plateforme</span>
                </td>
                <td class="small">
                  <NuxtLink v-if="e.change" :to="`/demandes/${e.change.id}`">{{ e.change.ref }}</NuxtLink>
                  <div v-if="e.change?.title" class="muted">{{ e.change.title }}</div>
                  <span v-if="!e.change" class="muted">—</span>
                </td>
                <td class="small">{{ e.outcome_label }}</td>
                <td>
                  <button type="button" class="link" :aria-expanded="!!open[e.id]" :aria-controls="`audit-detail-${e.id}`" :data-testid="`audit-open-${e.id}`" @click="open[e.id] = !open[e.id]">
                    {{ open[e.id] ? 'Masquer' : 'Détail' }}
                  </button>
                </td>
              </tr>
              <tr v-if="open[e.id]" :id="`audit-detail-${e.id}`" class="detail">
                <td colspan="7">
                  <dl class="kv" :data-testid="`audit-detail-${e.id}`">
                    <template v-for="d in e.details" :key="`${d.key}-${d.value}`">
                      <dt>{{ d.label }}</dt><dd>{{ d.value }}</dd>
                    </template>
                    <dt>Code de l’action</dt><dd class="mono">{{ e.action }}</dd>
                    <dt>Entrée n°</dt><dd>{{ e.id }}</dd>
                    <dt v-if="e.request_id">Requête</dt><dd v-if="e.request_id" class="mono">{{ e.request_id }}</dd>
                    <dt>Empreinte</dt><dd class="mono hash">{{ e.hash }}</dd>
                  </dl>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div v-if="data.has_more" class="more">
        <button type="button" :disabled="loading" data-testid="audit-more" @click="load(data.next_before)">Entrées plus anciennes</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.when { white-space: nowrap; }
.filters { display: flex; flex-wrap: wrap; gap: 0.8rem 1.25rem; align-items: flex-end; margin-bottom: 0.6rem; }
.filters .field { margin: 0; min-width: 9rem; }
.filters .actions { display: flex; gap: 0.5rem; }
.ai { margin-left: 0.35rem; }
.detail td { background: var(--surface-2); }
.kv { display: grid; grid-template-columns: minmax(8rem, 14rem) minmax(0, 1fr); gap: 0.3rem 1rem; margin: 0; font-size: 0.72rem; }
.kv dt { color: var(--muted); }
.kv dd { margin: 0; overflow-wrap: anywhere; }
.hash { font-size: 0.65rem; }
.more { margin-top: 0.8rem; }
.empty { margin: 1rem 0; }
</style>
