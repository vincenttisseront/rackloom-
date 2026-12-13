<script setup lang="ts">
// Interrupteur « Vérifier le certificat » (ADR-0014 ; vCenter, Ollama et annuaire LDAPS par l'ADR-0017). Actif par défaut ; le serveur enregistre le choix,
// l'applique, le trace dans l'audit et le signale sur l'accueil. Masquer l'interrupteur ne contrôle rien.
const props = defineProps<{ id: string; server: string; saved?: boolean | null }>()
const model = defineModel<boolean>({ required: true })
const pendingOff = computed(() => !model.value && props.saved !== false)
</script>

<template>
  <div class="tls-toggle" :data-testid="`${id}-tls`">
    <label class="switch-row" :for="`${id}-tls-switch`">
      <input
        :id="`${id}-tls-switch`" v-model="model" type="checkbox" role="switch" class="switch"
        :aria-checked="model" :aria-describedby="`${id}-tls-hint`" :data-testid="`${id}-tls-switch`"
      >
      <span class="switch-text">
        Vérifier le certificat
        <span v-if="saved === false" class="badge warn" :data-testid="`${id}-tls-off`">désactivée</span>
      </span>
    </label>
    <p :id="`${id}-tls-hint`" class="hint">
      Chaîne de confiance, validité et nom d’hôte. Recommandé : laissez actif et importez l’autorité ci-dessous.
    </p>
    <WarnDetails
      v-if="!model"
      :summary="`Vérification désactivée${pendingOff ? ' à l’enregistrement' : ''}`"
      :data-testid="`${id}-tls-warning`"
    >
      <p>
        La liaison reste chiffrée, mais Rackloom ne contrôle plus l’identité {{ server }} :
        un équipement placé sur le chemin réseau pourrait se faire passer pour lui et intercepter
        les échanges{{ id === 'vcenter' ? ', dont le compte et le mot de passe du vCenter' : id === 'annuaire' ? ', dont le mot de passe du compte de service de l’annuaire' : '' }}.
        Réservez ce réglage à un certificat auto-signé en attendant d’importer son autorité.
        Le choix est tracé dans l’audit et signalé sur l’accueil.
      </p>
    </WarnDetails>
  </div>
</template>

<style scoped>
.tls-toggle { margin: 0.25rem 0 0.75rem; }
.switch-row { display: inline-flex; align-items: center; gap: 0.65rem; cursor: pointer; font-weight: 500; }
.switch-text { display: inline-flex; align-items: center; gap: 0.5rem; }
.switch {
  appearance: none; position: relative; flex: none; width: 2.4rem; height: 1.35rem; margin: 0;
  border-radius: 999px; border: 1px solid var(--border-strong); background: var(--surface-3);
  cursor: pointer; transition: background-color 0.15s ease, border-color 0.15s ease;
}
.switch::after {
  content: ""; position: absolute; top: 2px; left: 2px; width: calc(1.35rem - 6px); height: calc(1.35rem - 6px);
  border-radius: 999px; background: var(--muted); transition: transform 0.15s ease, background-color 0.15s ease;
}
.switch:checked { background: var(--primary); border-color: var(--primary-hover); }
.switch:checked::after { transform: translateX(1.05rem); background: #fff; }
.switch:not(:checked) { border-color: var(--warn-line); background: var(--warn-soft); }
.switch:not(:checked)::after { background: var(--warn); }
.switch:focus-visible { outline: 2px solid var(--primary-hover); outline-offset: 2px; }
.warn-details { margin: 0.5rem 0 0; }
@media (prefers-reduced-motion: reduce) { .switch, .switch::after { transition: none; } }
</style>
