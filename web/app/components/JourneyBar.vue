<script setup lang="ts">
// Bandeau du parcours guidé (ADR-0023, évolution 3) : affiché dans l'assistant ouvert depuis le parcours,
// il rappelle l'étape en cours et ramène au parcours ou à l'étape suivante, d'après l'état réel du projet.
const route = useRoute()
const api = useApi()
const slug = computed(() => (route.params.slug ? String(route.params.slug) : ''))
const stepId = computed(() => (typeof route.query.parcours === 'string' ? route.query.parcours : ''))
const data = ref<any | null>(null)
const current = computed(() => data.value?.steps.find((s: any) => s.id === stepId.value) || null)
const next = computed(() => {
  const n = data.value?.steps.find((s: any) => s.id === data.value?.next)
  return n && n.id !== stepId.value ? n : null
})

async function refresh() {
  if (!slug.value || !stepId.value) return
  try {
    data.value = await api.get(`/projects/${slug.value}/journey`)
  } catch {
    data.value = null
  }
}
onMounted(refresh)
// Après une publication dans l'assistant, l'état réel change : on relit quand la page reprend le focus.
onMounted(() => window.addEventListener('focus', refresh))
onBeforeUnmount(() => window.removeEventListener('focus', refresh))

function openNext() {
  const s = next.value
  if (!s?.action) return
  if (s.action.prefill) putPrefill(s.action.prefill.kind as PrefillKind, slug.value, { from: 'le parcours guidé', values: s.action.prefill.values })
  navigateTo({ path: s.action.page, query: { parcours: s.id } })
}
</script>

<template>
  <div v-if="current" class="journey-bar" role="region" aria-label="Parcours guidé" data-testid="journey-bar">
    <span class="badge info">Parcours guidé</span>
    <span class="small">
      Étape {{ current.position }} sur {{ data.total }} : <strong>{{ current.kind_label }}</strong>
      <template v-if="current.status === 'done'"> · en place</template>
    </span>
    <span class="jb-actions">
      <button type="button" class="small-btn" data-testid="journey-refresh" @click="refresh">Actualiser</button>
      <NuxtLink class="button small-btn" :to="`/projets/${slug}/parcours`" data-testid="journey-back">Revenir au parcours</NuxtLink>
      <button v-if="next?.action" type="button" class="primary small-btn" data-testid="journey-next-step" @click="openNext">
        Étape suivante : {{ next.kind_label }}
      </button>
    </span>
  </div>
</template>

<style scoped>
.journey-bar { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; padding: 0.55rem 0.8rem; margin-bottom: 1rem; border: 1px solid var(--info-line); background: var(--info-soft); border-radius: var(--radius); }
.jb-actions { margin-left: auto; display: inline-flex; gap: 0.4rem; flex-wrap: wrap; }
</style>
