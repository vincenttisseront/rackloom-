<script setup lang="ts">
// Simulation à blanc (ADR-0023, évolution n° 4) : ce qui se passerait si la demande était déposée et
// approuvée maintenant, étape par étape. Rien n'a été créé ; tout est revérifié au démarrage réel.
const props = defineProps<{ result: any; project?: string | null }>()

const STATUS: Record<string, { label: string; tone: string }> = {
  ok: { label: 'Passerait', tone: 'ok' },
  blocked: { label: 'Bloquerait', tone: 'bad' },
  incomplete: { label: 'À compléter', tone: 'warn' },
}
const tone = computed(() => ({ pass: 'ok', blocked: 'bad', incomplete: 'warn' } as Record<string, string>)[props.result.outcome] || 'info')

function minutes(s: number): string {
  if (s < 90) return `${Math.max(1, Math.round(s))} s`
  return `${Math.round(s / 60)} min`
}
const estimate = computed(() => {
  const e = props.result.estimate
  if (!e) return null
  if (e.status !== 'estimated' || !e.range) {
    return `non estimable : ${e.sample_size} exécution(s) comparable(s), ${e.minimum_required} requise(s)`
  }
  return `${minutes(e.range.p50_seconds)} à ${minutes(e.range.p90_seconds)} (${e.sample_size} exécutions comparables${e.simulated_samples ? `, dont ${e.simulated_samples} terminée(s) en simulation` : ' réellement réussies'})`
})
</script>

<template>
  <section class="card dryrun" aria-labelledby="dryrun-title" data-testid="dryrun-report">
    <div class="dr-head">
      <h2 id="dryrun-title">{{ props.result.title || 'Simulation à blanc' }}</h2>
      <span class="small muted">{{ dateTime(props.result.at) }}<template v-if="props.result.environment"> · {{ props.result.environment.name }}</template></span>
    </div>
    <div class="banner" :class="tone" role="status" data-testid="dryrun-outcome">{{ props.result.label }}.</div>

    <ol class="dr-steps" aria-label="Étapes simulées">
      <li v-for="(s, i) in props.result.steps" :key="s.id" class="dr-step" :class="s.status" :data-testid="`dryrun-step-${s.id}`">
        <span class="dr-num" aria-hidden="true">{{ s.status === 'ok' ? '✓' : Number(i) + 1 }}</span>
        <div class="dr-body">
          <div class="dr-title">
            <h3>{{ s.label }}</h3>
            <span class="badge" :class="STATUS[s.status]?.tone">{{ STATUS[s.status]?.label || s.status }}</span>
            <SimBadge v-if="s.simulated" />
          </div>
          <p class="small">{{ s.summary }}</p>
          <ul v-if="s.details?.length" class="small plain">
            <li v-for="d in s.details" :key="d">{{ d }}</li>
          </ul>
          <ol v-if="s.components?.length" class="small dr-order" data-testid="dryrun-order">
            <li v-for="c in s.components" :key="c.slug">
              {{ c.title }} <span class="muted mono">{{ c.version }}</span><template v-if="c.after.length"> <span class="muted">· après {{ c.after.join(', ') }}</span></template>
            </li>
          </ol>
          <template v-if="s.checks?.length">
            <div class="table-scroll">
              <table class="small" data-testid="dryrun-checks">
                <thead><tr><th scope="col">Contrôle du point d’admission</th><th scope="col">Aujourd’hui</th></tr></thead>
                <tbody>
                  <tr v-for="c in s.checks" :key="c.id">
                    <th scope="row">{{ c.label }} <span class="muted mono">{{ c.id }}</span></th>
                    <td>
                      <span class="badge" :class="c.ok ? 'ok' : 'bad'">{{ c.ok ? 'OK' : 'Bloquerait' }}</span>
                      <span v-if="c.reason" class="dr-reason">{{ c.reason }}</span>
                      <span v-if="c.next_open" class="dr-reason">Prochaine fenêtre : {{ dateTime(c.next_open) }}</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <details class="small">
              <summary>Vérifié seulement au démarrage réel ({{ s.later.length }})</summary>
              <ul class="plain"><li v-for="l in s.later" :key="l.id">{{ l.label }} <span v-if="/^R\d+$/.test(l.id)" class="muted mono">{{ l.id }}</span></li></ul>
            </details>
          </template>
        </div>
      </li>
    </ol>

    <p v-if="estimate" class="small" data-testid="dryrun-estimate"><strong>Durée estimée de l’exécution :</strong> {{ estimate }}.</p>
    <p class="small muted">{{ props.result.note }}</p>
    <StepCoach
      wizard="dryrun" step="lecture" title="Lire la simulation" :project="props.project"
      :values="{}" :observed="props.result.codes"
    />
  </section>
</template>

<style scoped>
.dr-head { display: flex; justify-content: space-between; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }
.dr-head h2 { margin: 0; }
.dr-steps { list-style: none; padding: 0; margin: 1rem 0 0.75rem; display: grid; }
.dr-step { display: grid; grid-template-columns: 2rem minmax(0, 1fr); gap: 0.75rem; padding: 0.75rem 0; border-top: 1px solid var(--border); }
.dr-num { width: 1.8rem; height: 1.8rem; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; background: var(--surface-2); border: 1px solid var(--border); font-size: 0.85em; }
.dr-step.ok .dr-num { background: var(--ok-soft); border-color: var(--ok-line); }
.dr-step.blocked .dr-num { background: var(--bad-soft); border-color: var(--bad-line); color: var(--bad); }
.dr-title { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.dr-title h3 { margin: 0; font-size: 1em; }
.dr-body p { margin: 0.15rem 0 0.35rem; }
.dr-body table { margin-top: 0.5rem; }
.dr-order { margin: 0.25rem 0 0; padding-left: 1.2rem; }
.dr-reason { display: block; margin-top: 0.2rem; }
.plain { list-style: none; padding: 0; margin: 0.25rem 0; }
details { margin-top: 0.5rem; }
</style>
