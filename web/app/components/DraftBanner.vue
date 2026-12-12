<script setup lang="ts">
// Bandeau de reprise d'un brouillon (ADR-0023, évolution n° 1) et état de l'enregistrement automatique.
const props = defineProps<{ draft: ReturnType<typeof useDraft>; steps?: { title: string }[] }>()
const d = props.draft
const stepTitle = computed(() => {
  const p = d.pending.value
  return p && props.steps?.[p.step] ? props.steps[p.step]!.title : null
})
</script>

<template>
  <div v-if="d.pending.value" class="banner info draft-banner" role="status" data-testid="draft-banner">
    <span>
      Brouillon enregistré le {{ dateTime(d.pending.value.updated_at) }}<template v-if="d.pending.value.device"> ({{ d.pending.value.device }})</template><template v-if="stepTitle">, à l’étape « {{ stepTitle }} »</template>.
      Il n’a aucune valeur tant qu’il n’est pas publié.
    </span>
    <span class="actions">
      <button type="button" class="primary small-btn" data-testid="draft-resume" @click="d.resume()">Reprendre</button>
      <button type="button" class="small-btn" data-testid="draft-discard" @click="d.discard()">Repartir de l’état publié</button>
    </span>
  </div>
  <p v-else-if="d.message.value" class="small bad-text" role="status" data-testid="draft-error">{{ d.message.value }}</p>
</template>
