<script setup lang="ts">
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))
const project = ref<any>(null)
const changes = ref<any[]>([])
const deployments = ref<any[]>([])
const hosts = ref<any[]>([])
const environments = ref<any[]>([])
const preferences = ref<any | null>(null)
const prefForm = ref({ default_size_tier: 'standard', naming: '', reason: '' })
const prefBusy = ref(false)
const prefNotice = ref<string | null>(null)
const consumption = ref<any | null>(null)
const patchCampaigns = ref<any[]>([])
const softwareInventory = ref<any | null>(null)
const softwareExportBusy = ref(false)
const softwareExportNotice = ref<string | null>(null)
const telemetry = ref<any | null>(null)
const error = ref<string | null>(null)

const KIND_LABEL: Record<string, string> = {
  allocation: 'Allocation',
  measurement: 'Mesure',
  estimation: 'Estimation',
}

const ADVISORY_LABEL: Record<string, string> = {
  not_affected: 'Non affecté (correctif distribution)',
  vulnerable: 'Vulnérable',
  unfixed: 'Sans correctif distribution',
  uncertain: 'Incertain',
}

type HubLink = { to: string; label: string; testid: string; blurb: string; operator?: boolean }
const HUB: { id: string; title: string; lead: string; links: HubLink[] }[] = [
  {
    id: 'concevoir', title: 'Concevoir', lead: 'Décrire le besoin et l’ordre des éléments.',
    links: [
      { to: 'cadrage', label: 'Cadrage du projet', testid: 'open-cadrage', blurb: 'Ce que fait l’application, pour qui, avec quoi.' },
      { to: 'modeles', label: 'Partir d’un modèle', testid: 'open-blueprints', operator: true, blurb: 'Site interne, API avec base, traitement planifié, site public : fiche, plan et application préremplis.' },
      { to: 'assemblage', label: 'Plan d’assemblage', testid: 'open-assembly', blurb: 'Une phrase devient un plan ordonné, revalidé par le serveur.' },
      { to: 'parcours', label: 'Parcours guidé', testid: 'open-journey', operator: true, blurb: 'Votre plan étape par étape, dans l’ordre des dépendances, avec l’état réel de chaque élément.' },
      { to: 'depot', label: 'Lecture du dépôt', testid: 'open-repo-profile', blurb: 'Port, sonde, variables et secrets attendus, lus dans quelques fichiers.' },
    ],
  },
  {
    id: 'livrer', title: 'Livrer', lead: 'Chaque livraison passe par une demande approuvée.',
    links: [
      { to: 'applications', label: 'Applications', testid: 'open-apps', blurb: 'Applications conteneurisées : image, exposition, livraison par environnement.' },
      { to: 'acces', label: 'Accès Linux', testid: 'open-access', blurb: 'Qui se connecte aux machines, avec quels droits ; comptes de service.' },
      { to: 'depots', label: 'Dépôts GitHub', testid: 'open-repos', blurb: 'Dépôts standardisés : branche protégée, revue, pipeline.' },
      { to: 'ci', label: 'Intégration continue', testid: 'open-ci', blurb: 'Quels dépôts et branches peuvent proposer une nouvelle image, sans secret stocké.' },
      { to: 'dupliquer', label: 'Dupliquer vers un autre environnement', testid: 'open-duplicate', operator: true, blurb: 'Même besoin, technique recalculée pour la cible, demandes approuvées comme les autres.' },
      { to: 'adoption', label: 'Adoption de VM', testid: 'open-adoption', operator: true, blurb: 'Enrôler des machines existantes, en lecture seule d’abord.' },
    ],
  },
  {
    id: 'exploiter', title: 'Exploiter', lead: 'Suivre ce qui tourne et préparer la suite.',
    links: [
      { to: 'etat', label: 'État et mises à jour', testid: 'open-fleet', operator: true, blurb: 'Serveurs, conteneurs d’infrastructure (Docker, Traefik), applications : écarts, versions, mises à jour manuelles ou automatiques.' },
      { to: 'calendrier', label: 'Calendrier', testid: 'open-calendar', operator: true, blurb: 'Fenêtres de déploiement, gels planifiés, demandes qui attendent leur heure, récurrences.' },
      { to: 'retour-arriere', label: 'Retour arrière', testid: 'open-rollback', operator: true, blurb: 'Version précédente d’une application ou configuration précédente d’une machine, en une demande à approuver.' },
      { to: 'secrets', label: 'Secrets', testid: 'open-secrets', operator: true, blurb: 'Âge des secrets d’applications et de comptes de service, renouvellement livré par demande.' },
      { to: 'notifications', label: 'Notifications', testid: 'open-notifications', operator: true, blurb: 'Ce qui part vers Teams ou Slack : demandes à approuver, échecs, gels, écarts, rapport.' },
      { to: 'rapports', label: 'Rapport hebdomadaire', testid: 'open-reports', operator: true, blurb: 'La semaine écoulée chaque lundi : réussites, échecs, délai, écarts, mises à jour, ce qui arrive.' },
    ],
  },
]
// Les liens réservés aux opérateurs restaient masqués avant la refonte ; la route revérifie le droit.
const hub = computed(() => {
  const operator = Boolean(project.value?.roles?.includes('operator'))
  return HUB
    .map(g => ({ ...g, links: g.links.filter(l => operator || !l.operator) }))
    .filter(g => g.links.length)
})

