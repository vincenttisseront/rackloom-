<script setup lang="ts">
import { onMounted, ref } from "vue";
import { client } from "../echange/client";
import type { ErreurLisible, ReponseSession } from "../echange/types";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";

const emit = defineEmits<{
  bandeau: [visible: boolean, libelle: string];
}>();

const objet = ref<ReponseSession | null>(null);
const erreur = ref<ErreurLisible | null>(null);

onMounted(async () => {
  const resultat = await client.lireSession();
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
</script>

<template>
  <section class="carte">
    <PanneauErreur :erreur="erreur" />
    <template v-if="objet">
      <EnTeteObjet :objet="objet" />
      <p v-if="objet.texte_attente">{{ objet.texte_attente }}</p>
    </template>
  </section>
</template>
