<script setup lang="ts">
import { onMounted, ref } from "vue";
import { client } from "../echange/client";
import type { ActionOfferte, ErreurLisible, ReponsePremiersPas } from "../echange/types";
import { actionsObjet } from "../echange/actions";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";
import ActionsOffertes from "../composants/ActionsOffertes.vue";
import Capacite from "../composants/Capacite.vue";

const emit = defineEmits<{
  naviguer: [destination: string];
  bandeau: [visible: boolean, libelle: string];
  action: [action: ActionOfferte];
}>();

const objet = ref<ReponsePremiersPas | null>(null);
const erreur = ref<ErreurLisible | null>(null);

async function charger(): Promise<void> {
  const resultat = await client.lirePremiersPas();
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
}

function choisir(action: ActionOfferte): void {
  if (action.destination) emit("naviguer", action.destination);
  else emit("action", action);
}

onMounted(() => {
  void charger();
});
</script>

<template>
  <section class="carte">
    <PanneauErreur :erreur="erreur" />
    <template v-if="objet">
      <EnTeteObjet :objet="objet" />
      <p v-if="objet.source">{{ objet.source }}</p>
      <p v-if="objet.date">{{ objet.date }}</p>
      <p v-if="objet.fraicheur">{{ objet.fraicheur }}</p>
      <article v-for="etape in objet.etapes" :key="etape.libelle" class="etape">
        <h2>{{ etape.libelle }}</h2>
        <p v-if="etape.libelle_affichage">{{ etape.libelle_affichage }}</p>
        <p>{{ etape.niveau ?? etape.niveau_libelle }}</p>
        <p v-if="etape.source">{{ etape.source }}</p>
        <p v-if="etape.date">{{ etape.date }}</p>
        <p v-if="etape.date_verification">{{ etape.date_verification }}</p>
        <p v-if="etape.niveau_preuve">{{ etape.niveau_preuve }}</p>
        <p v-if="etape.fraicheur">{{ etape.fraicheur }}</p>
        <p v-if="etape.mention">{{ etape.mention }}</p>
        <p v-if="etape.capacite" class="indisponible">{{ etape.capacite }}</p>
        <Capacite v-for="cap in etape.capacites ?? []" :key="cap.identifiant" :capacite="cap" />
        <ActionsOffertes :actions="actionsObjet(etape.actions_offertes)" @choisir="choisir" />
      </article>
      <ActionsOffertes :actions="actionsObjet(objet.actions_offertes)" @choisir="choisir" />
    </template>
  </section>
</template>