const canPublishPrefs = computed(() => {
  // Référent ou admin : l'API refuse sinon (F50).
  return Boolean(project.value)
})

onMounted(async () => {
  try {
    const projects = await api.get('/projects')
    project.value = projects.find((p: any) => p.slug === slug.value)
    if (!project.value) throw new ApiError(404, { message: 'Projet introuvable.' })
    ;[changes.value, deployments.value, hosts.value, environments.value] = await Promise.all([
      api.get(`/projects/${slug.value}/changes`), api.get(`/projects/${slug.value}/deployments`), api.get(`/projects/${slug.value}/hosts`),
      api.get(`/projects/${slug.value}/environments`),
    ])
    try {
      consumption.value = await api.get(`/projects/${slug.value}/consumption`)
    } catch {
      consumption.value = null
    }
    try {
      patchCampaigns.value = await api.get(`/projects/${slug.value}/patch-campaigns`)
    } catch {
      patchCampaigns.value = []
    }
    try {
      softwareInventory.value = await api.get(`/projects/${slug.value}/software-inventory`)
    } catch {
      softwareInventory.value = null
    }
    try {
      telemetry.value = await api.get(`/projects/${slug.value}/telemetry`)
    } catch {
      telemetry.value = null
    }
    try {
      preferences.value = await api.get(`/projects/${slug.value}/preferences`)
      const cur = preferences.value?.current?.preferences || {}
      if (cur.default_size_tier) prefForm.value.default_size_tier = cur.default_size_tier
      if (cur.naming) prefForm.value.naming = cur.naming
    } catch {
      preferences.value = null
    }
  } catch (e) {
    error.value = errorText(e)
  }
})

async function exportSoftwareInventory() {
  softwareExportBusy.value = true
  softwareExportNotice.value = null
  error.value = null
  try {
    const result = await api.post(`/projects/${slug.value}/software-inventory/export`, {})
    softwareInventory.value = result.inventory
    softwareExportNotice.value = `Export ${result.export_id.slice(0, 8)}… · empreinte ${result.content_digest.slice(0, 12)}…`
  } catch (e) {
    error.value = errorText(e)
  } finally {
    softwareExportBusy.value = false
  }
}

async function publishPreferences() {
  prefBusy.value = true
  prefNotice.value = null
  error.value = null
  try {
    const preferencesBody: Record<string, string> = {
      default_size_tier: prefForm.value.default_size_tier,
    }
    if (prefForm.value.naming.trim()) preferencesBody.naming = prefForm.value.naming.trim()
    await api.post(`/projects/${slug.value}/preferences`, {
      preferences: preferencesBody,
      reason: prefForm.value.reason || 'Préférence de projet',
    })
    preferences.value = await api.get(`/projects/${slug.value}/preferences`)
    prefNotice.value = `Préférence v${preferences.value.current.version} publiée. Les plans déjà approuvés restent inchangés.`
  } catch (e) {
    error.value = errorText(e)
  } finally {
    prefBusy.value = false
  }
}

const stateTone: Record<string, string> = { preparation: 'warn', active: 'ok', closed: 'neutral' }

