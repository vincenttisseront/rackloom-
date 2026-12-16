<script setup lang="ts">
// Administration › Inventaire : ce que la dernière collecte réussie a vu dans le vCenter, en lecture seule.
// Noms, systèmes et adresses sont des données observées non fiables (invariant 14) : affichées en texte, jamais en HTML.
const api = useApi()
const route = useRoute()
const router = useRouter()
const data = ref<any | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    data.value = await api.get('/admin/inventory')
  } catch (e) {
    error.value = errorText(e)
  }
})

const TAB_IDS = ['apercu', 'machines', 'calcul', 'stockage', 'reseaux', 'modeles']
const tab = ref(TAB_IDS.includes(String(route.query.onglet)) ? String(route.query.onglet) : 'apercu')
watch(tab, (id) => {
  router.replace({ query: { ...route.query, onglet: id === 'apercu' ? undefined : id } })
})
const tabs = computed(() => {
  const c = data.value?.counts || {}
  return [
    { id: 'apercu', label: 'Vue d’ensemble' },
    { id: 'machines', label: 'Machines', count: c.vm ?? 0 },
    { id: 'calcul', label: 'Clusters et hôtes', count: (c.cluster ?? 0) + (c.host ?? 0) },
    { id: 'stockage', label: 'Stockage', count: c.datastore ?? 0, tone: hotDatastores.value ? 'warn' : null },
    { id: 'reseaux', label: 'Réseaux', count: c.network ?? 0 },
    { id: 'modeles', label: 'Modèles et dossiers', count: (c.image ?? 0) + (c.folder ?? 0) },
  ]
})

const POWER: Record<string, [string, string]> = {
  poweredOn: ['Allumée', 'ok'], poweredOff: ['Éteinte', 'off'], suspended: ['Suspendue', 'warn'], other: ['Inconnu', 'off'],
}
const s = computed(() => data.value?.summary)
const powerSegments = computed(() => {
  const p = s.value?.power || {}
  return [
    { key: 'on', label: 'Allumées', count: p.poweredOn || 0, tone: 'ok' },
    { key: 'off', label: 'Éteintes', count: p.poweredOff || 0, tone: 'dim' },
    { key: 'susp', label: 'Suspendues', count: p.suspended || 0, tone: 'warn' },
    { key: 'other', label: 'État inconnu', count: p.other || 0, tone: 'neutral' },
  ].filter(x => x.count || x.key !== 'other')
})
const managedSegments = computed(() => [
  { key: 'managed', label: 'Gérées par Rackloom', count: s.value?.managed || 0, tone: 'info' },
  { key: 'unmanaged', label: 'Non gérées', count: s.value?.unmanaged || 0, tone: 'dim' },
])
const topSystems = computed(() => (s.value?.systems || []).slice(0, 6))
const systemsMax = computed(() => Math.max(1, ...topSystems.value.map((x: any) => x.count)))
const hotDatastores = computed(() => (data.value?.datastores || []).filter((d: any) => (d.used_pct ?? 0) >= 85).length)

function tone(pct: number | null | undefined) { return pct == null ? '' : pct >= 90 ? 'bad' : pct >= 75 ? 'warn' : '' }
function gb(n: number | null | undefined) { return n == null ? '—' : n >= 1024 ? `${(n / 1024).toFixed(1).replace('.', ',')} Tio` : `${n} Gio` }
function mb(n: number | null | undefined) { return n == null ? '—' : n >= 1024 ? `${Math.round(n / 1024)} Gio` : `${n} Mio` }
function ghz(n: number | null | undefined) { return n == null ? '—' : `${(n / 1000).toFixed(1).replace('.', ',')} GHz` }
function ago(seconds: number) {
  if (seconds < 90) return 'il y a moins de 2 minutes'
  if (seconds < 3600) return `il y a ${Math.round(seconds / 60)} min`
  if (seconds < 86400) return `il y a ${Math.round(seconds / 3600)} h`
  return `il y a ${Math.round(seconds / 86400)} j`
}

