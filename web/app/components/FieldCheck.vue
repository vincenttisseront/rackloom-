<script setup lang="ts">
// Validation en direct d'un champ (ADR-0023, évolution n° 5) : contrôle déterministe du serveur pendant
// la saisie, avec la correction proposée quand elle est sûre. La publication revalide tout.
const props = defineProps<{ kind: string; value: any; project?: string | null; testid?: string }>()
const emit = defineEmits<{ fix: [value: any] }>()
const api = useApi()
const result = ref<any | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null
let seq = 0

watch(
  () => JSON.stringify(props.value ?? null),
  () => {
    if (timer) clearTimeout(timer)
    const v = props.value
    if (v === null || v === undefined || v === '' || (Array.isArray(v) && !v.length)) {
      result.value = null
      return
    }
    timer = setTimeout(async () => {
      const mine = ++seq
      try {
        const r = await api.post('/coach/check', { kind: props.kind, value: v, ...(props.project ? { project: props.project } : {}) })
        if (mine === seq) result.value = r
      } catch {
        if (mine === seq) result.value = null
      }
    }, 450)
  },
  { immediate: true },
)
onBeforeUnmount(() => timer && clearTimeout(timer))
const shownFix = computed(() => (typeof result.value?.fix === 'string' || typeof result.value?.fix === 'number' ? String(result.value.fix) : null))
</script>

<template>
  <p
    v-if="result && (!result.ok || (result.message && result.message !== 'valeur acceptée' && kind === 'port'))"
    class="live-check"
    :class="result.ok ? 'note' : 'bad'"
    role="status"
    aria-live="polite"
    :data-testid="testid || `live-${kind}`"
  >
    <span>{{ result.message }}</span>
    <button v-if="!result.ok && shownFix !== null" type="button" class="link small" @click="emit('fix', result.fix)">
      Corriger : <span class="mono">{{ shownFix }}</span>
    </button>
  </p>
</template>
