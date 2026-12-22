<script setup lang="ts">
import type { ChampSaisie } from "../echange/types";

const props = defineProps<{
  champs: ChampSaisie[];
  modele: Record<string, string>;
}>();

function origine(champ: ChampSaisie): string {
  const valeur = props.modele[champ.nom];
  if (valeur && valeur.length > 0) return champ.origine_si_saisie_libelle ?? champ.origine_libelle ?? "";
  return champ.origine_libelle ?? "";
}
</script>

<template>
  <div class="grille">
    <label v-for="champ in champs" :key="champ.nom">
      <span>{{ champ.libelle }}</span>
      <input
        v-model="modele[champ.nom]"
        :type="champ.secret ? 'password' : 'text'"
        :name="champ.nom"
        :autocomplete="champ.secret ? 'new-password' : 'username'"
        :required="champ.obligatoire"
      />
      <span class="origine">{{ origine(champ) }}</span>
    </label>
  </div>
</template>
