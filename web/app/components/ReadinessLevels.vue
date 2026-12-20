<script setup lang="ts">
// T05 : disponibilité de l'appliance en six niveaux, calculés par le serveur (/platform/status → readiness).
// Le composant n'invente aucune action : un lien n'apparaît que si le serveur en propose un.
const props = defineProps<{ readiness: any; compact?: boolean }>()

const STATE_LABEL: Record<string, string> = {
  ok: 'Fait',
  todo: 'À faire',
  simulated: 'Simulé',
  stale: 'Lecture périmée',
  limited: 'Limites connues',
  unavailable: 'Non disponible',
}
const STATE_TONE: Record<string, string> = {
  ok: 'ok', todo: 'warn', simulated: 'sim', stale: 'warn', limited: 'neutral', unavailable: 'neutral',
}
const levels = computed<any[]>(() => props.readiness?.levels || [])
const limits = computed<any[]>(() => levels.value.find(l => l.id === 'limits')?.items || [])
</script>

<template>
  <section v-if="levels.length" :class="['card', 'readiness', { compact: props.compact }]" aria-labelledby="readiness-title" data-testid="readiness">
    <div class="readiness-head">
      <div>
        <h2 id="readiness-title">Disponibilité de l’appliance</h2>
        <p class="small" data-testid="readiness-headline">
          {{ props.readiness.headline }}
          <NuxtLink v-if="props.compact" to="/admin/premiers-pas">Détail de chaque niveau</NuxtLink>
        </p>
      </div>
      <span
        class="badge"
        :class="props.readiness.can_receive_requests ? (props.readiness.real ? 'ok' : 'sim') : 'warn'"
        data-testid="readiness-badge"
      >{{ props.readiness.can_receive_requests ? (props.readiness.real ? 'Peut recevoir une demande' : 'Demandes possibles, ressources non réelles') : 'Aucune demande possible' }}</span>
    </div>
    <ol class="levels">
      <li v-for="lv in levels" :key="lv.id" class="level" :data-testid="`readiness-${lv.id}`">
        <div class="level-main">
          <p class="level-title">
            {{ lv.label }}
            <span class="badge" :class="STATE_TONE[lv.state] || 'neutral'">{{ STATE_LABEL[lv.state] || lv.state }}</span>
          </p>
          <p v-if="!props.compact" class="small muted">{{ lv.detail }}</p>
          <p v-if="lv.unavailable && !props.compact" class="small muted"><span class="badge neutral">Non disponible</span> {{ lv.unavailable }}</p>
          <p v-if="lv.actor && lv.state !== 'ok' && !props.compact" class="small faint">Qui peut agir : {{ lv.actor }}</p>
          <ul v-if="lv.id === 'limits' && !props.compact" class="limit-list small" data-testid="readiness-limit-list">
            <li v-for="it in limits" :key="it.id" :data-testid="`limit-${it.id}`">
              <span class="badge" :class="STATE_TONE[it.state] || 'neutral'">{{ STATE_LABEL[it.state] || it.state }}</span>
              <strong>{{ it.label }}</strong> : {{ it.detail }}
            </li>
          </ul>
        </div>
        <NuxtLink
          v-if="lv.action"
          :to="lv.action.to"
          class="button"
          :data-testid="`readiness-go-${lv.id}`"
        >{{ lv.action.label }}<span class="sr-only"> : {{ lv.label }}</span></NuxtLink>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.readiness-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; flex-wrap: wrap; }
.readiness-head h2 { margin: 0 0 0.2rem; }
.readiness-head p { margin: 0; }
.levels { list-style: none; margin: 0.85rem 0 0; padding: 0; }
.level { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0.85rem; align-items: center; padding: 0.7rem 0; border-top: 1px solid var(--border); }
.level-title { margin: 0; font-weight: 550; display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem; }
.level-main p.small { margin: 0.15rem 0 0; }
.faint { color: var(--faint); }
.limit-list .badge { margin-right: 0.35rem; }
.compact .level { padding: 0.45rem 0; }
.limit-list { margin: 0.4rem 0 0; padding: 0; list-style: none; display: grid; gap: 0.35rem; }
@media (max-width: 640px) {
  .level { grid-template-columns: minmax(0, 1fr); }
  .level .button { justify-self: start; }
}
</style>
