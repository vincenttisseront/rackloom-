<script setup lang="ts">
// Parcours « Premiers pas » : chaque étape dit son état réel (lu dans /platform/status et /users)
// et mène par un lien direct à l'écran qui la règle. Une étape simulée n'est jamais « faite ».
const props = defineProps<{ compact?: boolean }>()
const api = useApi()
const session = useSession()
const status = ref<any>(null)
const users = ref<any[] | null>(null)
const failed = ref(false)

onMounted(async () => {
  try {
    const [s, u] = await Promise.all([api.get('/platform/status'), api.get('/users').catch(() => null)])
    status.value = s
    users.value = u as any[] | null
  } catch {
    failed.value = true
  }
})

type State = 'done' | 'todo' | 'sim'
interface Step {
  id: string; title: string; detail: string; to?: string; action?: string; state: State; optional?: boolean
  actor?: string; unavailable?: string
}
// Niveaux calculés par le serveur (T05) : l'étape projet reprend son état, son texte et son action.
const readiness = computed<any>(() => status.value?.readiness || null)
const level = (id: string) => (readiness.value?.levels || []).find((l: any) => l.id === id) || null

const steps = computed<Step[]>(() => {
  const s = status.value
  if (!s) return []
  const inv = s.inventory || {}
  const vc = s.vcenter || null
  const simulated = (vc?.mode ?? inv.connector_mode) === 'simulated'
  const vcReady = vc ? Boolean(vc.configured && vc.credentials && vc.last_test === 'ok') : Boolean(inv.observed_at)

  const list: Step[] = []
  list.push({
    id: 'vcenter',
    title: 'Connecter vCenter',
    detail: simulated
      ? 'Le connecteur actuel est simulé : renseignez l’adresse et le compte de service de votre vCenter.'
      : vcReady
        ? 'vCenter répond avec le compte de service enregistré.'
        : vc?.configured && !vc?.credentials
          ? 'Adresse enregistrée, compte de service manquant.'
          : vc?.last_test === 'failed'
            ? 'Le dernier test de connexion a échoué : vérifiez l’adresse, le compte et l’autorité de certification.'
            : 'Adresse, compte de service et autorité de certification, puis test de connexion.',
    to: '/admin/vcenter',
    action: vcReady && !simulated ? 'Modifier' : 'Configurer vCenter',
    state: simulated ? 'sim' : vcReady ? 'done' : 'todo',
  })
  list.push({
    id: 'inventaire',
    title: 'Collecter l’inventaire',
    detail: !inv.observed_at
      ? 'Aucune collecte : sans inventaire, aucune demande ne peut être résolue.'
      : inv.stale
        ? `Dernière collecte le ${dateTime(inv.observed_at)} : données anciennes, relancez la collecte.`
        : `Dernière collecte le ${dateTime(inv.observed_at)}.`,
    to: '/admin/vcenter#inventaire',
    action: inv.observed_at ? 'Relancer la collecte' : 'Collecter',
    state: simulated && inv.observed_at ? 'sim' : inv.observed_at && !inv.stale ? 'done' : 'todo',
  })
  // T05 : tant qu'aucun projet n'existe, l'étape « Créer un premier projet » reste affichée.
  const proj = level('project')
  if (proj) list.push({
    id: 'projet',
    title: 'Créer un premier projet',
    detail: proj.detail,
    to: proj.action?.to,
    action: proj.action?.label,
    state: proj.state === 'ok' ? 'done' : 'todo',
    actor: proj.state === 'ok' ? undefined : proj.actor,
    unavailable: proj.unavailable || undefined,
  })
  const ready = level('project_ready')
  if (ready) list.push({
    id: 'projet-pret',
    title: 'Préparer un projet à recevoir une demande',
    detail: ready.detail,
    to: ready.action?.to,
    action: ready.action?.label,
    state: ready.state === 'ok' ? 'done' : 'todo',
    actor: ready.state === 'ok' ? undefined : ready.actor,
  })
  const adapter = s.assistant?.adapter
  const ollamaReady = Boolean(s.assistant?.ollama_configured)
  list.push({
    id: 'assistant',
    title: 'Connecter l’assistant IA',
    detail: adapter === 'ollama'
      ? `Ollama actif${s.assistant?.model ? ` (modèle ${s.assistant.model})` : ''}, aucun repli cloud.`
      : ollamaReady
        ? 'Serveur Ollama enregistré, assistant pas encore activé : il reste à l’activer.'
        : adapter === 'fake'
          ? 'L’assistant fictif de démonstration est actif : branchez votre serveur Ollama sur site.'
          : 'Assistant désactivé : indiquez l’adresse de votre serveur Ollama et le modèle.',
    to: adapter !== 'ollama' && ollamaReady ? '/admin/assistant#activation' : '/admin/assistant',
    action: adapter === 'ollama' ? 'Modifier' : ollamaReady ? 'Activer l’assistant' : 'Configurer Ollama',
    state: adapter === 'ollama' ? 'done' : adapter === 'fake' ? 'sim' : 'todo',
    optional: true,
  })
  const others = (users.value || []).filter(u => u.id !== session.value?.user.id)
  const withRole = others.filter(u => (u.roles || []).length)
  const ident = s.identity || null
  const ldaps = ident?.ldaps || {}
  const ldapsSynced = ident?.source === 'ldaps' && ldaps.last_sync_state === 'succeeded'
  const ssoAuto = ident?.source !== 'ldaps' && Boolean(ident?.sso_enabled)
  // Comptes déjà amenés par l'annuaire ou le SSO : l'étape « créer les comptes » n'a plus d'objet.
  const importedUsers = others.some(u => u.provisioned_by === 'ldap' || u.provisioned_by === 'sso')
  if (!((ldapsSynced || ssoAuto) && importedUsers)) list.push({
    id: 'utilisateurs',
    title: 'Créer les utilisateurs et leurs rôles',
    detail: users.value === null
      ? 'Comptes locaux et rôles par projet (opérateur, approbateur, auditeur…).'
      : withRole.length
        ? `${withRole.length} autre${withRole.length > 1 ? 's' : ''} compte${withRole.length > 1 ? 's' : ''} avec un rôle.`
        : 'Vous êtes seul : créez les comptes des opérateurs et approbateurs, puis attribuez leurs rôles.',
    to: '/admin/utilisateurs',
    action: withRole.length ? 'Gérer' : 'Ajouter un utilisateur',
    state: withRole.length ? 'done' : 'todo',
  })
  list.push({
    id: 'source',
    title: 'Importer les utilisateurs (SSO ou annuaire)',
    detail: ldapsSynced
      ? `Annuaire LDAPS synchronisé${ldaps.last_sync_counts ? ` (${ldaps.last_sync_counts.entries} entrées lues)` : ''}${ident?.sso_enabled ? ', connexion par le mot de passe de l’annuaire ou le SSO.' : ', connexion par le mot de passe de l’annuaire.'}`
      : ident?.source === 'ldaps'
        ? ldaps.last_sync_state === 'failed'
          ? 'La dernière synchronisation de l’annuaire a échoué : ouvrez le détail.'
          : 'Annuaire LDAPS choisi, première synchronisation en attente.'
        : ssoAuto
          ? 'SSO actif : les comptes se créent à la première connexion, rôles d’après les groupes.'
          : 'Par le SSO de l’entreprise (automatique) ou par un annuaire LDAPS synchronisé, avec groupes → rôles.',
    to: '/admin/source-utilisateurs',
    action: ldapsSynced || ssoAuto ? 'Gérer' : 'Choisir la source',
    state: ldapsSynced || ssoAuto ? 'done' : 'todo',
    optional: true,
  })
  return list
})

