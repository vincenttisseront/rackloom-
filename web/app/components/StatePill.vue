<script setup lang="ts">
const props = defineProps<{ state: string; label: string; serviceStatus?: string | null; simulated?: boolean }>()
// Aucun faux succès : « Succès » seulement si le service est vérifié prêt et si aucune étape n'a été simulée
// (le libellé « Terminé (simulé) » vient du serveur).
const tone = computed(() => {
  if (props.state === 'succeeded' && props.simulated) return 'sim'
  if (props.state === 'succeeded' && props.serviceStatus && props.serviceStatus !== 'ready') return 'warn'
  return CHANGE_TONE[props.state] || 'neutral'
})
const text = computed(() => {
  if (props.state === 'succeeded' && props.simulated) return props.label
  if (props.state === 'succeeded' && props.serviceStatus && props.serviceStatus !== 'ready') return 'Terminé, service non prêt'
  return props.label
})
</script>

<template>
  <span class="badge" :class="tone" data-testid="change-state">{{ text }}</span>
</template>
