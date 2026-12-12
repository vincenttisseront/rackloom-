<script setup lang="ts">
// Parcours guidé (ADR-0023, vague 2, évolution 3) : les éléments du plan publié dans l'ordre de leurs
// dépendances, avec leur état réel. Chaque étape ouvre l'assistant habituel prérempli ; on l'ajuste,
// on le publie, puis on revient ici pour l'étape suivante. Rien n'est mémorisé : l'état vient de ce qui
// existe réellement dans le projet.
const route = useRoute()
const api = useApi()
const slug = computed(() => String(route.params.slug))
const data = ref<any | null>(null)
const error = ref<string | null>(null)

const STATUS: Record<string, { label: string; tone: string }> = {
  done: { label: 'En place', tone: 'ok' },
  todo: { label: 'À faire', tone: 'info' },
  blocked: { label: 'Bloqué', tone: 'warn' },
  unavailable: { label: 'Non disponible', tone: 'neutral' },
  design: { label: 'À concevoir', tone: 'neutral' },
}
const percent = computed(() => (data.value?.total ? Math.round((100 * data.value.done) / data.value.total) : 0))

async function load() {
  try {
    data.value = await api.get(`/projects/${slug.value}/journey`)
  } catch (e) {
    error.value = errorText(e)
  }
}
onMounted(load)

function open(s: any) {
  if (!s.action) return
  if (s.action.prefill) putPrefill(s.action.prefill.kind as PrefillKind, slug.value, { from: 'le parcours guidé', values: s.action.prefill.values })
  navigateTo({ path: s.action.page, query: { parcours: s.id } })
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="crumbs">
          <NuxtLink to="/">Accueil</NuxtLink> ›
          <NuxtLink :to="`/projets/${slug}`">{{ data?.project?.name || slug }}</NuxtLink> › Parcours guidé
        </div>
        <h1>Parcours guidé</h1>
        <p class="small muted">
          Votre plan, étape par étape, dans l’ordre où les éléments dépendent les uns des autres. Chaque étape ouvre son
          assistant habituel, prérempli : vous ajustez, vous publiez, puis vous revenez ici.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>

    <section v-if="data && !data.steps.length" class="card" aria-labelledby="j-empty-title" data-testid="journey-empty">
      <h2 id="j-empty-title">Aucun plan publié</h2>
      <p class="small">Le parcours suit le plan d’assemblage du projet. Commencez par l’une de ces deux voies :</p>
      <ul class="start-list">
        <li>
          <NuxtLink class="button primary" :to="`/projets/${slug}/assemblage`" data-testid="journey-sentence">Décrire en une phrase</NuxtLink>
          <span class="small muted">L’assistant propose les éléments ; vous les relisez et publiez le plan.</span>
        </li>
        <li>
          <NuxtLink class="button" :to="`/projets/${slug}/modeles`" data-testid="journey-blueprint">Partir d’un modèle</NuxtLink>
          <span class="small muted">Site interne, API avec base, traitement planifié, site public.</span>
        </li>
      </ul>
    </section>

    <section v-else-if="data" class="card" aria-labelledby="j-title" data-testid="journey">
      <div class="j-head">
        <h2 id="j-title">{{ data.done }} étape(s) sur {{ data.total }} en place</h2>
        <span class="small muted">Plan version {{ data.plan?.version }} · {{ dateTime(data.plan?.created_at) }}</span>
      </div>
      <div class="progress" role="progressbar" :aria-valuenow="percent" aria-valuemin="0" aria-valuemax="100" :aria-label="`Avancement du parcours : ${percent} %`">
        <span :style="{ width: `${percent}%` }" />
      </div>
      <p v-if="data.complete" class="banner ok" role="status" data-testid="journey-complete">
        Toutes les étapes possibles sont en place. Les éléments « non disponible » ou « à concevoir » restent visibles ici.
      </p>
      <ol class="journey" aria-label="Étapes du parcours">
        <li
          v-for="s in data.steps" :key="s.id" class="j-step"
          :class="[s.status, { next: s.id === data.next }]" :aria-current="s.id === data.next ? 'step' : undefined"
          :data-testid="`journey-step-${s.kind}`"
        >
          <span class="j-num" aria-hidden="true">{{ s.status === 'done' ? '✓' : s.position }}</span>
          <div class="j-body">
            <div class="j-title">
              <h3>{{ s.kind_label }}</h3>
              <span class="badge" :class="STATUS[s.status]?.tone">{{ STATUS[s.status]?.label }}</span>
              <span v-if="s.id === data.next" class="badge info" data-testid="journey-next">Étape suivante</span>
            </div>
            <p v-if="s.summary" class="small mono">{{ s.summary }}</p>
            <p class="small muted">{{ s.label }}<template v-if="s.why"> · {{ s.why }}</template></p>
            <p v-if="s.waiting_on.length" class="small warn-text" :data-testid="`journey-waiting-${s.kind}`">
              Attend : {{ s.waiting_on.map((w: any) => w.label).join(', ') }}
            </p>
          </div>
          <div class="j-action">
            <button
              v-if="s.action" type="button" :class="{ primary: s.id === data.next }"
              :data-testid="`journey-open-${s.kind}`" @click="open(s)"
            >{{ s.status === 'done' ? 'Voir' : 'Ouvrir l’étape' }}</button>
          </div>
        </li>
      </ol>
      <p class="actions">
        <NuxtLink :to="`/projets/${slug}/assemblage`">Ajuster le plan</NuxtLink>
      </p>
    </section>
  </div>
</template>

<style scoped>
.start-list { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.75rem; }
.start-list li { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.j-head { display: flex; justify-content: space-between; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }
.j-head h2 { margin: 0; }
.progress { height: 0.4rem; background: var(--surface-2); border-radius: 999px; overflow: hidden; margin: 0.75rem 0 1rem; }
.progress span { display: block; height: 100%; background: var(--primary); }
.journey { list-style: none; padding: 0; margin: 0; display: grid; gap: 0; }
.j-step { display: grid; grid-template-columns: 2rem minmax(0, 1fr) auto; gap: 0.75rem; align-items: start; padding: 0.85rem 0; border-top: 1px solid var(--border); position: relative; }
.j-num { width: 1.8rem; height: 1.8rem; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; background: var(--surface-2); border: 1px solid var(--border); font-size: 0.85em; }
.j-step.done .j-num { background: var(--ok-soft); border-color: var(--ok-line); }
.j-step.next .j-num { background: var(--primary); border-color: var(--primary); color: #fff; }
.j-body p { margin: 0.15rem 0 0; }
.j-title { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.j-title h3 { margin: 0; font-size: 1em; }
.warn-text { color: var(--warn); }
@media (max-width: 640px) {
  .j-step { grid-template-columns: 2rem minmax(0, 1fr); }
  .j-action { grid-column: 2; }
}
</style>
