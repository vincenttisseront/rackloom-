<script setup lang="ts">
import { onMounted, ref } from "vue";
import { client } from "../echange/client";
import type { ActionOfferte, ErreurLisible, ReponseSession } from "../echange/types";
import { actionsObjet } from "../echange/actions";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";
import ActionsOffertes from "../composants/ActionsOffertes.vue";

const emit = defineEmits<{
  action: [action: ActionOfferte];
  bandeau: [visible: boolean, libelle: string];
  refus: [erreur: ErreurLisible];
}>();

const objet = ref<ReponseSession | null>(null);
const erreur = ref<ErreurLisible | null>(null);

onMounted(async () => {
  const resultat = await client.lireSansRole();
  if (!resultat.ok) {
    erreur.value = resultat.erreur;
    objet.value = null;
    emit("refus", resultat.erreur);
    return;
  }
  erreur.value = null;
  objet.value = resultat.valeur;
  emit(
    "bandeau",
    Boolean(resultat.valeur.bandeau?.visible),
    resultat.valeur.bandeau?.libelle ?? "",
  );
});
</script>

<template>
  <section class="carte">
    <PanneauErreur :erreur="erreur" />
    <template v-if="objet">
      <EnTeteObjet :objet="objet" />
      <p>{{ objet.message_sans_role || objet.libelle }}</p>
      <p>{{ objet.action_suivante }}</p>
      <ActionsOffertes :actions="actionsObjet(objet.actions_offertes)" @choisir="(a) => emit('action', a)" />
    </template>
  </section>
</template>
