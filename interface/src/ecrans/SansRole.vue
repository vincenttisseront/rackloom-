<script setup lang="ts">
import { onMounted, ref } from "vue";
import { client } from "../echange/client";
import type { ActionOfferte, ErreurLisible, ReponseSession } from "../echange/types";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";
import ActionsOffertes from "../composants/ActionsOffertes.vue";

const emit = defineEmits<{
  action: [action: ActionOfferte];
  bandeau: [visible: boolean, libelle: string];
}>();

const objet = ref<ReponseSession | null>(null);
const erreur = ref<ErreurLisible | null>(null);

onMounted(async () => {
  const resultat = await client.lireSansRole();
  if (!resultat.ok) {
    erreur.value = resultat.erreur;
    return;
  }
  objet.value = {
    ...resultat.valeur,
    libelle: resultat.valeur.libelle,
  };
  if (resultat.valeur.bandeau) {
    emit("bandeau", resultat.valeur.bandeau.visible, resultat.valeur.bandeau.libelle);
  }
});
</script>

<template>
  <section class="carte">
    <PanneauErreur :erreur="erreur" />
    <template v-if="objet">
      <EnTeteObjet :objet="objet" />
      <p>{{ objet.action_suivante }}</p>
      <ActionsOffertes :actions="objet.actions_offertes ?? []" @choisir="(a) => emit('action', a)" />
    </template>
  </section>
</template>
