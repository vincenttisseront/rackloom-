<script setup lang="ts">
import { onMounted, ref } from "vue";
import { client } from "../echange/client";
import type { ActionOfferte, ErreurLisible, ReponseProjets } from "../echange/types";
import { actionsObjet } from "../echange/actions";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";
import ActionsOffertes from "../composants/ActionsOffertes.vue";

const emit = defineEmits<{
  naviguer: [destination: string];
  action: [action: ActionOfferte];
  bandeau: [visible: boolean, libelle: string];
}>();

const objet = ref<ReponseProjets | null>(null);
const erreur = ref<ErreurLisible | null>(null);

onMounted(async () => {
  const resultat = await client.lireProjets();
  if (!resultat.ok) {
    erreur.value = resultat.erreur;
    objet.value = null;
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

function choisir(action: ActionOfferte): void {
  if (action.destination) emit("naviguer", action.destination);
  else emit("action", action);
}
</script>

<template>
  <section class="carte">
    <PanneauErreur :erreur="erreur" />
    <template v-if="objet">
      <EnTeteObjet :objet="objet" />
      <p v-if="objet.message">{{ objet.message }}</p>
      <ul v-if="objet.projets.length > 0">
        <li v-for="projet in objet.projets" :key="projet.identite_lisible">
          {{ projet.libelle }}
        </li>
      </ul>
      <article v-if="objet.creation" class="etape">
        <h2>{{ objet.creation.libelle }}</h2>
        <p class="indisponible">{{ objet.creation.niveau_libelle || objet.creation.capacite }}</p>
        <ActionsOffertes :actions="actionsObjet(objet.creation.actions_offertes)" @choisir="choisir" />
      </article>
      <ActionsOffertes :actions="actionsObjet(objet.actions_offertes)" @choisir="choisir" />
    </template>
  </section>
</template>
