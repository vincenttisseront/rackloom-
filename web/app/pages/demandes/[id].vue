<script setup lang="ts">
// Étape 3 « Suivre le résultat » et écran « Plan et approbation ». Les boutons viennent de allowed_actions,
// calculé par le serveur et revérifié à l'appel : masquer un bouton n'est pas un contrôle.
import type { RackloomEvent } from '~/composables/useEventStream'

const route = useRoute()
const api = useApi()
const id = computed(() => String(route.params.id))

const change = ref<any>(null)
const jobs = ref<any[]>([])
const events = ref<RackloomEvent[]>([])
const deployment = ref<any>(null)
const estimate = ref<any>(null)
const itsmBusy = ref(false)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const comment = ref('')
const explain = ref<string | null>(null)
const diagnosis = ref<any | null>(null)
const contextPreview = ref<any | null>(null)
const excludedExtracts = ref<number[]>([])
const diagnosticPacks = ref<any[]>([])
const diagnosticBusy = ref(false)
const diagnosticNotice = ref<string | null>(null)

const actions = computed<string[]>(() => (change.value?.allowed_actions || []).map((a: any) => a.action))
const label = (a: string) => change.value?.allowed_actions?.find((x: any) => x.action === a)?.label || a
const can = (a: string) => actions.value.includes(a)
const service = computed(() => change.value?.deployment || null)
const finished = computed(() => ['succeeded', 'partially_succeeded', 'failed', 'rejected', 'cancelled'].includes(change.value?.state))

let refreshTimer: ReturnType<typeof setTimeout> | null = null
function scheduleRefresh() {
  if (refreshTimer) clearTimeout(refreshTimer)
  refreshTimer = setTimeout(refresh, 400)
}

async function refresh() {
  try {
    const [c, j, est] = await Promise.all([
      api.get(`/changes/${id.value}`),
      api.get(`/changes/${id.value}/jobs`),
      api.get(`/changes/${id.value}/estimate`).catch(() => null),
    ])
    change.value = c
    jobs.value = j
    estimate.value = est
    deployment.value = c.deployment_id ? await api.get(`/deployments/${c.deployment_id}`) : null
  } catch (e) {
    error.value = errorText(e)
  }
}

const stream = useEventStream(`/changes/${id.value}/events/stream`, (e) => {
  if (!events.value.some(x => x.id === e.id)) events.value.push(e)
  scheduleRefresh()
})

onMounted(async () => {
  await refresh()
  await loadDiagnosticPacks()
  try {
    const past = await api.get<RackloomEvent[]>(`/changes/${id.value}/events`)
    events.value = past
    stream.setAfter(past.length ? past[past.length - 1]!.id : 0)
  } catch {
    // le flux reprend depuis le début
  }
  stream.start()
})
onBeforeUnmount(() => {
  stream.stop()
  if (refreshTimer) clearTimeout(refreshTimer)
})

async function run(fn: () => Promise<any>, ok?: string) {
  busy.value = true
  error.value = null
  notice.value = null
  try {
    const res = await fn()
    if (ok) notice.value = ok
    await refresh()
    return res
  } catch (e) {
    error.value = errorText(e)
    await refresh()
  } finally {
    busy.value = false
  }
}

const decide = (decision: 'approved' | 'rejected') => run(() => api.post(`/changes/${id.value}/approvals`, {
  plan_id: change.value.plan.id, bundle_digest: change.value.plan.bundle_digest, decision, comment: comment.value || undefined,
}), decision === 'approved' ? 'Plan approuvé : exécution du plan approuvé.' : 'Plan refusé.')

const decideRetry = (decision: 'approved' | 'rejected') => run(() => api.post(`/changes/${id.value}/approvals`, {
  retry_id: change.value.pending_retry.id, bundle_digest: change.value.pending_retry.bundle_digest, decision, comment: comment.value || undefined,
}), decision === 'approved' ? 'Reprise approuvée.' : 'Reprise refusée.')

const cancelChange = () => confirm('Annuler cette demande ?') && run(() => api.post(`/changes/${id.value}/cancel`), 'Demande annulée.')
const replan = () => run(() => api.post(`/changes/${id.value}/replan`), 'Nouvelle planification demandée.')
const requestRetry = () => run(() => api.post(`/changes/${id.value}/retries`, { step: 'ansible_configure' }), 'Reprise de la configuration demandée : approbation requise.')
const cancelJob = (jobId: string) => run(() => api.post(`/jobs/${jobId}/cancel`), "Annulation demandée. Elle n'est pas garantie : l'état réel s'affiche ci-dessous.")

