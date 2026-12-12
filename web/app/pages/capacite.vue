<script setup lang="ts">
// Capacité et coût (ADR-0023, vague 5a, évolution 14). Lecture seule : allocation des déploiements actifs,
// demandes en attente, coût seulement si un tarif est déclaré ; marge de la plateforme pour l'administrateur.
const api = useApi()
const data = ref<any | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    data.value = await api.get('/insights/capacity')
  } catch (e) {
    error.value = errorText(e)
  }
})
const fmt = (n: number) => new Intl.NumberFormat('fr-FR').format(n)
function mem(mb: number) {
  return mb >= 1024 ? `${fmt(Math.round(mb / 102.4) / 10)} Gio` : `${fmt(mb)} Mio`
}
const observed = computed(() => {
  const d = data.value
  if (!d) return []
  const codes: string[] = []
  if (d.projects.some((p: any) => !p.cost.available)) codes.push('cost_unavailable')
  if (d.platform?.totals?.some((r: any) => r.available && r.tone !== 'ok')) codes.push('capacity_low')
  return codes
})
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs"><NuxtLink to="/tableau-de-bord">Tableau de bord</NuxtLink> › Capacité et coût</div>
        <h1>Capacité et coût</h1>
        <p class="small muted">{{ data?.note || 'Allocation, demandes en attente et coût déclaré.' }}</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>

    <template v-if="data">
      <section class="card question" aria-labelledby="cap-sum-title">
        <div class="q-main">
          <h2 id="cap-sum-title">Vos projets</h2>
          <div v-if="data.projects.length" class="sum" data-testid="cap-summary">
            <div class="sum-item"><span class="n">{{ fmt(data.totals.vcpu) }}</span><span class="l">vCPU alloués</span></div>
            <div class="sum-item"><span class="n">{{ mem(data.totals.memory_mb) }}</span><span class="l">mémoire allouée</span></div>
            <div class="sum-item"><span class="n">{{ fmt(data.totals.disk_gb) }} Gio</span><span class="l">disque alloué</span></div>
            <div class="sum-item" :class="{ warn: data.pending.vcpu }"><span class="n">+{{ fmt(data.pending.vcpu) }}</span><span class="l">vCPU en attente (demandes résolues)</span></div>
          </div>
          <p v-if="!data.projects.length" class="empty">Aucun projet dans votre périmètre.</p>
          <div v-else class="table-scroll">
            <table data-testid="cap-projects">
              <thead><tr><th scope="col">Projet</th><th scope="col">Machines</th><th scope="col">vCPU</th><th scope="col">Mémoire</th><th scope="col">Disque</th><th scope="col">En attente</th><th scope="col">Coût mensuel</th></tr></thead>
              <tbody>
                <template v-for="p in data.projects" :key="p.project">
                  <tr :data-testid="`cap-project-${p.project}`">
                    <th scope="row"><NuxtLink :to="`/projets/${p.project}`">{{ p.project_name }}</NuxtLink></th>
                    <td>{{ p.hosts }}</td>
                    <td>{{ fmt(p.allocated.vcpu) }}</td>
                    <td>{{ mem(p.allocated.memory_mb) }}</td>
                    <td>{{ fmt(p.allocated.disk_gb) }} Gio</td>
                    <td class="small">{{ p.pending_hosts ? `+${p.pending_hosts} machine(s), +${p.pending.vcpu} vCPU` : '—' }}</td>
                    <td :data-testid="`cap-cost-${p.project}`">
                      <template v-if="p.cost.available">{{ p.cost.total }}<span v-if="p.cost.simulated" class="badge sim">Simulé</span><div v-if="p.cost.pending_total" class="small muted">+{{ p.cost.pending_total }} en attente</div></template>
                      <span v-else class="small muted">{{ p.cost.label }}</span>
                    </td>
                  </tr>
                  <tr v-for="e in p.environments" :key="`${p.project}-${e.environment}`" class="sub">
                    <td class="small muted">↳ {{ e.environment }}</td>
                    <td class="small">{{ e.hosts }}</td>
                    <td class="small">{{ fmt(e.vcpu) }}</td>
                    <td class="small">{{ mem(e.memory_mb) }}</td>
                    <td class="small">{{ fmt(e.disk_gb) }} Gio</td>
                    <td /><td />
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
        </div>
        <StepCoach wizard="capacite" step="lecture" title="Lire la capacité" :values="{}" :observed="observed" />
      </section>

      <section v-if="data.platform" class="card" aria-labelledby="cap-pf-title" data-testid="cap-platform">
        <h2 id="cap-pf-title">Plateforme <span v-if="data.platform.simulated" class="badge sim">Simulé</span></h2>
        <p v-if="!data.platform.available" class="empty">{{ data.platform.note }}</p>
        <template v-else>
          <p class="small muted">{{ data.platform.note }} Inventaire du {{ dateTime(data.platform.observed_at) }}.</p>
          <div class="meters">
            <div v-for="r in data.platform.totals" :key="r.label" class="meter-row" :data-testid="`cap-total-${r.label}`">
              <div class="meter-head"><strong>{{ r.label }}</strong><span v-if="r.available" class="small muted">{{ fmt(r.total - r.free) }} / {{ fmt(r.total) }} {{ r.unit }} ({{ r.used_percent }} %)</span></div>
              <template v-if="r.available">
                <div class="meter" :class="r.tone" role="img" :aria-label="`${r.label} utilisé à ${r.used_percent} %`"><span :style="{ width: `${r.used_percent}%` }" /></div>
                <p class="small" :class="r.tone === 'ok' ? 'muted' : ''">{{ r.projection }}<template v-if="r.per_week"> · +{{ fmt(r.per_week) }} {{ r.unit }} par semaine</template> · marge minimale {{ fmt(r.margin) }} {{ r.unit }}</p>
              </template>
              <p v-else class="small muted">non disponible : {{ r.note }}</p>
            </div>
          </div>
          <div class="table-scroll">
            <table>
              <thead><tr><th scope="col">Cluster ou datastore</th><th scope="col">Ressource</th><th scope="col">Utilisé</th><th scope="col">Libre</th></tr></thead>
              <tbody>
                <template v-for="item in [...data.platform.clusters, ...data.platform.datastores]" :key="item.name">
                  <tr v-for="(r, i) in item.resources" :key="`${item.name}-${r.label}`">
                    <th v-if="i === 0" scope="row" :rowspan="item.resources.length" class="mono">{{ item.name }}</th>
                    <td>{{ r.label }}</td>
                    <td class="bar-cell"><template v-if="r.available"><div class="meter" :class="r.used_percent > 85 ? 'bad' : r.used_percent > 70 ? 'warn' : ''"><span :style="{ width: `${r.used_percent}%` }" /></div><span class="small muted">{{ r.used_percent }} %</span></template><span v-else class="small muted">non disponible</span></td>
                    <td class="small">{{ r.available ? `${fmt(r.free)} ${r.unit}` : '—' }}</td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
        </template>
      </section>
    </template>
    <p v-else-if="!error" class="muted">Chargement…</p>
  </div>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
.q-main { min-width: 0; }
.table-scroll { overflow-x: auto; }
.sub td { border-top: 0; padding-top: 0.1rem; }
.badge.sim { margin-left: 0.35rem; }
.meters { display: grid; grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); gap: 1rem; margin: 0.75rem 0 1rem; }
.meter-head { display: flex; justify-content: space-between; gap: 0.5rem; margin-bottom: 0.35rem; }
.meter-row p { margin: 0.35rem 0 0; }
.bar-cell { min-width: 9rem; }
.bar-cell .meter { margin-bottom: 0.15rem; }
@media (max-width: 720px) {
  .question { grid-template-columns: minmax(0, 1fr); }
}
</style>
