<script setup lang="ts">
// Étapes d'un assistant guidé : l'étape courante, celles faites et celles à venir. Purement visuel :
// chaque étape est revalidée par le serveur à l'enregistrement.
const props = defineProps<{ steps: { id: string; title: string }[]; current: number; label?: string }>()
const emit = defineEmits<{ go: [index: number] }>()
</script>

<template>
  <ol class="steps wizard-steps" :class="{ many: props.steps.length > 3 }" :aria-label="props.label || 'Étapes'">
    <li
      v-for="(s, i) in props.steps"
      :key="s.id"
      :class="{ current: i === props.current, done: i < props.current }"
      :aria-current="i === props.current ? 'step' : undefined"
    >
      <button
        type="button"
        class="step-btn"
        :disabled="i > props.current"
        :data-testid="`wizard-step-${s.id}`"
        @click="emit('go', i)"
      >
        <span class="num" aria-hidden="true">{{ i < props.current ? '✓' : i + 1 }}</span>
        <span class="step-title">{{ s.title }}</span>
      </button>
    </li>
  </ol>
</template>

<style scoped>
.step-btn { all: unset; display: flex; align-items: center; gap: 0.6rem; cursor: pointer; width: 100%; }
.step-btn:disabled { cursor: default; }
.wizard-steps { container-type: inline-size; }
.step-title { min-width: 0; }
li { position: relative; }
/* Colonne étroite ou téléphone : les étapes restent sur une ligne ; seule l'étape courante garde son
   titre visible, les autres gardent leur numéro (le titre reste lu par les lecteurs d'écran). */
@container (max-width: 26rem) {
  li { min-width: 0; }
  li:not(.current) { flex: 0 0 auto; padding-inline: 0.5rem; }
  li:not(.current) .step-title { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; }
  li.current .step-title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
}
@container (max-width: 46rem) {
  .many li { min-width: 0; }
  .many li:not(.current) { flex: 0 0 auto; padding-inline: 0.5rem; }
  .many li:not(.current) .step-title { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; }
  .many li.current .step-title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
}
.step-btn:focus-visible { outline: 2px solid var(--primary); outline-offset: 2px; border-radius: 4px; }
</style>
