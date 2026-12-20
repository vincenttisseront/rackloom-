<script setup lang="ts">
import type { RackloomEvent } from '~/composables/useEventStream'

const props = defineProps<{ events: RackloomEvent[]; live?: boolean }>()

const SOURCE_LABELS: Record<string, string> = {
  request: 'demande',
  approval: 'approbation',
  admission: 'admission',
  job: 'job',
  terraform: 'Terraform',
  ansible: 'Ansible',
  vcenter: 'vCenter',
  verification: 'vérification',
  chat: 'assistant',
  system: 'système',
}

function sourceLabel(source: string): string {
  return SOURCE_LABELS[source] || source
}

// T06 : aucun code interne à l'écran. Les libellés viennent du serveur ; à défaut, une phrase générique.
function text(e: RackloomEvent): string {
  const d = e.data || {}
  const job = e.job_label || JOB_LABELS[d.kind] || "Étape d'exécution"
  switch (e.type) {
    case 'change.created': return `Demande ${d.ref} créée`
    case 'change.state': return `${d.label || 'Changement d’état'}${d.message ? ` : ${d.message}` : ''}`
    case 'approval.decided': {
      const verb = d.decision === 'rejected' ? 'refusée' : 'approuvée'
      return d.kind === 'retry'
        ? `Reprise ${verb}${d.by ? ` par ${d.by}` : ''}`
        : `Plan ${verb === 'refusée' ? 'refusé' : 'approuvé'}${d.by ? ` par ${d.by}` : ''}`
    }
    case 'job.queued': return `${d.label || job} : en file`
    case 'job.step': return `${d.step}${d.state === 'failed' ? ' — échec' : ''}${d.reason ? ` (${d.reason})` : ''}`
    case 'job.failed': return `${job} : échec${d.message ? ` — ${d.message}` : ''}`
    case 'job.blocked': return `${job} : bloqué ${d.stage === 'dispatch' ? "avant l'envoi au fournisseur" : "à l'admission"}${d.message ? ` — ${d.message}` : ''}`
    case 'environment.frozen': return `Environnement ${d.environment} gelé par ${d.by} : « ${d.reason} »`
    case 'environment.unfrozen': return `Environnement ${d.environment} dégelé par ${d.by} : « ${d.reason} »`
    case 'calendar.freeze_added': return `Gel calendaire : « ${d.reason || 'période planifiée'} »`
    case 'calendar.window_added': return 'Fenêtre de maintenance ajoutée'
    case 'job.uncertain': return `${job} : résultat incertain, réconciliation requise`
    case 'job.requeued': return `${job} : remis en file`
    case 'job.cancel_requested': return 'Annulation demandée (non garantie)'
    case 'job.cancel_signalled': return "Signal d'annulation transmis au runner"
    case 'execution.applied': return 'Plan approuvé appliqué'
    case 'deployment.service_status': return `État du service : ${d.label || 'à vérifier'}${d.reason ? ` — ${d.reason}` : ''}`
    case 'retry.requested': return 'Reprise de la configuration demandée'
    case 'change.superseded': return 'Nouvelle version du besoin : approbation précédente révoquée'
    case 'review.solicited': return `Revue sollicitée sur la version ${d.version_no}${d.focus ? ` (${d.focus})` : ''}`
    case 'review.replied': return `Réponse de revue reçue (version ${d.version_no})`
    default: return d.label || d.message || e.label || 'Événement enregistré'
  }
}
</script>

<template>
  <section class="card" aria-labelledby="timeline-title">
    <div class="field-head">
      <h2 id="timeline-title">Chronologie</h2>
      <span v-if="props.live" class="badge ok" title="Mise à jour en direct" data-testid="timeline-live">En direct</span>
    </div>
    <p v-if="!props.events.length" class="empty">Aucun événement pour l'instant.</p>
    <ol class="timeline" aria-live="polite" data-testid="timeline">
      <li v-for="e in props.events" :key="e.id" :data-event-id="e.id" :data-source="e.source" data-testid="timeline-item">
        <!-- T08 : la date complète, pas seulement l'heure (une demande peut durer plusieurs jours). -->
        <time :datetime="e.occurred_at" :title="dateTimeLong(e.occurred_at)" data-testid="timeline-time">
          <span data-testid="timeline-date">{{ dateShort(e.occurred_at) }}</span>
          <span>{{ time(e.occurred_at) }}</span>
        </time>
        <div>
          <span :class="{ 'field-error': e.severity === 'error' }">{{ text(e) }}</span>
          <SimBadge v-if="e.data?.simulated" />
          <span class="muted small" data-testid="timeline-source"> · {{ sourceLabel(e.source) }}</span>
        </div>
      </li>
    </ol>
    <p class="small muted">Dates et heures de Paris. Sources corrélées sous le même changement.</p>
  </section>
</template>
