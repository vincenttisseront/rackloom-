<script setup lang="ts">
// T09 : ce que contient une demande de livraison, rangé par origine réelle. Lecture seule. Rien n'est
// présenté comme saisi par une personne s'il a été observé, calculé ou proposé par l'assistant.
type Item = { label: string; value: string | null; origin: string; note: string | null; at?: string | null }
const props = defineProps<{
  request: {
    human: { by: string | null; at: string | null; items: Item[] }
    observed: { items: Item[]; simulated: boolean; note: string | null }
    assistant: { items: Item[]; empty: string | null }
    required: { items: Item[]; carrier: Item[]; carrier_note: string | null }
    editable: boolean
    editable_note: string | null
  }
}>()

// La note peut se rapporter à une date (« Vérifié le », « Relevée le ») : l'écran la met en forme.
function noteText(i: Item): string {
  return i.at ? `${i.note} ${dateTimeLong(i.at)}.` : (i.note || '')
}
</script>

<template>
  <section class="card delivery-request" aria-labelledby="delivery-request-title" data-testid="delivery-request">
    <h2 id="delivery-request-title">Contenu de la livraison, par origine</h2>

    <section aria-labelledby="dr-human" data-testid="delivery-human">
      <div class="field-head">
        <h3 id="dr-human">Besoin saisi par une personne</h3>
        <span class="badge info">Saisi</span>
      </div>
      <p class="small muted">
        <template v-if="props.request.human.by">Par {{ props.request.human.by }}<template v-if="props.request.human.at">, le {{ dateTimeLong(props.request.human.at) }}</template>.</template>
        <span v-if="!props.request.editable && props.request.editable_note" data-testid="delivery-not-editable">{{ ` ${props.request.editable_note}` }}</span>
      </p>
      <dl class="kv">
        <template v-for="i in props.request.human.items" :key="i.label">
          <dt>{{ i.label }}</dt>
          <dd>{{ i.value ?? 'Non renseigné' }}</dd>
        </template>
      </dl>
    </section>

    <section aria-labelledby="dr-observed" data-testid="delivery-observed">
      <div class="field-head">
        <h3 id="dr-observed">Informations observées sur l'application</h3>
        <span class="badge neutral">Observé</span>
        <SimBadge v-if="props.request.observed.simulated" />
      </div>
      <p v-if="props.request.observed.note" class="small muted">{{ props.request.observed.note }}</p>
      <dl class="kv">
        <template v-for="i in props.request.observed.items" :key="i.label">
          <dt>{{ i.label }}</dt>
          <dd>{{ i.value ?? 'Non renseigné' }}<div v-if="i.note" class="small muted">{{ noteText(i) }}</div></dd>
        </template>
      </dl>
    </section>

    <section aria-labelledby="dr-assistant" data-testid="delivery-assistant">
      <div class="field-head">
        <h3 id="dr-assistant">Propositions de l'assistant</h3>
        <span class="badge warn">Brouillon</span>
      </div>
      <p v-if="props.request.assistant.empty" class="small muted" data-testid="delivery-assistant-empty">{{ props.request.assistant.empty }}</p>
      <ul v-else class="small">
        <li v-for="(i, n) in props.request.assistant.items" :key="n">{{ i.value }}<span v-if="i.note" class="muted"> · {{ noteText(i) }}</span></li>
      </ul>
    </section>

    <section aria-labelledby="dr-required" data-testid="delivery-required">
      <div class="field-head">
        <h3 id="dr-required">Informations nécessaires à la livraison</h3>
        <span class="badge neutral">Calculé par Rackloom</span>
      </div>
      <p class="small muted">Aucune de ces valeurs n'a été saisie : Rackloom les déduit de la définition de l'application, de la fiche du projet et de l'hôte choisi.</p>
      <dl class="kv">
        <template v-for="i in props.request.required.items" :key="i.label">
          <dt>{{ i.label }}</dt>
          <dd>{{ i.value ?? 'Non renseigné' }}<div v-if="i.note" class="small muted">{{ noteText(i) }}</div></dd>
        </template>
      </dl>
      <div v-if="props.request.required.carrier.length" class="carrier" data-testid="delivery-carrier">
        <p class="small muted">{{ props.request.required.carrier_note }}</p>
        <dl class="kv small">
          <template v-for="i in props.request.required.carrier" :key="i.label">
            <dt>{{ i.label }}</dt>
            <dd>{{ i.value }}</dd>
          </template>
        </dl>
      </div>
    </section>

    <p class="small muted">Le plan calculé et le rendu figé figurent plus bas ; la décision d'approbation est en tête de page.</p>
  </section>
</template>

<style scoped>
.delivery-request > section { padding: 0.75rem 0; border-top: 1px solid var(--border); }
.delivery-request > section:first-of-type { border-top: none; padding-top: 0.25rem; }
.delivery-request h3 { margin: 0; font-size: 0.82rem; }
.delivery-request .field-head { justify-content: flex-start; gap: 0.5rem; margin-bottom: 0.25rem; }
.delivery-request dd { overflow-wrap: anywhere; }
.carrier { margin-top: 0.6rem; padding: 0.5rem 0.75rem; border: 1px dashed var(--border-strong); border-radius: var(--radius); }
</style>