// Collectes récentes : nombre d'éléments vus, échecs en rouge.
const history = computed(() => data.value?.history || [])
const histMax = computed(() => Math.max(1, ...history.value.map((h: any) => h.item_count || 0)))

// Machines : recherche, filtres, tri.
const q = ref('')
const powerFilter = ref<'all' | 'poweredOn' | 'poweredOff'>('all')
const managedFilter = ref<'all' | 'managed' | 'unmanaged'>('all')
const sort = ref<'name' | 'vcpu' | 'memory'>('name')
const vms = computed(() => {
  const needle = q.value.trim().toLowerCase()
  let list = (data.value?.vms || []).filter((v: any) => {
    if (powerFilter.value !== 'all' && v.power !== powerFilter.value) return false
    if (managedFilter.value === 'managed' && !v.managed) return false
    if (managedFilter.value === 'unmanaged' && v.managed) return false
    if (!needle) return true
    return [v.name, v.guest_os, v.guest_ip, v.guest_hostname, v.cluster, v.folder, v.managed?.project]
      .some(x => x && String(x).toLowerCase().includes(needle))
  })
  if (sort.value === 'vcpu') list = [...list].sort((a: any, b: any) => (b.vcpu || 0) - (a.vcpu || 0))
  if (sort.value === 'memory') list = [...list].sort((a: any, b: any) => (b.memory_mb || 0) - (a.memory_mb || 0))
  return list
})
const PAGE = 100
const shown = ref(PAGE)
watch([q, powerFilter, managedFilter, sort], () => { shown.value = PAGE })

