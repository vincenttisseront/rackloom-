<script setup lang="ts">
// Onglets d'une page objet (motif ARIA « tabs ») : flèches gauche/droite, Début et Fin déplacent le focus et
// changent d'onglet. Chaque panneau porte role="tabpanel", id `panel-<id>` et aria-labelledby `tab-<id>`.
const props = defineProps<{
  tabs: { id: string; label: string; count?: number | null; tone?: string | null }[]
  modelValue: string
  label: string
}>()
const emit = defineEmits<{ 'update:modelValue': [id: string] }>()
const list = ref<HTMLElement | null>(null)

function select(i: number) {
  const t = props.tabs[(i + props.tabs.length) % props.tabs.length]
  if (!t) return
  emit('update:modelValue', t.id)
  nextTick(() => list.value?.querySelector<HTMLElement>(`#tab-${t.id}`)?.focus())
}

function onKey(e: KeyboardEvent) {
  const i = props.tabs.findIndex(t => t.id === props.modelValue)
  if (e.key === 'ArrowRight') select(i + 1)
  else if (e.key === 'ArrowLeft') select(i - 1)
  else if (e.key === 'Home') select(0)
  else if (e.key === 'End') select(props.tabs.length - 1)
  else return
  e.preventDefault()
}
</script>

<template>
  <div ref="list" class="tabs" role="tablist" :aria-label="label" @keydown="onKey">
    <button
      v-for="t in tabs" :id="`tab-${t.id}`" :key="t.id" type="button" role="tab"
      :aria-selected="modelValue === t.id" :aria-controls="`panel-${t.id}`" :tabindex="modelValue === t.id ? 0 : -1"
      :data-testid="`tab-${t.id}`" @click="emit('update:modelValue', t.id)"
    >
      {{ t.label }}
      <span v-if="t.count != null" class="tab-count" :class="t.tone || ''">{{ t.count }}</span>
    </button>
  </div>
</template>
