<script setup lang="ts">
// Avertissement dépliable : le titre reste toujours visible (avertissement permanent de l'ADR-0014),
// l'explication se déplie à la demande pour ne pas encombrer l'écran.
defineProps<{ summary: string }>()
</script>

<template>
  <details class="banner warn warn-details">
    <summary>
      <svg class="warn-icon" viewBox="0 0 24 24" width="14" height="14" aria-hidden="true">
        <path d="M12 3l9.5 17h-19L12 3z M12 10v4.5 M12 17.5v.01" />
      </svg>
      <span class="warn-title"><strong>{{ summary }}</strong><slot name="extra" /></span>
      <span class="warn-more" aria-hidden="true">Détails</span>
    </summary>
    <div class="warn-body"><slot /></div>
  </details>
</template>

<style scoped>
.warn-details { padding: 0; }
.warn-details > summary {
  display: flex; align-items: center; gap: 0.55rem; padding: 0.55rem 0.9rem; cursor: pointer; list-style: none;
}
.warn-details > summary::-webkit-details-marker { display: none; }
.warn-details > summary:focus-visible { outline: 2px solid var(--primary-hover); outline-offset: 2px; border-radius: var(--radius); }
.warn-icon { flex: none; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.warn-title { flex: 1; min-width: 0; }
.warn-more { flex: none; font-size: 0.85em; opacity: 0.8; display: inline-flex; align-items: center; gap: 0.3rem; }
.warn-more::after {
  content: ""; width: 0.4rem; height: 0.4rem; border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor;
  transform: rotate(45deg) translateY(-2px); transition: transform 0.15s ease;
}
.warn-details[open] .warn-more::after { transform: rotate(-135deg) translateY(-1px); }
.warn-body { padding: 0 0.9rem 0.7rem 2.35rem; }
.warn-body :deep(p) { margin: 0.3rem 0 0; }
@media (prefers-reduced-motion: reduce) { .warn-more::after { transition: none; } }
</style>