function envChanged(updated: any) {
  environments.value = environments.value.map(e => (e.id === updated.id ? { ...e, ...updated } : e))
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs"><NuxtLink to="/">Accueil</NuxtLink> › Projet</div>
        <h1>{{ project?.name || slug }}</h1>
        <p v-if="project" class="small muted">
          Code {{ project.code }} · référent {{ project.referent }} ·
          <span class="badge" :class="stateTone[project.state?.code] || 'neutral'" :title="project.state?.detail" data-testid="project-state">{{ project.state?.label }}</span>
        </p>
      </div>
      <div v-if="project?.new_request?.available" class="actions">
        <NuxtLink class="button primary" :to="`/projets/${slug}/nouvelle`" data-testid="new-request">Nouvelle demande</NuxtLink>
      </div>
    </div>
    <div v-if="project?.state?.code === 'closed'" class="banner info" role="status" data-testid="project-closed-banner">
      Projet clos le {{ dateTime(project.state.closed_at) }}<template v-if="project.state.reason"> ({{ project.state.reason }})</template> :
      il reste consultable mais n’accepte plus de nouvelle demande.
    </div>
    <div v-else-if="project?.state?.code === 'preparation'" class="banner info" role="status" data-testid="project-preparation-banner">
      Projet en préparation : sa fiche de cadrage n’est pas encore publiée.
      <NuxtLink :to="`/projets/${slug}/cadrage`">Cadrer le projet</NuxtLink>
    </div>
    <div v-if="error" class="banner bad" role="alert" data-testid="error">{{ error }}</div>
    <div v-for="e in environments.filter(x => x.frozen)" :key="`frozen-${e.id}`" class="banner warn" role="status" data-testid="project-freeze-banner">
      Environnement {{ e.name }} gelé : aucun job d'écriture ne démarre jusqu'au dégel. Lecture et diagnostic restent disponibles.
    </div>
    <div
      v-for="e in environments.filter(x => x.calendar?.state?.code === 'calendar_frozen')"
      :key="`cal-frozen-${e.id}`" class="banner warn" role="status" data-testid="project-calendar-banner"
    >
      Environnement {{ e.name }} : {{ e.calendar.state.reason }}. Les jobs d'écriture ne démarrent pas pendant cette période.
    </div>

    <section v-if="project" class="card" aria-labelledby="hub-title" data-testid="project-quick">
      <h2 id="hub-title" class="sr-only">Écrans du projet</h2>
      <div class="hub">
        <section v-for="g in hub" :key="g.id" class="hub-group" :aria-labelledby="`hub-${g.id}`">
          <h3 :id="`hub-${g.id}`">{{ g.title }}</h3>
          <p class="small muted hub-lead">{{ g.lead }}</p>
          <ul>
            <li v-for="l in g.links" :key="l.to">
              <NuxtLink :to="`/projets/${slug}/${l.to}`" :data-testid="l.testid">{{ l.label }}</NuxtLink>
              <span class="small muted">{{ l.blurb }}</span>
            </li>
          </ul>
        </section>
      </div>
    </section>

    <section v-if="environments.length" class="card" aria-labelledby="envs-title">
      <h2 id="envs-title">Environnements</h2>
      <EnvironmentTable :environments="environments" @changed="envChanged" />
      <CalendarPanel
        v-for="e in environments" :key="`cal-${e.id}`" :environment="e" @changed="envChanged"
      />
    </section>

    <section v-if="canPublishPrefs" class="card" aria-labelledby="prefs-title" data-testid="project-preferences">
      <h2 id="prefs-title">Préférences de projet</h2>
      <p class="small muted">
        Publiées par le référent. Elles simplifient le prochain déploiement autorisé
        (provenance <code>project_preference</code>) sans modifier un plan existant ni créer de droit.
        Une conversation ne mémorise jamais une préférence active.
      </p>
      <div v-if="prefNotice" class="banner ok" role="status">{{ prefNotice }}</div>
      <p v-if="preferences?.current" class="small" data-testid="preference-current">
        Version active {{ preferences.current.version }} :
        {{ JSON.stringify(preferences.current.preferences) }}
      </p>
      <p v-else class="small muted">Aucune préférence publiée.</p>
      <form class="actions" style="flex-wrap: wrap" @submit.prevent="publishPreferences">
        <div class="field">
          <label for="pref-tier">Niveau par défaut</label>
          <select id="pref-tier" v-model="prefForm.default_size_tier" data-testid="pref-tier">
            <option value="test_leger">Test léger</option>
            <option value="standard">Standard</option>
            <option value="charge_elevee">Charge élevée</option>
          </select>
        </div>
        <div class="field" style="flex: 1">
          <label for="pref-naming">Convention de nommage (optionnel)</label>
          <input id="pref-naming" v-model="prefForm.naming" type="text" placeholder="{project_code}-dev-web-{nn}" data-testid="pref-naming" />
        </div>
        <div class="field" style="flex: 1">
          <label for="pref-reason">Motif</label>
          <input id="pref-reason" v-model="prefForm.reason" type="text" required maxlength="500" data-testid="pref-reason" />
        </div>
        <button type="submit" class="primary" :disabled="prefBusy" data-testid="pref-publish">Publier</button>
      </form>
    </section>

    <section
      v-if="consumption"
      class="card"
      aria-labelledby="consumption-title"
      data-testid="consumption-panel"
    >
      <h2 id="consumption-title">Consommation de l'équipe</h2>
      <p class="small muted">{{ consumption.notice }}</p>
      <p v-if="consumption.simulated" class="small"><SimBadge title="Inventaire et mesures simulés" /></p>
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Ressource</th>
              <th scope="col">{{ KIND_LABEL.allocation }}</th>
              <th scope="col">{{ KIND_LABEL.measurement }}</th>
              <th scope="col">{{ KIND_LABEL.estimation }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in consumption.resources" :key="r.resource" :data-testid="`consumption-row-${r.resource}`">
              <td>{{ r.resource }} <span class="muted small">({{ r.unit }})</span></td>
              <td>{{ r.allocated.value }}</td>
              <td>{{ r.measured ? r.measured.value : '—' }}</td>
              <td>{{ r.estimated.value }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p
        class="small"
        data-testid="consumption-reconciliation"
        :class="consumption.inventory_reconciliation.ok ? 'ok' : 'muted'"
      >
        Inventaire : {{ consumption.inventory_reconciliation.notice }}
        <span v-if="consumption.inventory_reconciliation.ok"> (totaux alignés)</span>
      </p>
      <p
        v-if="!consumption.billing"
        class="banner warn"
        role="status"
        data-testid="consumption-no-billing"
      >
        Aucun montant affiché : données tarifaires absentes.
      </p>
      <p
        v-else
        class="small"
        data-testid="consumption-billing"
      >
        Estimation tarifaire :
        {{ (consumption.billing.total_minor / 100).toFixed(2) }}
        {{ consumption.billing.currency }} / {{ consumption.billing.period }}
        <span class="badge">{{ KIND_LABEL.estimation }}</span>
      </p>
    </section>

    <section
      class="card"
      aria-labelledby="patch-title"
      data-testid="patch-campaigns-panel"
    >
      <h2 id="patch-title">Campagnes de patch</h2>
      <p class="small muted">
        Pilote puis vagues ; une dégradation bloque la suite sans retour arrière automatique.
      </p>
      <p v-if="!patchCampaigns.length" class="empty" data-testid="patch-campaigns-empty">
        Aucune campagne.
      </p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Titre</th>
              <th scope="col">État</th>
              <th scope="col">Vagues</th>
              <th scope="col">Preuve</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="c in patchCampaigns"
              :key="c.id"
              :data-testid="`patch-campaign-${c.id}`"
            >
              <td>
                <NuxtLink :to="`/demandes/${c.change_id}`">{{ c.title }}</NuxtLink>
              </td>
              <td>
                <span class="badge">{{ c.state_label || c.state }}</span>
                <span v-if="c.block_reason" class="small muted"> — {{ c.block_reason }}</span>
              </td>
              <td>{{ (c.waves || []).length }}</td>
              <td>
                <SimBadge v-if="c.simulated" title="Patch simulé" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section
      v-if="softwareInventory"
      class="card"
      aria-labelledby="software-title"
      data-testid="software-inventory-panel"
    >
      <h2 id="software-title">Inventaire logiciel</h2>
      <p class="small muted">{{ softwareInventory.notice }}</p>
      <p class="small" data-testid="software-summary">
        {{ softwareInventory.summary.host_count }} machine(s) ·
        {{ softwareInventory.summary.package_count }} paquet(s) ·
        {{ softwareInventory.summary.finding_count }} signalement(s)
        <span v-if="!softwareInventory.summary.feed_imported" class="badge warn">avis non importés</span>
      </p>
      <p v-if="softwareExportNotice" class="banner ok" role="status" data-testid="software-export-notice">
        {{ softwareExportNotice }}
      </p>
      <div class="actions">
        <button
          type="button"
          class="primary"
          :disabled="softwareExportBusy"
          data-testid="software-export"
          @click="exportSoftwareInventory"
        >Exporter (périmètre projet)</button>
      </div>
      <div v-if="softwareInventory.findings.length" class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Machine</th>
              <th scope="col">Paquet</th>
              <th scope="col">État</th>
              <th scope="col">Avis</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="f in softwareInventory.findings"
              :key="`${f.host_id}-${f.package}-${f.advisory_id}`"
              :data-testid="`software-finding-${f.package}`"
            >
              <td>{{ f.host_name }}</td>
              <td>{{ f.package }} {{ f.version || '—' }}</td>
              <td>
                <span class="badge" :class="f.status === 'vulnerable' ? 'bad' : 'warn'">
                  {{ ADVISORY_LABEL[f.status] || f.status }}
                </span>
                <span v-if="f.naive_upstream_would_flag" class="small muted">
                  (amont seule aurait faussement signalé)
                </span>
              </td>
              <td class="small">{{ f.advisory_id }} · {{ f.reason }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="empty">Aucun signalement (ou pas encore d'observations / d'avis).</p>
      <p class="small muted" data-testid="software-provenance">
        Provenance : comparaison sur la version de distribution ;
        jamais sur la seule version amont.
      </p>
    </section>

    <section
      v-if="telemetry"
      class="card"
      aria-labelledby="telemetry-title"
      data-testid="telemetry-panel"
    >
      <h2 id="telemetry-title">Télémétrie</h2>
      <p class="small muted">
        Échantillons reçus d'agents enrôlés (mTLS). L'identité authentifiée fixe le projet ;
        quotas et rétention s'appliquent côté serveur.
      </p>
      <p class="small" data-testid="telemetry-quota">
        Quota fenêtre :
        {{ telemetry.quota.used_bytes }} / {{ telemetry.quota.limit_bytes }} octets
        ({{ telemetry.limits.window_seconds }} s) · rétention {{ telemetry.limits.retention_days }} j
      </p>
      <p v-if="!telemetry.samples.length" class="empty" data-testid="telemetry-empty">
        Aucun échantillon conservé.
      </p>
      <div v-else class="table-scroll">
        <table data-testid="telemetry-samples">
          <thead>
            <tr>
              <th scope="col">Type</th>
              <th scope="col">Taille</th>
              <th scope="col">Reçu</th>
              <th scope="col">Expire</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in telemetry.samples" :key="s.id">
              <td><span class="badge">{{ s.kind }}</span></td>
              <td>{{ s.byte_size }} o</td>
              <td class="small">{{ dateTime(s.received_at) }}</td>
              <td class="small">{{ dateTime(s.expires_at) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" aria-labelledby="deps-title">
      <h2 id="deps-title">Déploiements</h2>
      <p v-if="!deployments.length" class="empty">Aucun déploiement.</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">Service</th><th scope="col">Environnement</th><th scope="col">Machines</th><th scope="col">État du service</th></tr></thead>
          <tbody>
            <tr v-for="d in deployments" :key="d.id">
              <td><NuxtLink :to="`/deployments/${d.id}`" data-testid="open-service-card">{{ d.template.title }} {{ d.template.version }}</NuxtLink></td>
              <td>{{ d.environment.name }} <span v-if="d.environment.is_production" class="badge warn prod-badge">Production</span></td>
              <td>{{ d.instances.map((i: any) => i.name).join(', ') }}</td>
              <td><span class="badge" :class="SERVICE_TONE[d.service_status]">{{ d.service_status_label }}</span> <span class="small muted">{{ d.service_reason }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" aria-labelledby="changes-title">
      <h2 id="changes-title">Demandes</h2>
      <p v-if="!changes.length" class="empty">Aucune demande.</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">Réf.</th><th scope="col">Titre</th><th scope="col">Nature</th><th scope="col">Environnement</th><th scope="col">État</th><th scope="col">Mise à jour</th></tr></thead>
          <tbody>
            <tr v-for="c in changes" :key="c.id">
              <td><NuxtLink :to="`/demandes/${c.id}`">{{ c.ref }}</NuxtLink></td>
              <td>{{ c.title }}</td>
              <td data-testid="change-kind-label">{{ c.kind_label }}</td>
              <td>{{ c.environment?.name || '—' }}</td>
              <td><StatePill :state="c.state" :label="c.state_label" :simulated="c.simulated" /></td>
              <td class="small">{{ dateTime(c.updated_at) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" aria-labelledby="hosts-title">
      <h2 id="hosts-title">Machines</h2>
      <p v-if="!hosts.length" class="empty">Aucune machine.</p>
      <ul v-else>
        <li v-for="h in hosts" :key="h.id">
          <NuxtLink :to="`/machines/${h.id}`">{{ h.name }}</NuxtLink>
          <span class="badge" :class="h.health.state === 'healthy' ? 'ok' : h.health.state === 'error' ? 'bad' : 'warn'">{{ h.health.label }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.hub { display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 1.25rem 1.5rem; }
.hub-group h3 { margin: 0 0 0.15rem; }
.hub-lead { margin: 0 0 0.6rem; }
.hub-group ul { list-style: none; margin: 0 -0.6rem; padding: 0; display: grid; gap: 0.15rem; }
.hub-group li { display: flex; flex-direction: column; gap: 0.1rem; padding: 0.5rem 0.6rem; border-radius: var(--radius); }
.hub-group li:hover { background: var(--surface-2); }
.hub-group a { font-weight: 500; text-decoration: none; }
.hub-group a:hover { text-decoration: underline; }
</style>
