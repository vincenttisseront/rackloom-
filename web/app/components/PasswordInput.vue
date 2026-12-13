<script setup lang="ts">
// Champ mot de passe avec affichage facultatif de la saisie et alerte de verrouillage des majuscules.
// Le nom du bouton évite « mot de passe » pour que getByLabel('Mot de passe') ne désigne que le champ.
defineOptions({ inheritAttrs: false })
const props = defineProps<{ id: string; autocomplete?: string }>()
const model = defineModel<string>({ required: true })
const shown = ref(false)
const caps = ref(false)

function onKey(e: KeyboardEvent) {
  caps.value = typeof e.getModifierState === 'function' && e.getModifierState('CapsLock')
}
const capsId = computed(() => `${props.id}-caps`)
</script>

<template>
  <div class="pw-wrap">
    <input
      :id="id"
      v-model="model"
      v-bind="$attrs"
      :type="shown ? 'text' : 'password'"
      :autocomplete="autocomplete ?? 'current-password'"
      autocapitalize="none"
      spellcheck="false"
      :aria-describedby="caps ? capsId : undefined"
      @keydown="onKey"
      @keyup="onKey"
      @blur="caps = false"
    >
    <button
      type="button"
      class="pw-toggle"
      :aria-pressed="shown"
      :aria-controls="id"
      @click="shown = !shown"
    >
      <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
        <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
        <circle cx="12" cy="12" r="3" />
        <path v-if="shown" d="M4 4l16 16" />
      </svg>
      <span class="sr-only">{{ shown ? 'Masquer la saisie' : 'Afficher la saisie' }}</span>
    </button>
  </div>
  <p v-if="caps" :id="capsId" class="small caps" role="status">Majuscules verrouillées.</p>
</template>
