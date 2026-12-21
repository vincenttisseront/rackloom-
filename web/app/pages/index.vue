<script setup lang="ts">
const api = useApi()
const session = useSession()
const projects = ref<any[]>([])
const status = ref<any>(null)
const recent = ref<Record<string, any[]>>({})
const inbox = ref<any>(null)
const examples = ref<any>(null)
const notifications = ref<any>(null)
// T05 : un projet existe-t-il sur l'appliance (sans nom ni contenu), et limites connues de cette version.
const readiness = ref<any>(null)
const vmLimit = computed(() => (readiness.value?.known_limits || []).find((l: any) => l.id === 'vm_creation'))
const error = ref<string | null>(null)
const isAdmin = computed(() => hasRole(session.value, 'platform_admin'))
const isAuthor = computed(() => hasRole(session.value, 'template_author'))
const ROLE_LABELS: Record<string, string> = { operator: 'Opérateur', approver: 'Approbateur', auditor: 'Auditeur' }
const PROFILE_LABELS: Record<string, string> = { production: 'Production', demo: 'Démonstration', test: 'Test', dev: 'Développement' }
const ASSISTANT_LABELS: Record<string, string> = { disabled: 'Désactivé', ollama: 'Ollama', fake: 'Fictif' }
const RESTORE_LABELS: Record<string, string> = { passed: 'Réussi', failed: 'Échoué', running: 'En cours', pending: 'En attente' }
const RESTORE_TONE: Record<string, string> = { passed: 'ok', failed: 'bad' }

const jobTotal = computed(() => Object.values(status.value?.jobs || {}).reduce((a: number, b: any) => a + Number(b), 0))
const jobSummary = computed(() =>
  Object.entries(status.value?.jobs || {}).map(([k, v]) => `${JOB_STATES[k] || 'Autre état'} ${v}`).join(', '),
)
const healthIssues = computed(() => {
  const s = status.value
  if (!s) return 0
  return [
    !s.workers_alive,
    s.inventory?.stale,
    !s.audit?.ok,
    s.dispatch?.paused,
    s.stuck_jobs?.length,
    s.restore_exercise?.status === 'failed',
    unverifiedTls.value.length,
  ].filter(Boolean).length
})
// ADR-0014 (étendu par l'ADR-0017) : une vérification de certificat désactivée reste visible tant qu'elle dure.
const unverifiedTls = computed(() => {
  const s = status.value
  if (!s) return [] as { label: string; to: string }[]
  return [
    s.vcenter?.verify_certificate === false && { label: 'vCenter', to: '/admin/vcenter' },
    s.assistant?.ollama_verify_certificate === false && { label: 'Ollama (assistant)', to: '/admin/assistant' },
    s.identity?.ldaps?.configured && s.identity?.ldaps?.verify_certificate === false
      && { label: 'Annuaire LDAPS', to: '/admin/source-utilisateurs#annuaire' },
  ].filter(Boolean) as { label: string; to: string }[]
})

function relativeAge(seconds?: number | null): string {
  if (seconds == null) return '—'
  if (seconds < 90) return 'À l’instant'
  const m = Math.round(seconds / 60)
  if (m < 90) return `Il y a ${m} min`
  const h = Math.round(seconds / 3600)
  if (h < 48) return `Il y a ${h} h`
  return `Il y a ${Math.round(h / 24)} jours`
}