async function duplicate() {
  const res = await run(() => api.post(`/changes/${id.value}/duplicate`))
  if (res?.change) await navigateTo(`/projets/${res.change.project.slug}/nouvelle?change=${res.change.id}`)
}
// ADR-0023, évolution 6 : même besoin pour un autre environnement ; la technique est recalculée pour lui.
const dupOpen = ref(false)
const dupEnvs = ref<any[]>([])
const dupTarget = ref('')
const dupConfirm = ref(false)
const dupProd = computed(() => !!dupEnvs.value.find(e => e.slug === dupTarget.value)?.is_production)
async function openDuplicateTo() {
  dupOpen.value = !dupOpen.value
  if (!dupOpen.value || dupEnvs.value.length) return
  const d = await api.get(`/projects/${change.value.project.slug}/duplication`).catch(() => null)
  dupEnvs.value = (d?.environments || []).filter((e: any) => e.slug !== change.value.environment?.slug)
  dupTarget.value = dupEnvs.value.find(e => !e.is_production)?.slug || dupEnvs.value[0]?.slug || ''
}
// Simulation à blanc de la version courante, sans la soumettre (ADR-0023).
const dryRun = ref<any | null>(null)
const canSimulate = computed(() => {
  const c = change.value
  if (!c) return false
  if (c.simulation) return Boolean(c.simulation.available)
  return (can('edit') || can('submit')) && Boolean(c.current_version_no)
})
async function simulate() {
  const res = await run(() => api.post(`/changes/${id.value}/dry-run`, {}))
  if (res) dryRun.value = res
}
async function duplicateTo() {
  const res = await run(() => api.post(`/changes/${id.value}/duplicate`, {
    environment: dupTarget.value, ...(dupProd.value ? { confirm_production: dupConfirm.value } : {}),
  }))
  if (res?.change) await navigateTo(`/projets/${res.change.project.slug}/nouvelle?change=${res.change.id}`)
}
async function modify() {
  const res = await run(() => api.post(`/deployments/${change.value.deployment_id}/changes`))
  if (res?.change) await navigateTo(`/projets/${res.change.project.slug}/nouvelle?change=${res.change.id}`)
}

const explainConvId = ref<string | null>(null)

async function loadContextPreview() {
  diagnosis.value = null
  explain.value = null
  try {
    if (!explainConvId.value) {
      const conv = await api.post(`/projects/${change.value.project.slug}/conversations`, {})
      explainConvId.value = conv.id
    }
    const lastJob = jobs.value[jobs.value.length - 1]
    contextPreview.value = await api.post(`/conversations/${explainConvId.value}/context-preview`, {
      mode: 'explain',
      job_id: lastJob?.id,
      exclude_extract_ids: excludedExtracts.value,
    })
  } catch (e) {
    explain.value = errorText(e)
  }
}

async function explainJob() {
  explain.value = 'Analyse en cours…'
  diagnosis.value = null
  try {
    if (!explainConvId.value) await loadContextPreview()
    const lastJob = jobs.value[jobs.value.length - 1]
    const res = await api.post(`/conversations/${explainConvId.value}/messages`, {
      message: 'Explique-moi ce job',
      mode: 'explain',
      job_id: lastJob?.id,
      exclude_extract_ids: excludedExtracts.value,
    })
    explain.value = res.turn?.reply || res.notice || "L'assistant n'a pas pu répondre."
    diagnosis.value = res.diagnosis || null
    if (res.status === 'unavailable') {
      explain.value = res.notice || explain.value
    }
  } catch (e) {
    explain.value = errorText(e)
  }
}

function toggleExtract(id: number) {
  if (excludedExtracts.value.includes(id)) {
    excludedExtracts.value = excludedExtracts.value.filter(x => x !== id)
  } else {
    excludedExtracts.value = [...excludedExtracts.value, id]
  }
}

async function loadDiagnosticPacks() {
  try {
    diagnosticPacks.value = await api.get(`/changes/${id.value}/diagnostic-packs`)
  } catch {
    diagnosticPacks.value = []
  }
}

async function createDiagnosticPack() {
  diagnosticBusy.value = true
  diagnosticNotice.value = null
  error.value = null
  try {
    const pack = await api.post(`/changes/${id.value}/diagnostic-packs`, { include_summary: true })
    diagnosticNotice.value = `Dossier généré (${pack.event_count} événements, ${pack.evidence_count} preuves). Secrets et hors périmètre exclus.`
    await loadDiagnosticPacks()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    diagnosticBusy.value = false
  }
}

async function downloadDiagnosticPack(packId: string) {
  diagnosticBusy.value = true
  error.value = null
  try {
    const blob = await api.download(`/diagnostic-packs/${packId}/download`)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `diagnostic-${packId}.json`
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    diagnosticBusy.value = false
  }
}

