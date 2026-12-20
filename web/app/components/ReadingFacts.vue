<script setup lang="ts">
// T04 : ce que vaut une lecture du parc, tel que le serveur l'a jugé. Date, source, niveau de preuve et
// fraîcheur sont affichés séparément ; rien n'est recalculé ici.
defineProps<{ reading: any; testid?: string }>()
</script>

<template>
  <dl v-if="reading" class="reading small" :data-testid="testid">
    <div><dt>Lu le</dt><dd>{{ reading.read_at ? dateTime(reading.read_at) : 'jamais' }}</dd></div>
    <div><dt>Source</dt><dd>{{ reading.source_label }}</dd></div>
    <div><dt>Preuve</dt><dd>{{ reading.proof_label }}</dd></div>
    <div><dt>Fraîcheur</dt><dd>{{ reading.freshness_label }}<template v-if="reading.stale_since"> depuis le {{ dateTime(reading.stale_since) }}</template></dd></div>
    <div v-if="reading.reason" class="why"><dt>Motif</dt><dd>{{ reading.reason }}</dd></div>
  </dl>
</template>

<style scoped>
.reading { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 0.1rem 0.5rem; margin: 0.3rem 0 0; color: var(--muted); }
.reading div { display: contents; }
.reading dt { font-weight: 500; }
.reading dd { margin: 0; }
</style>
