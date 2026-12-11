<script setup lang="ts">
// Étapes d'un assistant guidé : l'étape courante, celles faites et celles à venir. Purement visuel :
// chaque étape est revalidée par le serveur à l'enregistrement.
const props = defineProps<{ steps: { id: string; title: string }[]; current: number; label?: string }>()
const emit = defineEmits<{ go: [index: number] }>()
</script>

<template>
  <ol class="steps wizard-steps" :aria-label="props.label || 'Étapes'">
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
        <span>{{ s.title }}</span>
      </button>
    </li>
  </ol>
</template>

<style scoped>
.step-btn { all: unset; display: flex; align-items: center; gap: 0.6rem; cursor: pointer; width: 100%; }
.step-btn:disabled { cursor: default; }
.wizard-steps { flex-wrap: wrap; }
@media (max-width: 760px) {
  .wizard-steps li { flex: 1 1 100%; border-left: 1px solid var(--border) !important; border-radius: 0 !important; }
  .wizard-steps li + li { border-top: none; }
}
.step-btn:focus-visible { outline: 2px solid var(--primary); outline-offset: 2px; border-radius: 4px; }
</style>
