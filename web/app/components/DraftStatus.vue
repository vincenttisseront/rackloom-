<script setup lang="ts">
// Mention discrète « Brouillon enregistré à 14:02 » sous l'assistant.
const props = defineProps<{ draft: ReturnType<typeof useDraft> }>()
const d = props.draft
</script>

<template>
  <span v-if="d.state.value === 'saving'" class="draft-saved" aria-live="polite">Enregistrement du brouillon…</span>
  <span v-else-if="d.savedAt.value" class="draft-saved" aria-live="polite" data-testid="draft-saved">
    Brouillon enregistré à {{ time(d.savedAt.value) }}, repris sur vos autres appareils
  </span>
</template>