onMounted(async () => {
  try {
    readiness.value = await api.get('/platform/readiness').catch(() => null)
    inbox.value = await api.get('/inbox')
    examples.value = await api.get('/examples')
    try {
      notifications.value = await api.get('/notifications?unread=true')
    } catch {
      notifications.value = null
    }
    projects.value = await api.get('/projects')
    for (const p of projects.value) {
      recent.value[p.slug] = (await api.get(`/projects/${p.slug}/changes`)).slice(0, 5)
    }
    if (isAdmin.value) status.value = await api.get('/platform/status')
  } catch (e) {
    error.value = errorText(e)
  }
})
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Bonjour {{ session?.user.display_name }}</h1>
        <p class="muted">Décrivez un besoin ; Rackloom choisit la technique, vous suivez le résultat.</p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
    <WarnDetails
      v-if="unverifiedTls.length"
      :summary="`Vérification du certificat désactivée : ${unverifiedTls.map(t => t.label).join(', ')}`"
      data-testid="tls-unverified-warning"
    >
      <p>
        L’identité de ces serveurs n’est pas garantie : importez leur autorité et réactivez la vérification
        depuis
        <template v-for="(t, i) in unverifiedTls" :key="t.to">
          <NuxtLink :to="t.to">{{ t.label }}</NuxtLink>{{ i < unverifiedTls.length - 1 ? ', ' : '' }}
        </template>.
      </p>
    </WarnDetails>

    <WarnDetails
      v-if="readiness?.known_limits?.length"
      :summary="vmLimit ? 'Limite connue : aucune machine virtuelle réelle n’est créée dans cette version' : 'Limites connues de cette version'"
      data-testid="known-limits"
    >
      <ul class="limits">
        <li v-for="l in readiness.known_limits" :key="l.id" :data-testid="`known-limit-${l.id}`">
          <span class="badge limit-badge" :class="l.state === 'simulated' ? 'sim' : 'neutral'">{{ l.state === 'simulated' ? 'Simulé' : 'Non disponible' }}</span>
          <strong>{{ l.label }}</strong> : {{ l.detail }}
        </li>
      </ul>
    </WarnDetails>

    <SetupChecklist v-if="isAdmin" compact />
    <ReadinessLevels v-if="isAdmin && status?.readiness" :readiness="status.readiness" compact />

    <InboxBox :inbox="inbox" />
    <DraftsCard />

    <section
      v-if="notifications?.items?.length"
      class="card"
      aria-labelledby="notif-title"
      data-testid="notifications-panel"
    >
      <h2 id="notif-title">Notifications</h2>
      <p class="small muted">Liens vers les pages authentifiées de Rackloom — aucune approbation depuis une notification.</p>
      <ul class="small">
        <li v-for="n in notifications.items" :key="n.id" data-testid="notification-item">
          <NuxtLink :to="n.href">{{ n.title }}</NuxtLink>
          <span class="muted"> — {{ n.body }}</span>
        </li>
      </ul>
    </section>

    <RequestExamples
      :examples="examples?.examples || []"
      :notice="examples?.notice"
    />

    <section v-if="status" class="health" aria-labelledby="health-title" data-testid="platform-health">
      <div class="section-head">
        <h2 id="health-title">Santé de la plateforme</h2>
        <span class="badge" :class="healthIssues ? 'warn' : 'ok'">
          {{ healthIssues ? `${healthIssues} point${healthIssues > 1 ? 's' : ''} à vérifier` : 'Tout est nominal' }}
        </span>
      </div>
      <ul class="tiles">
        <li class="tile">
          <span class="tile-label">Profil</span>
          <span class="tile-value">{{ PROFILE_LABELS[status.profile] || status.profile }}</span>
          <span v-if="status.version" class="tile-meta">Version <span class="mono">{{ status.version }}</span></span>
        </li>
        <li class="tile" :class="status.workers_alive ? 'ok' : 'bad'">
          <span class="tile-label">Workers actifs</span>
          <span class="tile-value">{{ status.workers_alive }}</span>
          <span class="tile-meta">{{ status.workers_alive ? 'Battement reçu il y a moins d’une minute' : 'Aucun worker ne répond : aucun job ne démarre. Vérifiez le service rackloom sur l’appliance.' }}</span>
        </li>
        <li class="tile">
          <span class="tile-label">Jobs</span>
          <span class="tile-value">{{ jobTotal || 'Aucun' }}</span>
          <span class="tile-meta">
            <template v-if="jobTotal">{{ jobSummary }}</template>
            <template v-else>Aucun job enregistré</template>
          </span>
        </li>
        <li class="tile" :class="status.inventory?.stale ? 'warn' : 'ok'">
          <span class="tile-label">Inventaire</span>
          <span class="tile-value">{{ status.inventory?.observed_at ? relativeAge(status.inventory.age_seconds ?? (Date.now() - Date.parse(status.inventory.observed_at)) / 1000) : 'Jamais collecté' }}</span>
          <span class="tile-meta">
            <template v-if="status.inventory?.observed_at">Observé le {{ dateTime(status.inventory.observed_at) }}</template>
            <template v-else>Aucun vCenter connecté : les demandes ne peuvent pas être résolues.</template>
            <span v-if="status.inventory?.stale && status.inventory?.observed_at" class="badge warn">Données anciennes</span>
            <SimBadge v-if="status.inventory?.connector_mode === 'simulated'" />
          </span>
          <NuxtLink
            v-if="!status.inventory?.observed_at || status.inventory?.stale || status.inventory?.connector_mode === 'simulated'"
            class="tile-fix"
            :to="status.inventory?.observed_at ? '/admin/vcenter#inventaire' : '/admin/vcenter'"
            data-testid="fix-inventory"
          >{{ status.inventory?.observed_at ? (status.inventory?.connector_mode === 'simulated' ? 'Connecter un vCenter réel' : 'Relancer la collecte') : 'Configurer vCenter' }}<span aria-hidden="true"> →</span></NuxtLink>
        </li>
        <li class="tile" :class="status.assistant.adapter === 'ollama' ? 'ok' : 'warn'">
          <span class="tile-label">Assistant</span>
          <span class="tile-value">{{ ASSISTANT_LABELS[status.assistant.adapter] || status.assistant.adapter }}</span>
          <span class="tile-meta">
            <template v-if="status.assistant.adapter === 'disabled'">{{ status.assistant.ollama_configured ? 'Serveur Ollama enregistré, pas encore activé' : 'Aucun modèle branché' }}</template>
            <template v-else-if="status.assistant.adapter === 'ollama'">{{ status.assistant.model ? `Modèle ${status.assistant.model}, ` : '' }}aucun repli cloud</template>
            <SimBadge v-if="status.assistant.adapter === 'fake'" label="Assistant fictif" />
          </span>
          <NuxtLink class="tile-fix" :to="status.assistant.adapter !== 'ollama' && status.assistant.ollama_configured ? '/admin/assistant#activation' : '/admin/assistant'" data-testid="fix-assistant">{{ status.assistant.adapter === 'ollama' ? 'Réglages de l’assistant' : status.assistant.ollama_configured ? 'Activer l’assistant' : 'Connecter Ollama' }}<span aria-hidden="true"> →</span></NuxtLink>
        </li>
        <li class="tile" :class="status.audit.ok ? 'ok' : 'bad'">
          <span class="tile-label">Journal d’audit</span>
          <span class="tile-value">{{ status.audit.ok ? 'Chaîne intègre' : 'Chaîne rompue' }}</span>
          <span class="tile-meta">{{ status.audit.checked }} entrée{{ status.audit.checked === 1 ? '' : 's' }} vérifiée{{ status.audit.checked === 1 ? '' : 's' }}</span>
          <NuxtLink v-if="!status.audit.ok" class="tile-fix" to="/audit" data-testid="fix-audit">Voir l’entrée en cause<span aria-hidden="true"> →</span></NuxtLink>
        </li>
        <li class="tile" :class="status.dispatch?.paused ? 'warn' : 'ok'" data-testid="dispatch-status">
          <span class="tile-label">Envois vers le parc</span>
          <span class="tile-value">{{ status.dispatch?.paused ? 'Envois suspendus' : 'Envois actifs' }}</span>
          <span class="tile-meta">
            <template v-if="status.dispatch?.paused && status.dispatch?.reason">{{ status.dispatch.reason }}</template>
            <template v-if="status.dispatch?.waiting_dispatch_paused"> {{ status.dispatch.waiting_dispatch_paused }} écriture(s) en file non relancée(s)</template>
            <template v-if="!status.dispatch?.paused">Les écritures partent normalement</template>
          </span>
        </li>
        <li v-if="status.execution_zones?.length" class="tile" >
          <span class="tile-label">Zones d’exécution</span>
          <span class="tile-value">{{ status.execution_zones.length }} zone{{ status.execution_zones.length > 1 ? 's' : '' }}</span>
          <span class="tile-meta chips">
            <span v-for="z in status.execution_zones" :key="z.slug" class="chip"><span class="mono">{{ z.slug }}</span> {{ z.runners }} runner{{ z.runners === 1 ? '' : 's' }}</span>
          </span>
        </li>
        <li v-if="status.restore_exercise" class="tile" :class="RESTORE_TONE[status.restore_exercise.status] || 'warn'" data-testid="restore-exercise">
          <span class="tile-label">Dernier exercice de restauration</span>
          <span class="tile-value">{{ RESTORE_LABELS[status.restore_exercise.status] || status.restore_exercise.status }}</span>
          <span v-if="status.restore_exercise.duration_ms != null" class="tile-meta">Durée : {{ (status.restore_exercise.duration_ms / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) }} s</span>
        </li>
      </ul>
      <p v-if="status.stuck_jobs?.length" class="banner warn">Jobs au bail expiré : {{ status.stuck_jobs.length }}</p>
      <p v-if="status.dispatch?.paused" class="banner warn" data-testid="dispatch-paused-banner">
        Envois vers le parc suspendus : aucune écriture relancée tant que l'interrupteur reste actif (F26).
      </p>
    </section>

    <section class="projects" aria-labelledby="projects-title">
      <div class="section-head">
        <h2 id="projects-title">Vos projets</h2>
        <span v-if="projects.length" class="small muted">{{ projects.length }} projet{{ projects.length > 1 ? 's' : '' }}</span>
      </div>
      <div v-if="!projects.length && !error && readiness && !readiness.projects_exist" class="empty-state" data-testid="no-project">
        <p class="empty-title">Aucun projet n’existe encore sur l’appliance</p>
        <p class="small muted">
          Toute demande se dépose dans un projet : sans projet, personne ne peut demander, approuver ni suivre un
          service. Pour commencer, il faut créer un premier projet et ses environnements.
        </p>
        <p class="small muted">
          Qui peut le faire : {{ readiness.who_creates_projects }}.
          <template v-if="readiness.create_project_unavailable">
            <span class="badge neutral">Non disponible</span> {{ readiness.create_project_unavailable }}
          </template>
          <template v-if="isAdmin && readiness.create_project">
            <NuxtLink :to="readiness.create_project.to" class="button primary" data-testid="create-first-project">{{ readiness.create_project.label }}</NuxtLink>
          </template>
          <template v-if="isAdmin"> L’état détaillé est dans <NuxtLink to="/admin/premiers-pas">Premiers pas</NuxtLink>.</template>
          <template v-else> Contactez un administrateur de plateforme.</template>
        </p>
      </div>
      <div v-else-if="!projects.length && !error" class="empty-state">
        <p class="empty-title">Aucun projet ne vous est attribué</p>
        <p class="small muted">
          Les rôles d'administration, de publication et de conception ne donnent accès à aucune donnée de projet.
          <template v-if="isAuthor"> L'atelier de templates est dans le menu, rubrique Catalogue.</template>
          <template v-if="isAdmin"> Pour donner accès à un projet, attribuez un rôle dans <NuxtLink to="/admin/utilisateurs">Utilisateurs et rôles</NuxtLink>.</template>
        </p>
      </div>
      <div class="grid-2">
        <section v-for="p in projects" :key="p.slug" class="card project" :aria-labelledby="`p-${p.slug}`">
          <div class="field-head">
            <h2 :id="`p-${p.slug}`"><NuxtLink :to="`/projets/${p.slug}`">{{ p.name }}</NuxtLink></h2>
            <span class="roles">
              <span v-for="r in p.roles" :key="r" class="badge neutral">{{ ROLE_LABELS[r] || r }}</span>
            </span>
          </div>
          <p class="small muted">Référent : {{ p.referent }}</p>
          <ul v-if="recent[p.slug]?.length" class="change-list">
            <li v-for="c in recent[p.slug]" :key="c.id">
              <NuxtLink :to="`/demandes/${c.id}`"><span class="mono ref">{{ c.ref }}</span> {{ c.title }}</NuxtLink>
              <span v-if="c.kind_label" class="small muted kind" data-testid="change-kind-label">{{ c.kind_label }}</span>
              <StatePill :state="c.state" :label="c.state_label" :simulated="c.simulated" />
            </li>
          </ul>
          <p v-else class="empty small">Aucune demande.</p>
          <div v-if="p.roles.includes('operator')" class="actions">
            <NuxtLink class="button primary" :to="`/projets/${p.slug}/nouvelle`">Nouvelle demande</NuxtLink>
            <NuxtLink class="button" to="/deployer" data-testid="home-deployer">Déployer une application</NuxtLink>
          </div>
        </section>
      </div>
    </section>
  </div>
