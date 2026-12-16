<script setup lang="ts">
// Barre empilée avec légende : la proportion se lit d'un coup d'œil, les nombres restent dans la légende
// (le texte porte le sens, la couleur ne fait que le souligner).
const props = defineProps<{
  segments: { key: string; label: string; count: number; tone: string; href?: string }[]
  label: string
  noLegend?: boolean
  thin?: boolean
}>()
const total = computed(() => props.segments.reduce((n, s) => n + s.count, 0))
const summary = computed(() => `${props.label} : ${props.segments.map(s => `${s.count} ${s.label.toLowerCase()}`).join(', ')}`)
</script>

<template>
  <div class="stack">
    <div class="stack-bar" :class="{ thin, empty: !total }" role="img" :aria-label="summary">
      <span
        v-for="s in segments.filter(x => x.count)" :key="s.key" :class="`t-${s.tone}`"
        :style="{ width: `${(s.count * 100) / total}%` }"
      />
    </div>
    <ul v-if="!noLegend" class="stack-legend">
      <li v-for="s in segments" :key="s.key" :class="{ zero: !s.count }">
        <span class="sw" :class="`t-${s.tone}`" aria-hidden="true" />
        <NuxtLink v-if="s.href && s.count" :to="s.href">{{ s.label }}</NuxtLink><span v-else>{{ s.label }}</span>
        <strong>{{ s.count }}</strong>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.stack { display: flex; flex-direction: column; gap: 0.7rem; min-width: 0; }
.stack-bar { display: flex; gap: 2px; height: 0.7rem; border-radius: 999px; overflow: hidden; background: var(--surface-3); }
.stack-bar.thin { height: 0.4rem; }
.stack-bar span { display: block; height: 100%; min-width: 4px; }
.stack-legend { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 8.5rem), 1fr)); gap: 0.35rem 1rem; font-size: 0.7rem; }
.stack-legend li { display: flex; align-items: center; gap: 0.45rem; min-width: 0; }
.stack-legend li > :nth-child(2) { flex: 1; min-width: 0; color: var(--muted); }
.stack-legend li a { color: var(--text); }
.stack-legend strong { font-variant-numeric: tabular-nums; font-weight: 600; }
.stack-legend li.zero strong, .stack-legend li.zero span { color: var(--faint); }
.sw { width: 0.55rem; height: 0.55rem; border-radius: 3px; flex: none; }
.t-ok { background: var(--ok); }
.t-warn { background: var(--warn); }
.t-bad { background: var(--bad); }
.t-info { background: var(--primary-hover); }
.t-sim { background: var(--sim); }
.t-neutral { background: var(--faint); }
.t-dim { background: var(--border-strong); }
</style>