const required = computed(() => steps.value.filter(s => !s.optional))
const doneCount = computed(() => required.value.filter(s => s.state === 'done').length)
const allDone = computed(() => required.value.length > 0 && doneCount.value === required.value.length)
const next = computed(() => steps.value.find(s => s.state !== 'done'))
const STATE_LABEL: Record<State, string> = { done: 'Fait', todo: 'À faire', sim: 'Simulé' }
</script>

<template>
  <section v-if="steps.length && !(props.compact && allDone)" class="setup card" aria-labelledby="setup-title" data-testid="setup-checklist">
    <div class="setup-head">
      <div>
        <h2 id="setup-title">Premiers pas</h2>
        <p class="small muted" data-testid="setup-summary">
          <template v-if="readiness">{{ readiness.headline }}</template>
          <template v-if="!allDone"> Suivez les étapes dans cet ordre.</template>
        </p>
      </div>
      <span class="badge" :class="allDone ? 'ok' : 'warn'" data-testid="setup-progress">{{ doneCount }} / {{ required.length }} étapes obligatoires</span>
    </div>
    <ol class="setup-steps">
      <li v-for="(s, i) in steps" :key="s.id" class="step" :class="s.state" :data-testid="`setup-step-${s.id}`">
        <span class="num" aria-hidden="true">
          <svg v-if="s.state === 'done'" viewBox="0 0 24 24" width="14" height="14"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
          <template v-else>{{ i + 1 }}</template>
        </span>
        <div class="body">
          <p class="step-title">
            {{ s.title }}
            <span v-if="s.optional" class="badge neutral">Facultatif</span>
            <span class="badge" :class="s.state === 'done' ? 'ok' : s.state === 'sim' ? 'sim' : 'warn'">{{ STATE_LABEL[s.state] }}</span>
          </p>
          <p class="small muted">{{ s.detail }}</p>
          <p v-if="s.unavailable" class="small muted" :data-testid="`setup-unavailable-${s.id}`">
            <span class="badge neutral">Non disponible</span> {{ s.unavailable }}
          </p>
          <p v-if="s.actor" class="small muted">Qui peut agir : {{ s.actor }}</p>
        </div>
        <NuxtLink
          v-if="s.to"
          :to="s.to"
          class="button"
          :class="{ primary: next?.id === s.id }"
          :data-testid="`setup-go-${s.id}`"
        >{{ s.action }}<span class="sr-only"> : {{ s.title }}</span></NuxtLink>
        <span v-else aria-hidden="true" />
      </li>
    </ol>
  </section>
  <p v-else-if="failed && !props.compact" class="banner bad" role="alert">État de la configuration indisponible.</p>
  <ReadinessLevels v-if="!props.compact && readiness" :readiness="readiness" />
</template>

<style scoped>
.setup-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; flex-wrap: wrap; }
.setup-head h2 { margin: 0 0 0.2rem; }
.setup-head p { margin: 0; }
.setup-steps { list-style: none; margin: 1rem 0 0; padding: 0; }
.step { display: grid; grid-template-columns: 1.75rem minmax(0, 1fr) auto; gap: 0.85rem; align-items: center; padding: 0.85rem 0; border-top: 1px solid var(--border); }
.num {
  width: 1.6rem; height: 1.6rem; border-radius: 999px; display: grid; place-items: center; font-size: 0.64rem; font-weight: 600;
  border: 1px solid var(--border-strong); color: var(--muted);
}
.step.done .num { background: var(--ok-soft); border-color: var(--ok-line); color: var(--ok); }
.step.sim .num { border-color: var(--sim-line); color: var(--sim); }
.num svg { fill: none; stroke: currentColor; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }
.step-title { margin: 0; font-weight: 550; display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem; }
.body p.small { margin: 0.15rem 0 0; }
@media (max-width: 640px) {
  .step { grid-template-columns: 1.75rem minmax(0, 1fr); }
  .step .button { grid-column: 2; justify-self: start; }
}
</style>
