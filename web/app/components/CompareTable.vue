<script setup lang="ts">
// Instantané avant modification : une ligne par champ, valeur figée « avant », valeur proposée
// « après » et nature du changement. Les lignes inchangées peuvent être masquées.
const props = defineProps<{
  rows: { field: string; label: string; before: string; after: string; change: string }[]
  onlyChanged?: boolean
  testid?: string
}>()
const labels: Record<string, string> = { added: 'Ajouté', removed: 'Retiré', modified: 'Modifié', unchanged: 'Inchangé' }
const tone: Record<string, string> = { added: 'ok', removed: 'bad', modified: 'warn', unchanged: 'neutral' }
const shown = computed(() => (props.onlyChanged ? props.rows.filter(r => r.change !== 'unchanged') : props.rows))
</script>

<template>
  <p v-if="!shown.length" class="empty">Aucune différence.</p>
  <div v-else class="table-scroll">
    <table :data-testid="props.testid || 'compare-table'">
      <thead>
        <tr>
          <th scope="col">Champ</th>
          <th scope="col">Avant (instantané)</th>
          <th scope="col">Après</th>
          <th scope="col">Changement</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in shown" :key="r.field" :data-testid="`compare-${r.field}`" :class="{ changed: r.change !== 'unchanged' }">
          <th scope="row">{{ r.label }}</th>
          <td>{{ r.before }}</td>
          <td>{{ r.after }}</td>
          <td><span class="badge" :class="tone[r.change]">{{ labels[r.change] || r.change }}</span></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
tr.changed th, tr.changed td { background: var(--surface-2); }
td { overflow-wrap: anywhere; }
</style>
