<script setup lang="ts">
// Traçabilité du cadrage (ADR-0022) : fiche et grille figées à la soumission, puis, côte à côte,
// ce que l'assistant a proposé et ce que l'humain a enregistré. Une proposition n'est jamais une décision.
const props = defineProps<{ changeId: string }>()
const api = useApi()
const trace = ref<any | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    trace.value = await api.get(`/changes/${props.changeId}/intake-trace`)
  } catch (e) {
    error.value = errorText(e)
  }
})
const last = computed(() => trace.value?.submissions?.[trace.value.submissions.length - 1] || null)
</script>

<template>
  <section class="card" aria-labelledby="trace-title" data-testid="intake-trace">
    <h2 id="trace-title">Traçabilité du cadrage</h2>
    <p v-if="error" class="small muted">{{ error }}</p>
    <template v-else-if="trace">
      <p v-if="last" class="small" data-testid="trace-submission">
        Soumise avec la fiche projet
        <strong>{{ last.context_version ? `version ${last.context_version}` : 'non publiée' }}</strong>
        <template v-if="last.suite"> et les questions <span class="mono">{{ last.suite.slug }}@{{ last.suite.version }}</span></template>.
        <span v-if="last.readiness" class="badge" :class="last.readiness.ready ? 'ok' : 'warn'">
          {{ last.readiness.ready ? 'prêt à déployer' : `${last.readiness.blocking_count} point(s) ouvert(s)` }}
        </span>
      </p>
      <p v-else class="small muted">Pas encore soumise.</p>
      <h3 class="small">Valeurs enregistrées</h3>
      <p v-if="!trace.decisions.length" class="empty">Aucune valeur.</p>
      <div v-else class="table-scroll">
        <table data-testid="trace-decisions">
          <thead>
            <tr><th scope="col">Champ</th><th scope="col">Valeur</th><th scope="col">Proposé par l’IA</th><th scope="col">Origine</th></tr>
          </thead>
          <tbody>
            <tr v-for="d in trace.decisions" :key="d.field">
              <td class="mono small">{{ d.field }}</td>
              <td>{{ d.value }}</td>
              <td>{{ d.proposed }}</td>
              <td class="small">{{ d.origin }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <details v-if="trace.conversation.length" data-testid="trace-conversation">
        <summary class="small">Conversation ({{ trace.conversation.length }} messages)</summary>
        <ul class="small">
          <li v-for="(t, i) in trace.conversation" :key="i">
            <strong>{{ t.role }}</strong> · {{ t.at }}<span v-if="t.outcome && t.outcome !== 'ok'"> · {{ t.outcome }}</span> : {{ t.text }}
            <span v-if="t.proposals.length" class="muted"> — propose {{ t.proposals.join(', ') }}</span>
          </li>
        </ul>
      </details>
    </template>
  </section>
</template>
