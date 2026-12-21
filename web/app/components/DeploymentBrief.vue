<script setup lang="ts">
// Déploiement d'une application sur une VM existante, présenté à l'approbateur puis suivi jusqu'au résultat
// réellement observé. Tout est calculé par le serveur (champ `deployment_brief` de la demande) ; ce composant
// n'offre aucune action : approuver ou refuser restent les actions de la page, calculées par le serveur.
const props = defineProps<{ brief: any; part?: 'approval' | 'execution' | 'all' }>()
const show = (p: 'approval' | 'execution') => !props.part || props.part === 'all' || props.part === p
const stepTone: Record<string, string> = {
  done: 'ok', simulated: 'sim', failed: 'bad', blocked: 'bad', refused: 'bad',
  pending: 'neutral', running: 'info', skipped: 'neutral', not_done: 'warn',
}
</script>

<template>
  <section v-if="show('approval')" class="card" aria-labelledby="brief-title" data-testid="deployment-brief">
    <h2 id="brief-title">{{ brief.title }}</h2>
    <p class="small">{{ brief.nature }}</p>
    <dl class="kv brief-kv">
      <dt>{{ brief.need_label }}</dt>
      <dd data-testid="brief-need">« {{ brief.need }} »<div class="small muted">Saisi par {{ brief.requester || '—' }} le {{ dateTime(brief.requested_at) }}</div></dd>
      <dt>Application</dt><dd>{{ brief.application }}</dd>
      <dt>Cible</dt>
      <dd data-testid="brief-target">
        VM existante {{ brief.target }}, environnement {{ brief.environment }}
        <span v-if="brief.is_production" class="badge warn prod-badge">Production</span>
      </dd>
      <dt>Version</dt>
      <dd data-testid="brief-version">
        Version {{ brief.version.new }}<span v-if="brief.version.image" class="mono small"> · {{ brief.version.image }}</span>
      </dd>
      <dt>État actuel</dt><dd data-testid="brief-current">{{ brief.current_state }}</dd>
      <dt>État attendu</dt><dd data-testid="brief-expected">{{ brief.expected_state }}</dd>
      <dt>Instantané prévu</dt>
      <dd data-testid="brief-snapshot">
        {{ brief.snapshot.label }}<span v-if="brief.snapshot.at" class="muted"> (le {{ dateTime(brief.snapshot.at) }}<template v-if="brief.snapshot.digest">, empreinte <span class="mono">{{ brief.snapshot.digest }}</span></template>)</span>
      </dd>
      <dt>Fenêtre</dt>
      <dd data-testid="brief-window">
        {{ brief.window.label }}<template v-if="brief.window.effective_start"> ; démarrage au plus tôt le {{ dateTime(brief.window.effective_start) }}</template><span v-if="brief.window.timezone" class="muted"> ({{ brief.window.timezone }})</span>
        <div v-if="brief.window.note" class="small muted">{{ brief.window.note }}</div>
      </dd>
      <dt>Approbation</dt><dd>{{ brief.approval_rule }}</dd>
    </dl>

    <div class="brief-grid">
      <div>
        <h3>Ce qui change</h3>
        <ul data-testid="brief-differences"><li v-for="(d, i) in brief.differences" :key="i">{{ d }}</li></ul>
      </div>
      <div>
        <h3>Risques</h3>
        <ul data-testid="brief-risks"><li v-for="(r, i) in brief.risks" :key="i">{{ r }}</li></ul>
      </div>
      <div>
        <h3>Contrôles prévus</h3>
        <ul><li v-for="(c, i) in brief.controls" :key="i">{{ c }}</li></ul>
      </div>
    </div>
    <div class="banner warn" data-testid="brief-simulated">
      <p><SimBadge /> <strong>Éléments simulés</strong></p>
      <ul><li v-for="(s, i) in brief.simulated" :key="i">{{ s }}</li></ul>
    </div>
    <div class="banner info" data-testid="brief-limitations">
      <p><strong>Limitations connues</strong></p>
      <ul><li v-for="(l, i) in brief.limitations" :key="i">{{ l }}</li></ul>
    </div>
  </section>

  <section v-if="show('execution')" class="card" aria-labelledby="exec-title" data-testid="deployment-execution">
    <h2 id="exec-title">Exécution et vérification</h2>
    <div
      v-if="brief.execution.final" class="banner" :class="brief.execution.final.tone === 'neutral' ? 'info' : brief.execution.final.tone"
      role="status" data-testid="brief-final"
    >
      <p><strong>{{ brief.execution.final.label }}</strong><SimBadge v-if="brief.execution.final.simulated" class="final-sim" /></p>
      <p class="small">{{ brief.execution.final.detail }}</p>
    </div>
    <ol class="exec-steps" data-testid="brief-steps">
      <li v-for="s in brief.execution.steps" :key="s.id" :data-testid="`brief-step-${s.id}`">
        <span class="badge" :class="stepTone[s.status] || 'neutral'">{{ s.status_label }}</span>
        <span><strong>{{ s.label }}</strong> <span class="small muted">{{ s.detail }}</span></span>
      </li>
    </ol>
    <p class="small" data-testid="brief-rollback">
      <strong>Retour arrière :</strong> {{ brief.execution.rollback.label }}
    </p>
  </section>
</template>

<style scoped>
.brief-kv { margin-block: 0.75rem; }
.brief-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: 0.75rem 1.5rem; }
.brief-grid ul, .banner ul { margin: 0.25rem 0 0; padding-left: 1.1rem; }
.exec-steps { list-style: none; padding: 0; margin: 0.5rem 0; display: grid; gap: 0.45rem; }
.exec-steps li { display: flex; gap: 0.6rem; align-items: baseline; }
.final-sim { margin-left: 0.5rem; }
</style>
