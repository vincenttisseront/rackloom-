<script setup lang="ts">
import { onMounted, ref } from "vue";
import { client } from "../echange/client";
import type { ActionOfferte, ErreurLisible, ReponsePremiersPas } from "../echange/types";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";
import ActionsOffertes from "../composants/ActionsOffertes.vue";
import Capacite from "../composants/Capacite.vue";

const emit = defineEmits<{
  naviguer: [destination: string];
  action: [action: ActionOfferte];
  bandeau: [visible: boolean, libelle: string];
}>();

const objet = ref<ReponsePremiersPas | null>(null);
const erreur = ref<ErreurLisible | null>(null);

onMounted(async () => {
  const resultat = await client.lireProjets();
  if (!resultat.ok) {
    erreur.value = resultat.erreur;
    return;
  }
  objet.value = resultat.valeur;
  if (resultat.valeur.bandeau) {
    emit("bandeau", resultat.valeur.bandeau.visible, resultat.valeur.bandeau.libelle);
  }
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
      <article v-for="etape in objet.etapes" :key="etape.libelle" class="etape">
        <h2>{{ etape.libelle }}</h2>
        <p>{{ etape.niveau ?? etape.niveau_libelle }}</p>
        <p v-if="etape.mention" class="indisponible">{{ etape.mention }}</p>
        <Capacite v-for="cap in etape.capacites ?? []" :key="cap.identifiant" :capacite="cap" />
      </article>
      <ActionsOffertes :actions="objet.actions_offertes ?? []" @choisir="choisir" />
    </template>
  </section>
</template>