</template>

<style scoped>
.section-head { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; margin: 2.5rem 0 1rem; }
.section-head h2 { margin: 0; }
.tiles { list-style: none; margin: 0 0 1rem; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); gap: 0.75rem; }
.tile {
  position: relative; display: flex; flex-direction: column; gap: 0.2rem; padding: 1rem 1.1rem 1rem 1.25rem;
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg);
}
.tile::before { content: ""; position: absolute; left: 0; top: 1rem; bottom: 1rem; width: 2px; border-radius: 2px; background: var(--border-strong); }
.tile.ok::before { background: var(--ok); }
.tile.warn::before { background: var(--warn); }
.tile.bad::before { background: var(--bad); }
.tile-label { font-size: 0.656rem; color: var(--muted); }
.tile-value { font-size: 0.96rem; font-weight: 600; letter-spacing: -0.02em; }
.tile-fix { margin-top: auto; padding-top: 0.5rem; font-size: 0.68rem; font-weight: 500; text-decoration: none; color: var(--primary-text); align-self: flex-start; }
.tile-fix:hover { color: var(--text); text-decoration: underline; }
.tile-meta { font-size: 0.656rem; color: var(--faint); display: flex; flex-wrap: wrap; gap: 0.35rem; align-items: center; }
.chips { gap: 0.35rem; }
.chip { border: 1px solid var(--border-strong); border-radius: 999px; padding: 0.05rem 0.5rem; color: var(--muted); }
.empty-state { border: 1px dashed var(--border-strong); border-radius: var(--radius-lg); padding: 1.25rem 1.35rem; }
.empty-title { margin: 0 0 0.25rem; font-weight: 500; }
.empty-state p:last-child { margin: 0; }
.limit-badge { margin-right: 0.35rem; }
.limits { list-style: none; margin: 0.3rem 0 0; padding: 0; display: grid; gap: 0.35rem; }
.project h2 { margin: 0; font-size: 0.84rem; }
.project h2 a { color: var(--text); text-decoration: none; }
.project h2 a:hover { color: var(--primary-text); }
.roles { display: flex; gap: 0.3rem; flex-wrap: wrap; }
.change-list { list-style: none; padding: 0; margin: 0.5rem 0 1rem; }
.change-list li { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; padding: 0.5rem 0; border-top: 1px solid var(--border); font-size: 0.72rem; }
.change-list a { color: var(--text); text-decoration: none; min-width: 0; flex: 1; }
.change-list .kind { white-space: nowrap; }
.change-list a:hover { color: var(--primary-text); }
.ref { color: var(--faint); margin-right: 0.35rem; }
</style>