const serviceCard = computed(() => deployment.value?.service_card || service.value?.service_card || null)
// Le serveur dit si le service rattaché est le résultat de la demande (exécution terminée, service objet de
// la demande) ou un simple contexte : l'écran ne le déduit pas.
const result = computed(() => change.value?.result || null)
const serviceIsResult = computed(() => result.value?.object === 'service')
const hostContext = computed(() => (service.value?.role === 'host' ? service.value : null))
const subjectContext = computed(() => (service.value && service.value.role !== 'host' && !serviceIsResult.value ? service.value : null))
// T07 : le motif est en tête de page pour toutes les natures. Quand la ligne de suite le porte déjà comme cause,
// la bannière ne le répète pas.
const causeIsReason = computed(() => !!change.value?.status_line?.cause && change.value.status_line.cause === change.value.reason)
// Même règle que StatePill : « Succès » seulement si aucune étape n'a été simulée (libellé du serveur) et si
// le service résultat est vérifié prêt.
const stateText = computed(() => (
  change.value?.state === 'succeeded' && !change.value?.simulated && serviceIsResult.value && service.value?.service_status && service.value.service_status !== 'ready'
    ? 'Terminé, service non prêt'
    : change.value?.state_label
))
const stepsReal = computed<any[]>(() => change.value?.execution_steps?.real || [])
const stepsSimulated = computed<any[]>(() => change.value?.execution_steps?.simulated || [])
const STEP_STATES: Record<string, string> = { failed: 'échec', skipped: 'non exécutée', running: 'en cours' }
const STEP_LABELS = ['Décrire le besoin', 'Vérifier et soumettre', 'Suivre le résultat']
const stageStep = computed<1 | 2 | 3>(() => (change.value?.stage?.step || 3) as 1 | 2 | 3)
const hostsTitle = computed(() => {
  if (serviceIsResult.value) return 'Résultat par machine'
  return hostContext.value ? "Machines de l'hôte (état actuel)" : 'Machines du service (état actuel)'
})
const itsmTickets = computed(() => change.value?.itsm?.tickets || [])

async function syncItsm() {
  itsmBusy.value = true
  error.value = null
  notice.value = null
  try {
    const res = await api.post(`/changes/${id.value}/itsm/sync`, {})
    notice.value = res.ticket
      ? `Ticket ${res.ticket.external_key} relié (ITSM fictif).`
      : 'Synchronisation ITSM effectuée.'
    await refresh()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    itsmBusy.value = false
  }
}
</script>