function hostsOf() { return data.value?.hosts || [] }
const HOST_STATE: Record<string, [string, string]> = {
  CONNECTED: ['Connecté', 'ok'], DISCONNECTED: ['Déconnecté', 'bad'], NOT_RESPONDING: ['Ne répond pas', 'bad'],
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Inventaire</h1>
        <p class="small muted">
          Ce que la dernière collecte a vu dans le vCenter, en lecture seule : capacité, stockage, réseaux et machines.
        </p>
      </div>
      <div class="head-links">
        <NuxtLink to="/admin/vcenter#inventaire" data-testid="inv-open-vcenter">Collecte et réglages</NuxtLink>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>

    <section v-if="data && !data.available" class="card empty-state" data-testid="inv-empty">
      <h2>Aucun inventaire collecté</h2>
      <p class="muted">Renseignez le vCenter puis lancez la première collecte : clusters, datastores, réseaux et machines apparaîtront ici.</p>
      <NuxtLink to="/admin/vcenter" class="button primary">Configurer le vCenter</NuxtLink>
    </section>

    <template v-else-if="data">
      <div class="freshness" data-testid="inv-freshness" :class="{ stale: data.snapshot.stale }">
        <span class="pulse" aria-hidden="true" />
        <span>
          Collecte du {{ dateTime(data.snapshot.observed_at) }}, {{ ago(data.snapshot.age_seconds) }} :
          <strong>{{ data.snapshot.item_count }}</strong> éléments.
        </span>
        <span v-if="data.snapshot.stale" class="badge warn">données anciennes</span>
        <SimBadge v-if="data.connector.simulated" title="Inventaire simulé (fixtures de démonstration)" />
        <span class="muted small src">Source : {{ data.connector.slug }}</span>
      </div>

      <dl class="kinds" data-testid="inv-counts">
        <div><dt>Machines</dt><dd>{{ data.counts.vm ?? 0 }}</dd><dd class="sub">{{ s.power.poweredOn }} allumée(s)</dd></div>
        <div><dt>Clusters</dt><dd>{{ data.counts.cluster ?? 0 }}</dd><dd class="sub">{{ data.counts.host ?? 0 }} hôte(s)</dd></div>
        <div><dt>Datastores</dt><dd>{{ data.counts.datastore ?? 0 }}</dd><dd class="sub" :class="{ warn: hotDatastores }">{{ hotDatastores }} rempli(s) à 85 % et plus</dd></div>
        <div><dt>Réseaux</dt><dd>{{ data.counts.network ?? 0 }}</dd><dd class="sub">{{ data.counts.datacenter ?? 0 }} datacenter(s)</dd></div>
        <div><dt>vCPU allumés</dt><dd>{{ s.running.vcpu }}</dd><dd class="sub">{{ mb(s.running.memory_mb) }} de mémoire</dd></div>
      </dl>

      <PageTabs v-model="tab" :tabs="tabs" label="Sections de l’inventaire" />

      <!-- Vue d'ensemble -->
      <div v-if="tab === 'apercu'" id="panel-apercu" role="tabpanel" aria-labelledby="tab-apercu" class="overview">
        <section class="card span-2" aria-labelledby="ov-cap">
          <h2 id="ov-cap">Capacité des clusters</h2>
          <p v-if="!data.clusters.length" class="muted">Aucun cluster collecté.</p>
          <ul class="cluster-list">
            <li v-for="c in data.clusters" :key="c.stable_id">
              <div class="c-name">
                <strong>{{ c.name }}</strong>
                <span class="muted small">{{ c.vm_count }} machine(s)</span>
              </div>
              <div class="c-meter">
                <span class="m-l">Processeur</span>
                <div class="meter" :class="tone(c.cpu.used_pct)" role="img" :aria-label="c.cpu.used_pct == null ? 'Processeur : mesure absente' : `Processeur utilisé à ${c.cpu.used_pct} %`"><span :style="{ width: `${c.cpu.used_pct ?? 0}%` }" /></div>
                <span class="m-v">{{ c.cpu.used_pct == null ? 'non mesuré' : `${c.cpu.used_pct} %` }}</span>
              </div>
              <div class="c-meter">
                <span class="m-l">Mémoire</span>
                <div class="meter" :class="tone(c.memory.used_pct)" role="img" :aria-label="c.memory.used_pct == null ? 'Mémoire : mesure absente' : `Mémoire utilisée à ${c.memory.used_pct} %`"><span :style="{ width: `${c.memory.used_pct ?? 0}%` }" /></div>
                <span class="m-v">{{ c.memory.used_pct == null ? 'non mesuré' : `${c.memory.used_pct} %` }}</span>
              </div>
            </li>
          </ul>
        </section>

        <section class="card" aria-labelledby="ov-vm">
          <h2 id="ov-vm">Machines</h2>
          <StackBar :segments="powerSegments" label="Machines par état" />
          <h3>Gestion</h3>
          <StackBar :segments="managedSegments" label="Machines gérées" />
          <p v-if="s.with_containers" class="small muted">{{ s.with_containers }} machine(s) portent des conteneurs découverts.</p>
        </section>

        <section class="card span-2" aria-labelledby="ov-ds">
          <h2 id="ov-ds">Stockage le plus rempli</h2>
          <p v-if="!data.datastores.length" class="muted">Aucun datastore collecté.</p>
          <ul class="ds-list">
            <li v-for="d in data.datastores.slice(0, 5)" :key="d.stable_id">
              <span class="ds-name">{{ d.name }}</span>
              <div class="meter" :class="tone(d.used_pct)" role="img" :aria-label="d.used_pct == null ? `${d.name} : mesure absente` : `${d.name} rempli à ${d.used_pct} %`"><span :style="{ width: `${d.used_pct ?? 0}%` }" /></div>
              <span class="ds-v">{{ d.used_pct == null ? '—' : `${d.used_pct} %` }}<small>{{ gb(d.free_gb) }} libres</small></span>
            </li>
          </ul>
        </section>

        <section class="card" aria-labelledby="ov-os">
          <h2 id="ov-os">Systèmes</h2>
          <ul class="os-list">
            <li v-for="o in topSystems" :key="o.label">
              <span class="os-l">{{ o.label }}</span>
              <span class="os-bar" aria-hidden="true"><span :style="{ width: `${(o.count * 100) / systemsMax}%` }" /></span>
              <strong>{{ o.count }}</strong>
            </li>
          </ul>
          <p v-if="!topSystems.length" class="muted">Aucune machine.</p>
        </section>

        <section class="card span-3" aria-labelledby="ov-hist">
          <h2 id="ov-hist">Collectes récentes</h2>
          <div class="hist" role="img" :aria-label="`${history.length} dernières collectes, ${history.filter((h: any) => h.status === 'error').length} en échec`" data-testid="inv-history">
            <span
              v-for="(h, i) in history" :key="i" :class="h.status === 'error' ? 'err' : 'ok'"
              :style="{ height: h.status === 'error' ? '100%' : `${Math.max(8, ((h.item_count || 0) * 100) / histMax)}%` }"
              :title="`${dateTime(h.observed_at)} : ${h.status === 'error' ? 'échec' : `${h.item_count} éléments`}`"
            />
          </div>
          <p class="small muted">Chaque barre est une collecte (la plus récente à droite) ; en rouge, une collecte en échec.</p>
        </section>
      </div>

      <!-- Machines -->
      <section v-if="tab === 'machines'" id="panel-machines" role="tabpanel" aria-labelledby="tab-machines" class="card">
        <div class="filters">
          <div class="field search">
            <label for="inv-q">Rechercher</label>
            <input id="inv-q" v-model="q" type="search" placeholder="Nom, système, adresse, cluster, projet" data-testid="inv-search">
          </div>
          <fieldset class="seg">
            <legend>État</legend>
            <label v-for="[v, l] in [['all', 'Toutes'], ['poweredOn', 'Allumées'], ['poweredOff', 'Éteintes']]" :key="v" :class="{ on: powerFilter === v }">
              <input v-model="powerFilter" type="radio" name="inv-power" :value="v" :data-testid="`inv-power-${v}`">{{ l }}
            </label>
          </fieldset>
          <fieldset class="seg">
            <legend>Gestion</legend>
            <label v-for="[v, l] in [['all', 'Toutes'], ['managed', 'Gérées'], ['unmanaged', 'Non gérées']]" :key="v" :class="{ on: managedFilter === v }">
              <input v-model="managedFilter" type="radio" name="inv-managed" :value="v" :data-testid="`inv-managed-${v}`">{{ l }}
            </label>
          </fieldset>
          <div class="field sort">
            <label for="inv-sort">Trier par</label>
            <select id="inv-sort" v-model="sort">
              <option value="name">Nom</option>
              <option value="vcpu">vCPU</option>
              <option value="memory">Mémoire</option>
            </select>
          </div>
        </div>
        <p class="small muted" role="status" data-testid="inv-vm-count">{{ vms.length }} machine(s) sur {{ data.vms.length }}.</p>
        <div v-if="vms.length" class="table-scroll">
          <table class="vm-table" data-testid="inv-vms">
            <thead>
              <tr>
                <th scope="col">Machine</th>
                <th scope="col">Système</th>
                <th scope="col" class="r">vCPU</th>
                <th scope="col" class="r">Mémoire</th>
                <th scope="col" class="r">Disque</th>
                <th scope="col">Adresse</th>
                <th scope="col">Emplacement</th>
                <th scope="col">Gestion</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="v in vms.slice(0, shown)" :key="v.stable_id" :data-testid="`inv-vm-${v.stable_id}`">
                <th scope="row">
                  <span class="vm-name"><span class="state" :class="POWER[v.power]?.[1]" :title="POWER[v.power]?.[0]" aria-hidden="true" />{{ v.name }}</span>
                  <span class="muted small">{{ POWER[v.power]?.[0] }}<template v-if="v.guest_hostname">, {{ v.guest_hostname }}</template></span>
                </th>
                <td>{{ v.guest_os || '—' }}</td>
                <td class="r num">{{ v.vcpu ?? '—' }}</td>
                <td class="r num">{{ mb(v.memory_mb) }}</td>
                <td class="r num">{{ v.disk_gb == null ? '—' : gb(v.disk_gb) }}</td>
                <td><code v-if="v.guest_ip">{{ v.guest_ip }}</code><span v-else class="muted">—</span></td>
                <td>
                  <span v-if="v.cluster">{{ v.cluster }}</span>
                  <span v-if="v.folder" class="muted small block">{{ v.folder }}</span>
                  <span v-if="!v.cluster && !v.folder" class="muted">—</span>
                </td>
                <td><div class="mgmt">
                  <NuxtLink v-if="v.managed" :to="`/projets/${v.managed.slug}`" class="badge info">{{ v.managed.project }}</NuxtLink>
                  <span v-else-if="v.external_owner" class="badge warn" :title="v.external_owner">Autre outil</span>
                  <span v-else class="badge neutral">Non gérée</span>
                  <span v-if="v.workloads?.count" class="badge ok">{{ v.workloads.count }} conteneur(s)</span>
                </div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="empty">Aucune machine ne correspond à ces filtres.</p>
        <button v-if="vms.length > shown" type="button" class="more" @click="shown += PAGE">Afficher {{ Math.min(PAGE, vms.length - shown) }} de plus</button>
      </section>

      <!-- Clusters et hôtes -->
      <div v-if="tab === 'calcul'" id="panel-calcul" role="tabpanel" aria-labelledby="tab-calcul">
        <div class="env-grid">
          <article v-for="c in data.clusters" :key="c.stable_id" class="env-tile" :class="tone(Math.max(c.cpu.used_pct ?? 0, c.memory.used_pct ?? 0))">
            <header>
              <h3>{{ c.name }}</h3>
              <span v-if="c.ha_enabled" class="badge ok">HA</span>
              <span v-if="c.drs_enabled" class="badge ok">DRS</span>
            </header>
            <div class="c-meter">
              <span class="m-l">Processeur</span>
              <div class="meter" :class="tone(c.cpu.used_pct)" role="img" :aria-label="`Processeur de ${c.name} : ${c.cpu.used_pct ?? '—'} %`"><span :style="{ width: `${c.cpu.used_pct ?? 0}%` }" /></div>
              <span class="m-v">{{ c.cpu.used_pct == null ? '—' : `${c.cpu.used_pct} %` }}</span>
            </div>
            <div class="c-meter">
              <span class="m-l">Mémoire</span>
              <div class="meter" :class="tone(c.memory.used_pct)" role="img" :aria-label="`Mémoire de ${c.name} : ${c.memory.used_pct ?? '—'} %`"><span :style="{ width: `${c.memory.used_pct ?? 0}%` }" /></div>
              <span class="m-v">{{ c.memory.used_pct == null ? '—' : `${c.memory.used_pct} %` }}</span>
            </div>
            <dl class="tile-kv">
              <dt>Processeur libre</dt><dd>{{ ghz(c.cpu.free_mhz) }} sur {{ ghz(c.cpu.total_mhz) }}</dd>
              <dt>Mémoire libre</dt><dd>{{ mb(c.memory.free_mb) }} sur {{ mb(c.memory.total_mb) }}</dd>
              <dt>Machines</dt><dd>{{ c.vm_count }}</dd>
              <template v-if="c.granted_to.length"><dt>Octroyé à</dt><dd>{{ c.granted_to.join(', ') }}</dd></template>
            </dl>
            <footer v-if="Object.keys(c.tags).length">
              <span v-for="(v, k) in c.tags" :key="k" class="badge neutral">{{ k }} : {{ v }}</span>
            </footer>
          </article>
        </div>
        <p v-if="!data.clusters.length" class="empty">Aucun cluster collecté.</p>
        <section class="card hosts" aria-labelledby="hosts-title">
          <h2 id="hosts-title">Hôtes ESXi</h2>
          <div v-if="hostsOf().length" class="table-scroll">
            <table>
              <thead><tr><th scope="col">Hôte</th><th scope="col">Connexion</th><th scope="col">Alimentation</th></tr></thead>
              <tbody>
                <tr v-for="h in hostsOf()" :key="h.stable_id">
                  <th scope="row">{{ h.name }}</th>
                  <td><span class="badge" :class="HOST_STATE[h.connection_state]?.[1] || 'neutral'">{{ HOST_STATE[h.connection_state]?.[0] || h.connection_state || '—' }}</span></td>
                  <td>{{ h.power_state === 'POWERED_ON' ? 'Allumé' : h.power_state === 'POWERED_OFF' ? 'Éteint' : (h.power_state || '—') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="empty">Aucun hôte dans cette collecte (l’inventaire simulé n’en décrit pas).</p>
        </section>
      </div>

      <!-- Stockage -->
      <section v-if="tab === 'stockage'" id="panel-stockage" role="tabpanel" aria-labelledby="tab-stockage" class="card">
        <ul v-if="data.datastores.length" class="ds-list full" data-testid="inv-datastores">
          <li v-for="d in data.datastores" :key="d.stable_id">
            <div class="ds-name">
              <strong>{{ d.name }}</strong>
              <span class="muted small">{{ [d.type, ...Object.entries(d.tags).map(([k, v]) => `${k} ${v}`)].filter(Boolean).join(', ') || '—' }}</span>
            </div>
            <div class="meter" :class="tone(d.used_pct)" role="img" :aria-label="d.used_pct == null ? `${d.name} : mesure absente` : `${d.name} rempli à ${d.used_pct} %`"><span :style="{ width: `${d.used_pct ?? 0}%` }" /></div>
            <span class="ds-v">{{ d.used_pct == null ? '—' : `${d.used_pct} %` }}<small>{{ gb(d.free_gb) }} libres sur {{ gb(d.capacity_gb) }}</small></span>
            <span class="ds-g small muted">{{ d.granted_to.length ? d.granted_to.join(', ') : 'Non octroyé' }}</span>
          </li>
        </ul>
        <p v-else class="empty">Aucun datastore collecté.</p>
      </section>

      <!-- Réseaux -->
      <section v-if="tab === 'reseaux'" id="panel-reseaux" role="tabpanel" aria-labelledby="tab-reseaux" class="card">
        <div v-if="data.networks.length" class="table-scroll">
          <table data-testid="inv-networks">
            <thead><tr><th scope="col">Réseau</th><th scope="col">VLAN</th><th scope="col">Rôle</th><th scope="col">Type</th><th scope="col">Octroyé à</th></tr></thead>
            <tbody>
              <tr v-for="n in data.networks" :key="n.stable_id">
                <th scope="row">{{ n.name }}</th>
                <td class="num">{{ n.vlan ?? '—' }}</td>
                <td><span v-if="n.role" class="badge" :class="n.role === 'quarantine' ? 'warn' : 'neutral'">{{ n.role === 'quarantine' ? 'Quarantaine' : n.role === 'app' ? 'Applicatif' : n.role }}</span><span v-else class="muted">—</span></td>
                <td>{{ n.type || '—' }}</td>
                <td><span v-if="n.granted_to.length">{{ n.granted_to.join(', ') }}</span><span v-else class="muted">Non octroyé</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="empty">Aucun réseau collecté.</p>
      </section>

      <!-- Modèles et dossiers -->
      <div v-if="tab === 'modeles'" id="panel-modeles" role="tabpanel" aria-labelledby="tab-modeles" class="grid-2">
        <section class="card" aria-labelledby="img-title">
          <h2 id="img-title">Modèles de machine</h2>
          <ul v-if="data.images.length" class="plain">
            <li v-for="i in data.images" :key="i.stable_id">
              <strong>{{ i.name }}</strong>
              <span class="muted small">{{ i.guest_os || i.os || '—' }}</span>
              <span v-if="i.granted_to.length" class="small">{{ i.granted_to.join(', ') }}</span>
            </li>
          </ul>
          <p v-else class="empty">Aucun modèle collecté.</p>
        </section>
        <section class="card" aria-labelledby="fold-title">
          <h2 id="fold-title">Dossiers de machines</h2>
          <ul v-if="data.folders.length" class="plain">
            <li v-for="f in data.folders" :key="f.stable_id">
              <strong>{{ f.name }}</strong>
              <span class="muted small">{{ data.vms.filter((v: any) => v.parent === f.stable_id).length }} machine(s)</span>
              <span v-if="f.granted_to.length" class="small">{{ f.granted_to.join(', ') }}</span>
            </li>
          </ul>
          <p v-else class="empty">Aucun dossier collecté.</p>
        </section>
      </div>

      <p class="small muted note">{{ data.note }} Niveau de preuve : testé localement.</p>
    </template>
    <p v-else-if="!error" class="muted">Chargement…</p>
  </div>
</template>

<style scoped>
.head-links { display: flex; gap: 1rem; }
.freshness { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; font-size: 0.72rem; margin: 0 0 1rem; }
.freshness .src { margin-left: auto; }
.pulse { width: 0.5rem; height: 0.5rem; border-radius: 999px; background: var(--ok); box-shadow: 0 0 0 3px var(--ok-soft); flex: none; }
.freshness.stale .pulse { background: var(--warn); box-shadow: 0 0 0 3px var(--warn-soft); }

.kinds { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0; margin: 0 0 1.25rem; border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--surface); overflow: hidden; }
.kinds div { padding: 0.9rem 1.1rem; border-left: 1px solid var(--border); display: flex; flex-direction: column; gap: 0.1rem; min-width: 0; }
.kinds div:first-child { border-left: none; }
.kinds dt { font-size: 0.66rem; color: var(--muted); order: 1; }
.kinds dd:not(.sub) { font-size: 1.45rem; font-weight: 600; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; order: 2; }
.kinds dd { margin: 0; }
.kinds .sub { font-size: 0.64rem; color: var(--faint); order: 3; }
.kinds .sub.warn { color: var(--warn); }

.overview { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; }
.overview .card { margin: 0; min-width: 0; }
.span-2 { grid-column: span 2; }
.span-3 { grid-column: 1 / -1; }

.cluster-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.cluster-list li { display: grid; grid-template-columns: minmax(7rem, 1fr) minmax(0, 1.4fr) minmax(0, 1.4fr); gap: 1rem; align-items: center; padding: 0.65rem 0; border-top: 1px solid var(--border); }
.cluster-list li:first-child { border-top: none; padding-top: 0; }
.c-name { display: flex; flex-direction: column; min-width: 0; overflow-wrap: anywhere; }
.c-meter { display: grid; grid-template-columns: 4.6rem minmax(0, 1fr) 3.4rem; gap: 0.5rem; align-items: center; font-size: 0.68rem; }
.m-l { color: var(--muted); }
.m-v { text-align: right; font-variant-numeric: tabular-nums; font-weight: 500; }
.meter span { transition: width 0.4s ease; }

.ds-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.7rem; }
.ds-list li { display: grid; grid-template-columns: minmax(6rem, 10rem) minmax(0, 1fr) 6.5rem; gap: 0.8rem; align-items: center; font-size: 0.72rem; }
.ds-list.full li { grid-template-columns: minmax(8rem, 14rem) minmax(0, 1fr) 9rem minmax(0, 12rem); padding: 0.4rem 0; border-top: 1px solid var(--border); }
.ds-list.full li:first-child { border-top: none; }
.ds-name { display: flex; flex-direction: column; min-width: 0; overflow-wrap: anywhere; }
.ds-v { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }
.ds-v small { display: block; font-weight: 450; color: var(--muted); font-size: 0.62rem; }

.os-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; font-size: 0.7rem; }
.os-list li { display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr) 1.5rem; gap: 0.6rem; align-items: center; }
.os-l { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.os-bar { height: 0.4rem; border-radius: 999px; background: var(--surface-3); overflow: hidden; }
.os-bar span { display: block; height: 100%; background: var(--primary-hover); }
.os-list strong { text-align: right; font-variant-numeric: tabular-nums; }

.hist { display: flex; align-items: flex-end; gap: 4px; height: 3.5rem; padding: 0.2rem 0; border-bottom: 1px solid var(--border); }
.hist span { flex: 1; max-width: 1.6rem; border-radius: 3px 3px 0 0; background: var(--ok-line); }
.hist span.err { background: var(--bad); }
.hist span:last-child { background: var(--ok); }

.filters { display: flex; flex-wrap: wrap; gap: 0.8rem 1.25rem; align-items: flex-end; margin-bottom: 0.6rem; }
.filters .field { margin: 0; }
.search { flex: 1 1 16rem; }
.search input { width: 100%; }
.seg { border: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0; }
.seg legend { font-size: 0.68rem; color: var(--muted); margin-bottom: 0.3rem; padding: 0; }
.seg label { position: relative; display: inline-flex; align-items: center; min-height: 34px; padding: 0 0.75rem; border: 1px solid var(--border-strong); margin-left: -1px; font-size: 0.7rem; cursor: pointer; color: var(--muted); }
.seg label:first-of-type { border-radius: 8px 0 0 8px; margin-left: 0; }
.seg label:last-of-type { border-radius: 0 8px 8px 0; }
.seg label.on { background: var(--primary-soft); color: var(--text); border-color: var(--info-line); z-index: 1; }
.seg input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; }
.seg label:focus-within { outline: 2px solid var(--primary-hover); outline-offset: 1px; z-index: 2; }

