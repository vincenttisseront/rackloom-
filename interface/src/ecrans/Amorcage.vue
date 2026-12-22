<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { client } from "../echange/client";
import type { ActionOfferte, CapaciteIndisponible, ChampSaisie, ErreurLisible, ReponseAccueil } from "../echange/types";
import { cleAction } from "../echange/actions";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import FormulaireChamps from "../composants/FormulaireChamps.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";
import Capacite from "../composants/Capacite.vue";
import ActionsOffertes from "../composants/ActionsOffertes.vue";

const props = defineProps<{ accueil: ReponseAccueil }>();
const emit = defineEmits<{ suivant: [destination: string]; echec: [] }>();

const modele = reactive<Record<string, string>>({
  nom_affiche: "",
  identifiant: "",
  secret: "",
  confirmation: "",
});
const erreur = ref<ErreurLisible | null>(null);
const champs = computed(() => (props.accueil.champs ?? []) as ChampSaisie[]);

async function soumettre(): Promise<void> {
  erreur.value = null;
  const resultat = await client.creerPremierCompte({
    nom_affiche: modele.nom_affiche ?? "",
    identifiant: modele.identifiant ?? "",
    secret: modele.secret ?? "",
    confirmation: modele.confirmation ?? "",
  });
  modele.secret = "";
  modele.confirmation = "";
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    emit("echec");
    return;
  }
  emit("suivant", resultat.valeur.destination);
}

function choisir(action: ActionOfferte): void {
  if (cleAction(action) === "creer_premier_compte") void soumettre();
}
</script>

<template>
  <section class="carte">
    <EnTeteObjet :objet="accueil" />
    <PanneauErreur :erreur="erreur" />
    <Capacite :capacite="accueil.sso as CapaciteIndisponible" />
    <Capacite :capacite="accueil.annuaire as CapaciteIndisponible" />
    <form @submit.prevent="soumettre">
      <FormulaireChamps :champs="champs" :modele="modele" />
      <ActionsOffertes :actions="accueil.actions_offertes" @choisir="choisir" />
    </form>
  </section>
</template>