<template>
  <div v-if="change">
    <div class="page-head">
      <div>
        <div class="crumbs"><NuxtLink to="/">Accueil</NuxtLink> › <NuxtLink :to="`/projets/${change.project.slug}`">{{ change.project.name }}</NuxtLink> › {{ change.ref }}</div>
        <h1>{{ change.title }} <StatePill :state="change.state" :label="change.state_label" :service-status="serviceIsResult ? service?.service_status : null" :simulated="change.simulated" /></h1>
        <p class="small muted">
          {{ change.kind_label }} ·
          {{ change.environment ? `${change.project.name} / ${change.environment.name}` : '' }}
          <span v-if="change.environment?.is_production" class="badge warn prod-badge">Production</span>
          · demandé par {{ change.created_by }} le {{ dateTime(change.created_at) }}
        </p>
      </div>
      <div class="actions">
        <NuxtLink v-if="can('edit')" class="button" :to="`/projets/${change.project.slug}/nouvelle?change=${change.id}`">{{ label('edit') }}</NuxtLink>
        <NuxtLink v-if="can('submit')" class="button primary" :to="`/projets/${change.project.slug}/nouvelle?change=${change.id}&etape=2`">{{ label('submit') }}</NuxtLink>
        <!-- T10 : pour une livraison, le serveur dit si sa propre simulation est offerte ; jamais celle d'une autre nature. -->
        <button v-if="canSimulate" type="button" :disabled="busy" data-testid="dryrun-run" @click="simulate">{{ change.simulation?.label || 'Simuler à blanc' }}</button>
        <button v-if="can('replan')" type="button" :disabled="busy" @click="replan">{{ label('replan') }}</button>
        <button v-if="can('duplicate')" type="button" :disabled="busy" @click="duplicate">{{ label('duplicate') }}</button>
        <button v-if="can('duplicate')" type="button" :disabled="busy" :aria-expanded="dupOpen" data-testid="duplicate-to" @click="openDuplicateTo">Dupliquer vers…</button>
        <button v-if="can('cancel')" type="button" class="danger" :disabled="busy" @click="cancelChange">{{ label('cancel') }}</button>
        <NuxtLink v-if="change.audit_readable" class="button" :to="`/audit?change=${change.id}`" data-testid="audit-link">Voir dans le journal</NuxtLink>
      </div>
    </div>

    <!-- T07 : où en est la demande, qui doit agir, action suivante. Calculé par le serveur ; n'ouvre aucune action. -->
    <section v-if="change.status_line" class="status-line" :class="change.status_line.tone" aria-labelledby="status-line-title" data-testid="status-line">
      <h2 id="status-line-title" class="sr-only">Suite attendue</h2>
      <dl>
        <div>
          <dt>Où en est la demande</dt>
          <dd data-testid="status-where">
            <strong>{{ change.status_line.where }}</strong>
            <span v-if="change.status_line.detail" class="small" data-testid="status-detail"> — {{ change.status_line.detail }}</span>
          </dd>
        </div>
        <div v-if="change.status_line.cause">
          <dt>Cause</dt>
          <dd><span :data-testid="causeIsReason ? 'change-reason' : 'status-cause'" :role="change.status_line.tone === 'bad' ? 'alert' : undefined">{{ change.status_line.cause }}</span></dd>
        </div>
        <div>
          <dt>Qui doit agir</dt>
          <dd data-testid="status-who">
            {{ change.status_line.who }}<template v-if="change.status_line.who_names?.length"> ({{ change.status_line.who_names.join(', ') }})</template>
            <span v-if="change.status_line.you" class="badge info" data-testid="status-you">C'est à vous</span>
          </dd>
        </div>
        <div>
          <dt>Action suivante</dt>
          <dd data-testid="status-next">{{ change.status_line.next }}</dd>
        </div>
      </dl>
    </section>

    <!-- Parcours « Déployer une application » : le déploiement présenté à l'approbateur, puis son exécution
         et ce qui a réellement été vérifié. Lecture seule : les actions restent celles de la page. -->
    <DeploymentBrief v-if="change.deployment_brief" :brief="change.deployment_brief" />

    <!-- T08 : la décision d'approbation, visible en permanence. Lecture seule : décider reste « Votre décision ». -->
    <section v-if="change.decisions" class="decisions" aria-labelledby="decisions-title" data-testid="decisions">
      <h2 id="decisions-title">Décision d'approbation</h2>
      <p v-if="change.decisions.empty" class="small muted" data-testid="decision-empty">{{ change.decisions.empty }}</p>
      <article
        v-for="(d, i) in change.decisions.items" :key="d.id" class="decision" :class="{ past: Number(i) > 0 }"
        :aria-label="`${d.subject_label} ${d.decision_label.toLowerCase()} par ${d.by}`" data-testid="decision-item"
      >
        <p v-if="Number(i) === 1" class="small muted decision-past-title">Décisions précédentes</p>
        <dl>
          <div>
            <dt>Décision</dt>
            <dd>
              <span class="badge" :class="d.decision === 'approved' ? 'ok' : 'bad'" data-testid="decision-verdict">{{ d.decision_label }}</span>
              <span class="small"> {{ d.subject_label }}</span>
            </dd>
          </div>
          <div>
            <dt>Par</dt>
            <dd data-testid="decision-by">{{ d.by }}</dd>
          </div>
          <div>
            <dt>Date et heure</dt>
            <dd><time :datetime="d.at" data-testid="decision-at">{{ dateTimeLong(d.at) }}</time></dd>
          </div>
          <div>
            <dt>Commentaire</dt>
            <dd data-testid="decision-comment">
              <template v-if="d.comment">« {{ d.comment }} »</template>
              <span v-else class="muted">Aucun commentaire</span>
            </dd>
          </div>
          <div class="two">
            <dt>Contenu concerné</dt>
            <dd data-testid="decision-about">
              {{ d.about }} · empreinte du dossier d'exécution
              <span class="mono" :title="d.digest" data-testid="decision-digest">{{ d.digest.slice(0, 16) }}</span>
            </dd>
          </div>
          <div class="wide">
            <dt>Validité</dt>
            <dd data-testid="decision-validity">
              <span class="badge" :class="d.validity.tone" data-testid="decision-validity-label">{{ d.validity.label }}</span>
              <span class="small"> {{ d.validity.detail }}</span>
            </dd>
          </div>
        </dl>
      </article>
    </section>

    <form v-if="dupOpen" class="card dup-to" data-testid="duplicate-to-form" @submit.prevent="duplicateTo">
      <p class="small muted">Même besoin pour un autre environnement du projet : Rackloom recalcule toute la technique pour lui.</p>
      <div class="actions">
        <label for="dup-to-env" class="sr-only">Environnement cible</label>
        <select id="dup-to-env" v-model="dupTarget" data-testid="duplicate-to-env">
          <option v-for="e in dupEnvs" :key="e.slug" :value="e.slug">{{ e.name }}{{ e.is_production ? ' (production)' : '' }}</option>
        </select>
        <label v-if="dupProd" class="check"><input v-model="dupConfirm" type="checkbox" data-testid="duplicate-to-confirm"> Je demande explicitement la production</label>
        <button type="submit" class="primary" :disabled="busy || !dupTarget || (dupProd && !dupConfirm)" data-testid="duplicate-to-go">Dupliquer</button>
      </div>
    </form>

    <p v-if="change.simulation && !change.simulation.available && change.simulation.reason" class="small muted" data-testid="dryrun-unavailable">{{ change.simulation.reason }}</p>
    <DryRunReport v-if="dryRun" :result="dryRun" :project="change.project.slug" />

    <StepIndicator :current="stageStep" />
    <div v-if="error" class="banner bad" role="alert" data-testid="error">{{ error }}</div>
    <div v-if="notice" class="banner info" role="status">{{ notice }}</div>
    <div v-if="stream.ended.value" class="banner warn" role="status">Session terminée : le suivi en direct est interrompu. Reconnectez-vous.</div>
    <div v-if="change.environment_freeze" class="banner warn" role="status" data-testid="freeze-banner">
      <strong>Environnement {{ change.environment?.name }} gelé</strong> depuis le {{ dateTime(change.environment_freeze.frozen_at) }}
      par {{ change.environment_freeze.frozen_by }} : « {{ change.environment_freeze.reason }} ».
      Aucun job d'écriture ne démarre pendant le gel, même déjà approuvé ; un job déjà envoyé au fournisseur continue et son état réel s'affiche ci-dessous.
      La lecture et le diagnostic restent disponibles.
    </div>

    <div
      v-if="change.reason && !causeIsReason && !(change.state === 'succeeded' && serviceIsResult)"
      class="banner"
      :class="change.reason_tone"
      :role="change.reason_tone === 'bad' ? 'alert' : 'status'"
      data-testid="change-reason"
    >{{ change.reason }}</div>

    <section class="card" aria-labelledby="summary-title" data-testid="change-summary">
      <h2 id="summary-title">Cette demande</h2>
      <dl class="kv">
        <dt>Nature</dt>
        <dd data-testid="change-kind">{{ change.kind_label }}</dd>
        <dt>Projet</dt>
        <dd data-testid="change-project">{{ change.project.name }}</dd>
        <dt>Environnement</dt>
        <dd data-testid="change-environment">
          {{ change.environment?.name || 'Pas encore déterminé' }}
          <span v-if="change.environment?.is_production" class="badge warn prod-badge">Production</span>
        </dd>
        <dt>Objet concerné</dt>
        <dd data-testid="change-subject">
          <template v-if="change.subject">
            {{ change.subject.type_label }} :
            <NuxtLink v-if="change.subject.app" :to="`/projets/${change.project.slug}/applications/${change.subject.app}`">{{ change.subject.label }}</NuxtLink>
            <NuxtLink v-else-if="change.subject.deployment_id" :to="`/deployments/${change.subject.deployment_id}`">{{ change.subject.label }}</NuxtLink>
            <template v-else>{{ change.subject.label }}</template>
          </template>
          <template v-else>Pas encore précisé</template>
        </dd>
        <template v-if="hostContext">
          <dt>Hôte</dt>
          <dd data-testid="change-host-context">
            <NuxtLink :to="`/deployments/${hostContext.id}`">{{ change.subject?.host_label || hostContext.template.title }}</NuxtLink>
            · état actuel de l'hôte : {{ hostContext.service_status_label }}
            <span v-if="hostContext.service_checked_at" class="muted">(vérifié le {{ dateTime(hostContext.service_checked_at) }})</span>
            <div class="small muted">Contexte : l'état de l'hôte n'est pas le résultat de cette demande.</div>
          </dd>
        </template>
        <template v-else-if="subjectContext">
          <dt>État actuel du service</dt>
          <dd data-testid="change-service-context">
            {{ subjectContext.service_status_label }}
            <span v-if="subjectContext.service_checked_at" class="muted">(vérifié le {{ dateTime(subjectContext.service_checked_at) }})</span>
            <div class="small muted">Contexte : le résultat de cette demande s'affichera une fois l'exécution terminée.</div>
          </dd>
        </template>
        <dt>État</dt>
        <dd>{{ stateText }}</dd>
        <dt>Étape atteinte</dt>
        <dd data-testid="change-stage">
          {{ stageStep }}. {{ STEP_LABELS[stageStep - 1] }}<template v-if="change.stage && change.stage.label !== STEP_LABELS[stageStep - 1]"> · {{ change.stage.label }}</template>
          <span v-if="change.stage?.stopped" class="muted"> (demande annulée à cette étape)</span>
        </dd>
      </dl>
    </section>

    <!-- T09 : une livraison n'a pas de besoin saisi ; ses informations sont rangées par origine réelle. -->
    <DeliveryRequest v-if="change.delivery_request" :request="change.delivery_request" />

    <!-- F57 : fiche service — état observé + contrôles de santé, jamais le seul succès d'un job. Affichée
         seulement comme résultat : exécution terminée et service objet de la demande. -->
    <template v-if="serviceIsResult">
      <div v-if="serviceCard" data-testid="service-result">
        <ServiceCard :card="serviceCard" />
        <p v-if="change.state === 'succeeded' && change.simulated" class="small muted" style="margin-top: 0.35rem" data-testid="change-simulated-note">
          Terminé (simulé) — au moins une étape a été simulée : ce n'est pas une réussite réelle. L'état du service ci-dessus est celui observé.
        </p>
        <p v-else-if="change.state === 'succeeded' && serviceCard.status === 'ready'" class="small muted" style="margin-top: 0.35rem" data-testid="change-success-note">
          Succès — service prêt
        </p>
        <p v-else-if="change.state === 'partially_succeeded'" class="small muted" style="margin-top: 0.35rem">
          Demande en succès partiel : le service n'est pas prêt.
        </p>
      </div>
      <div v-else-if="service" class="result" :class="SERVICE_TONE[service.service_status] || 'neutral'" data-testid="service-result">
        <div class="big">Service : {{ service.service_status_label }}</div>
        <div class="small">{{ service.service_reason || 'Pas encore vérifié.' }}</div>
      </div>
    </template>
    <div v-else-if="result" class="result" :class="result.tone" data-testid="change-outcome">
      <div>
        <div class="big">{{ result.title }} : {{ result.label }}</div>
        <div v-if="result.simulated" class="small">Étapes simulées : rien n'a été modifié sur l'infrastructure.</div>
      </div>
    </div>

    <!-- T02 : étapes réelles et étapes simulées présentées séparément (classement du serveur). -->
    <section v-if="stepsReal.length || stepsSimulated.length" class="card" aria-labelledby="steps-split-title" data-testid="execution-steps">
      <h2 id="steps-split-title">Étapes réelles et étapes simulées</h2>
      <p v-if="change.execution_steps.simulated_note" class="banner warn small" role="status" data-testid="steps-simulated-note">
        {{ change.execution_steps.simulated_note }}
        <template v-if="finished"> Cette demande ne peut donc pas être classée « Succès ».</template>
      </p>
      <div class="grid-2">
        <div>
          <h3>Étapes réelles ({{ stepsReal.length }})</h3>
          <p v-if="!stepsReal.length" class="empty">Aucune étape réelle.</p>
          <ul v-else class="small" data-testid="steps-real">
            <li v-for="(s, i) in stepsReal" :key="`r-${i}`">
              <span :class="{ 'field-error': s.state === 'failed' }">{{ s.name }}</span>
              <span v-if="STEP_STATES[s.state]" class="muted"> ({{ STEP_STATES[s.state] }})</span>
              <span class="muted"> · {{ s.job_label }}</span>
            </li>
          </ul>
        </div>
        <div>
          <h3>Étapes simulées ({{ stepsSimulated.length }})</h3>
          <p v-if="!stepsSimulated.length" class="empty">Aucune étape simulée.</p>
          <ul v-else class="small" data-testid="steps-simulated">
            <li v-for="(s, i) in stepsSimulated" :key="`s-${i}`">
              <span :class="{ 'field-error': s.state === 'failed' }">{{ s.name }}</span> <SimBadge />
              <span v-if="STEP_STATES[s.state]" class="muted"> ({{ STEP_STATES[s.state] }})</span>
              <span class="muted"> · {{ s.job_label }}</span>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <section class="card" aria-labelledby="itsm-title" data-testid="itsm-panel">
      <div class="field-head">
        <h2 id="itsm-title">Ticket ITSM</h2>
        <button type="button" :disabled="busy || itsmBusy" data-testid="itsm-sync" @click="syncItsm">
          {{ itsmTickets.length ? 'Mettre à jour' : 'Relier un ticket' }}
        </button>
      </div>
      <p class="small muted">
        Les notifications pointent vers cette page authentifiée. Répondre à une notification ne peut pas approuver le changement.
        <SimBadge v-if="change.itsm?.simulated !== false" label="ITSM fictif" />
      </p>
      <p v-if="!itsmTickets.length" class="empty" data-testid="itsm-empty">Aucun ticket relié.</p>
      <ul v-else class="small" data-testid="itsm-tickets">
        <li v-for="t in itsmTickets" :key="t.id">
          <strong>{{ t.external_key }}</strong>
          <span class="badge">{{ t.status_label || 'État inconnu' }}</span>
          · {{ t.title }}
          <span class="muted"> · {{ t.external_ticket_id }}</span>
        </li>
      </ul>
    </section>

    <div class="grid-main">
      <div>
        <PlanPanel v-if="change.plan" :plan="change.plan">
          <div v-if="can('approve') || can('reject')" class="card" style="margin-top: 1rem; background: var(--surface-2)" data-testid="approval">
            <h3>Votre décision</h3>
            <p class="small">Vous approuvez exactement ce plan et cette empreinte. Une nouvelle version du besoin révoquerait l'approbation.</p>
            <p v-if="change.environment_freeze && !can('approve')" class="small field-error" data-testid="approval-frozen">Approbation suspendue pendant le gel de l'environnement ; le refus reste possible.</p>
            <label for="approval-comment">Commentaire <span class="muted small">(obligatoire pour un refus)</span></label>
            <textarea id="approval-comment" v-model="comment" maxlength="1000" />
            <div class="actions" style="margin-top: 0.5rem">
              <button v-if="can('approve')" type="button" class="primary" :disabled="busy" data-testid="approve" @click="decide('approved')">{{ label('approve') }}</button>
              <button v-if="can('reject')" type="button" class="danger" :disabled="busy || !comment.trim()" @click="decide('rejected')">{{ label('reject') }}</button>
            </div>
          </div>
          <p v-else-if="change.state === 'plan_ready'" class="banner info small" data-testid="awaiting-approval">
            <template v-if="change.environment_freeze">Approbation suspendue : l'environnement est gelé.</template>
            <template v-else>En attente d'approbation par {{ change.revision?.summary?.approval }}.</template>
          </p>
        </PlanPanel>

        <SchedulePanel v-if="change.environment" :change-id="id" :project="change.project.slug" :state="change.state" />

        <AppReleasePanel v-if="change.kind === 'app_deploy'" :change-id="id" />
        <AccessApplyPanel v-if="change.kind === 'access_apply'" :change-id="id" />

        <section v-if="change.pending_retry" class="card" data-testid="pending-retry">
          <h2>Reprise de la configuration demandée</h2>
          <p class="small">Hôtes concernés : {{ change.pending_retry.host_ids.length }} · demandée le {{ dateTime(change.pending_retry.requested_at) }}</p>
          <template v-if="can('approve_retry') || can('reject_retry')">
            <p v-if="change.environment_freeze && !can('approve_retry')" class="small field-error">Approbation suspendue pendant le gel de l'environnement ; le refus reste possible.</p>
            <label for="retry-comment">Commentaire</label>
            <textarea id="retry-comment" v-model="comment" maxlength="1000" />
            <div class="actions" style="margin-top: 0.5rem">
              <button v-if="can('approve_retry')" type="button" class="primary" :disabled="busy" @click="decideRetry('approved')">{{ label('approve_retry') }}</button>
              <button v-if="can('reject_retry')" type="button" class="danger" :disabled="busy" @click="decideRetry('rejected')">{{ label('reject_retry') }}</button>
            </div>
          </template>
          <p v-else class="small muted">{{ change.environment_freeze ? "Approbation suspendue : l'environnement est gelé." : "En attente d'un approbateur." }}</p>
        </section>

        <div v-if="can('request_retry')" class="banner warn">
          VM créée, configuration incomplète.
          <button type="button" class="primary" :disabled="busy" style="margin-left: 0.5rem" @click="requestRetry">{{ label('request_retry') }}</button>
        </div>

        <!-- F05 : capacité et provenance restent visibles une fois le plan prêt (plan.details). -->
        <PlanDetails
          v-if="change.plan?.details || change.revision?.details"
          :details="change.plan?.details || change.revision.details"
        />

        <section v-if="deployment" class="card" aria-labelledby="hosts-title" data-testid="hosts">
          <div class="field-head">
            <h2 id="hosts-title">{{ hostsTitle }}</h2>
            <button v-if="deployment.allowed_actions?.some((a: any) => a.action === 'modify')" type="button" :disabled="busy" data-testid="modify" @click="modify">Modifier ce déploiement</button>
          </div>
          <p v-if="!deployment.hosts.length" class="empty">Aucune machine enrôlée pour l'instant.</p>
          <div v-else class="table-scroll">
            <table>
              <thead><tr><th scope="col">Machine</th><th scope="col">Déploiement</th><th scope="col">Santé</th></tr></thead>
              <tbody>
                <tr v-for="h in deployment.hosts" :key="h.id">
                  <td><NuxtLink :to="`/machines/${h.id}`">{{ h.name }}</NuxtLink></td>
                  <td>{{ h.deployment_state_label || h.deployment_state }}</td>
                  <td><span class="badge" :class="h.health.state === 'healthy' ? 'ok' : h.health.state === 'error' ? 'bad' : 'warn'">{{ h.health.label }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="deployment.service_checks?.length" style="margin-top: 0.75rem">
            <h3>Contrôles de santé</h3>
            <ul class="small">
              <template v-for="hc in deployment.service_checks" :key="hc.host">
                <li v-for="c in hc.checks" :key="`${hc.host}-${c.type}`">
                  <span class="badge" :class="c.ok ? 'ok' : 'bad'">{{ c.ok ? 'OK' : 'KO' }}</span> {{ hc.host }} · {{ c.label || 'Contrôle de santé' }} : {{ c.evidence }}
                </li>
                <li v-if="hc.reason && !hc.checks.length">{{ hc.host }} : {{ hc.reason }}</li>
              </template>
            </ul>
          </div>
        </section>

        <JobList :jobs="jobs" :can-cancel="can('cancel_job')" @cancel="cancelJob" />
      </div>
      <div>
        <DeliveryEstimate :estimate="estimate" />
        <HandoffPanel :change-id="id" />
        <IntakeTrace :change-id="id" />
        <EventTimeline :events="events" :live="stream.connected.value && !finished" />
        <section class="card" data-testid="diagnostic-pack" aria-labelledby="diag-title">
          <h2 id="diag-title">Dossier de diagnostic</h2>
          <p class="small muted">
            Export filtré (période, symptômes, preuves, événements, données manquantes).
            Les secrets et les données hors périmètre n'y figurent pas. Droits revérifiés au téléchargement.
          </p>
          <div class="actions" style="margin-bottom: 0.75rem">
            <button type="button" class="primary" data-testid="create-diagnostic" :disabled="diagnosticBusy" @click="createDiagnosticPack">
              Générer un dossier
            </button>
          </div>
          <p v-if="diagnosticNotice" class="banner info small" role="status" data-testid="diagnostic-notice">{{ diagnosticNotice }}</p>
          <ul v-if="diagnosticPacks.length" class="small" data-testid="diagnostic-list">
            <li v-for="p in diagnosticPacks" :key="p.id" :data-testid="`diagnostic-item-${p.id}`">
              {{ dateTime(p.created_at) }} · {{ p.event_count }} évén. · {{ p.evidence_count }} preuves
              <button type="button" :disabled="diagnosticBusy" data-testid="download-diagnostic" @click="downloadDiagnosticPack(p.id)">
                Télécharger
              </button>
            </li>
          </ul>
          <p v-else class="small muted">Aucun dossier généré pour cette demande.</p>
        </section>
        <section v-if="jobs.length" class="card" data-testid="job-explain">
          <h2>Comprendre ce job</h2>
          <p class="small muted">L'assistant explique à partir des événements et des runbooks approuvés. Il ne relance ni n'approuve rien.</p>
          <div class="actions" style="margin-bottom: 0.75rem">
            <button type="button" data-testid="preview-context" @click="loadContextPreview">Aperçu du contexte</button>
            <button type="button" class="primary" data-testid="explain-job" @click="explainJob">Expliquer avec l'assistant</button>
          </div>
          <div v-if="contextPreview" class="small" data-testid="context-preview" style="margin-bottom: 0.75rem">
            <strong>Aperçu du contexte (filtré)</strong>
            <p class="muted">{{ contextPreview.note }}</p>
            <ul>
              <li v-for="ex in contextPreview.extracts" :key="ex.id">
                <label>
                  <input type="checkbox" :checked="!excludedExtracts.includes(ex.id)" @change="toggleExtract(ex.id)" />
                  [{{ ex.source }}] {{ ex.text }}
                </label>
              </li>
            </ul>
          </div>
          <p v-if="explain" class="small" style="white-space: pre-wrap" data-testid="explain-reply">{{ explain }}</p>
          <div v-if="diagnosis" class="small" data-testid="diagnosis" style="margin-top: 0.75rem">
            <p v-if="diagnosis.runbooks?.length">
              Runbooks :
              <span v-for="rb in diagnosis.runbooks" :key="`${rb.slug}@${rb.version}`" class="badge">{{ rb.slug }}@{{ rb.version }}</span>
            </p>
            <p><strong>Faits observés</strong></p>
            <ul>
              <li v-for="f in diagnosis.facts" :key="f.event_id">{{ f.at }} — {{ f.text }}</li>
            </ul>
            <p><strong>Hypothèses</strong> (non exécutables)</p>
            <ul>
              <li v-for="(h, i) in diagnosis.hypotheses" :key="i">{{ h.text }}</li>
            </ul>
            <p v-if="diagnosis.remediation" data-testid="remediation-draft">
              {{ diagnosis.remediation.note }}
            </p>
          </div>
        </section>
      </div>
    </div>
  </div>
  <div v-else>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
    <p v-else class="empty">Chargement…</p>
  </div>
</template>