.vm-table th[scope='row'] { min-width: 12rem; }
.vm-name { display: flex; align-items: center; gap: 0.5rem; font-weight: 600; color: var(--text); overflow-wrap: anywhere; }
.state { width: 0.5rem; height: 0.5rem; border-radius: 999px; background: var(--faint); flex: none; }
.state.ok { background: var(--ok); box-shadow: 0 0 0 3px var(--ok-soft); }
.state.warn { background: var(--warn); }
.state.off { background: transparent; border: 1px solid var(--faint); }
.mgmt { display: flex; gap: 0.3rem; flex-wrap: wrap; }
.r { text-align: right; }
.num { font-variant-numeric: tabular-nums; }
.block { display: block; }
.more { margin-top: 0.75rem; }

.hosts { margin-top: 1rem; }
.plain { list-style: none; margin: 0; padding: 0; }
.plain li { display: flex; flex-wrap: wrap; gap: 0.2rem 0.75rem; align-items: baseline; padding: 0.5rem 0; border-top: 1px solid var(--border); }
.plain li:first-child { border-top: none; }
.empty-state { border-style: dashed; }
.note { margin-top: 1rem; }

@media (max-width: 1100px) {
  .overview { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .span-2 { grid-column: 1 / -1; }
}
@media (max-width: 760px) {
  .kinds { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .kinds div { border-left: none; border-top: 1px solid var(--border); }
  .kinds div:nth-child(-n + 2) { border-top: none; }
  .kinds div:nth-child(even) { border-left: 1px solid var(--border); }
  .kinds div:last-child:nth-child(odd) { grid-column: 1 / -1; }
  .overview { grid-template-columns: minmax(0, 1fr); }
  .cluster-list li { grid-template-columns: minmax(0, 1fr); gap: 0.4rem; }
  .ds-list li, .ds-list.full li { grid-template-columns: minmax(0, 1fr) 5.5rem; }
  .ds-list li .meter { grid-column: 1 / -1; grid-row: 2; }
  .ds-list.full .ds-g { grid-column: 1 / -1; }
  .freshness .src { margin-left: 0; }
}
@media (prefers-reduced-motion: reduce) { .meter span { transition: none; } }
</style>
