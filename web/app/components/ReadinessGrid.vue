<script setup lang="ts">
// Grille « prêt à déployer » calculée par le serveur pour un environnement.
const props = defineProps<{ grid: any; compact?: boolean }>()
const tone: Record<string, string> = { ok: 'ok', missing: 'bad', warning: 'warn', na: 'neutral' }
</script>

<template>
  <div :data-testid="`readiness-${props.grid.environment.slug}`">
    <p class="small">
      <strong>{{ props.grid.environment.name }}</strong>
      <span v-if="props.grid.environment.is_production" class="badge warn prod-badge">Production</span>
      ·
      <span class="badge" :class="props.grid.ready ? 'ok' : 'bad'" data-testid="readiness-state">
        {{ props.grid.ready ? 'Prêt à déployer' : `${props.grid.blocking_count} point(s) bloquant(s)` }}
      </span>
      <span class="small muted">
        {{ props.grid.required_by_policy ? '· exigée par la politique de l’environnement' : '· indicative pour cet environnement' }}
      </span>
    </p>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">Point de contrôle</th>
            <th scope="col">État</th>
            <th v-if="!props.compact" scope="col">Pourquoi</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="l in props.grid.lines" :key="l.code" :data-testid="`readiness-line-${l.code}`">
            <td>{{ l.label }}<span v-if="l.blocking" class="small muted"> (bloquant)</span></td>
            <td><span class="badge" :class="tone[l.status]">{{ l.status_label }}</span></td>
            <td v-if="!props.compact" class="small muted">{{ l.help }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
