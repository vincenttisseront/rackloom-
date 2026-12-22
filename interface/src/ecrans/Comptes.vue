<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { client } from "../echange/client";
import type {
  ActionOfferte,
  ChampSaisie,
  CompteVisible,
  ErreurLisible,
  ReponseComptes,
} from "../echange/types";
import { actionsObjet, cleAction, exigePreuve } from "../echange/actions";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";
import ActionsOffertes from "../composants/ActionsOffertes.vue";
import FormulaireChamps from "../composants/FormulaireChamps.vue";
import Capacite from "../composants/Capacite.vue";

const emit = defineEmits<{
  naviguer: [destination: string];
  action: [action: ActionOfferte];
  bandeau: [visible: boolean, libelle: string];
}>();

const CLES_FICHE = new Set(["attribuer_role", "retirer_role", "retirer_compte"]);

const liste = ref<ReponseComptes | null>(null);
const fiche = ref<CompteVisible | null>(null);
const erreur = ref<ErreurLisible | null>(null);
const creation = reactive<Record<string, string>>({
  nom_affiche: "",
  identifiant: "",
  secret: "",
  confirmation: "",
});
const preuve = ref("");
const roleChoisi = ref("");
const actionEnCours = ref<ActionOfferte | null>(null);

let generationListe = 0;
let generationConfirmation = 0;
let confirmationAboutie = 0;
let confirmationEnVol = false;

const champPreuve = computed<ChampSaisie | null>(
  () => liste.value?.champ_preuve ?? fiche.value?.champ_preuve ?? null,
);

const actionsListe = computed(() =>
  actionsObjet(liste.value?.actions_offertes).filter((action) => {
    const cle = cleAction(action);
    if (cle === "creer_compte") return false;
    if (fiche.value && CLES_FICHE.has(cle)) return false;
    return true;
  }),
);

const actionsCreation = computed(() =>
  actionsObjet(liste.value?.actions_offertes).filter((action) => cleAction(action) === "creer_compte"),
);

const actionsFiche = computed(() => actionsObjet(fiche.value?.actions_offertes));

const rolesAttribuables = computed(
  () => liste.value?.roles_attribuables ?? fiche.value?.roles_attribuables ?? null,
);

function actionDeFiche(action: ActionOfferte): ActionOfferte | undefined {
  const cle = cleAction(action);
  return (fiche.value?.actions_offertes ?? []).find((item) => cleAction(item) === cle);
}

function compteOffrant(action: ActionOfferte): CompteVisible | undefined {
  const cle = cleAction(action);
  return (liste.value?.comptes ?? []).find((compte) =>
    (compte.actions_offertes ?? []).some((item) => cleAction(item) === cle),
  );
}

function memoriserFiche(valeur: CompteVisible): void {
  fiche.value = {
    ...valeur,
    champ_preuve: valeur.champ_preuve ?? fiche.value?.champ_preuve ?? liste.value?.champ_preuve,
    roles_attribuables:
      valeur.roles_attribuables ?? fiche.value?.roles_attribuables ?? liste.value?.roles_attribuables,
  };
}

async function charger(): Promise<void> {
  const generation = ++generationListe;
  const resultat = await client.listerComptes();
  if (generation !== generationListe) return;
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    liste.value = null;
    fiche.value = null;
    return;
  }
  if (!actionEnCours.value) {
    erreur.value = null;
  }
  liste.value = resultat.valeur;
  if (!roleChoisi.value && resultat.valeur.roles_attribuables?.[0]) {
    roleChoisi.value = resultat.valeur.roles_attribuables[0].identifiant;
  }
  emit(
    "bandeau",
    Boolean(resultat.valeur.bandeau?.visible),
    resultat.valeur.bandeau?.libelle ?? "",
  );
}

async function ouvrir(compte: CompteVisible): Promise<void> {
  const resultat = await client.lireCompte(compte.reference);
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    return;
  }
  if (fiche.value?.reference !== resultat.valeur.reference) {
    actionEnCours.value = null;
    generationConfirmation += 1;
  }
  memoriserFiche(resultat.valeur);
}

async function ouvrirFormulairePreuve(action: ActionOfferte): Promise<void> {
  generationConfirmation += 1;
  actionEnCours.value = action;
  preuve.value = "";
  if (!champPreuve.value && fiche.value) {
    const resultat = await client.lireCompte(fiche.value.reference);
    if (resultat.ok) memoriserFiche(resultat.valeur);
  }
}

async function atteindreActionCompte(action: ActionOfferte): Promise<void> {
  const offerte = actionDeFiche(action);
  if (offerte) {
    await ouvrirFormulairePreuve(offerte);
    return;
  }
  const candidat = compteOffrant(action);
  if (!candidat) {
    if (fiche.value && exigePreuve(action)) await ouvrirFormulairePreuve(action);
    return;
  }
  await ouvrir(candidat);
  const apresOuverture = actionDeFiche(action);
  if (apresOuverture) await ouvrirFormulairePreuve(apresOuverture);
}

async function creer(): Promise<void> {
  const resultat = await client.creerCompte({
    nom_affiche: creation.nom_affiche ?? "",
    identifiant: creation.identifiant ?? "",
    secret: creation.secret ?? "",
    confirmation: creation.confirmation ?? "",
  });
  creation.secret = "";
  creation.confirmation = "";
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    return;
  }
  erreur.value = null;
  memoriserFiche(resultat.valeur);
  await charger();
}

async function confirmerAction(): Promise<void> {
  if (!fiche.value || !actionEnCours.value || confirmationEnVol) return;
  const generation = generationConfirmation;
  const action = actionEnCours.value;
  const reference = fiche.value.reference;
  const secret = preuve.value;
  preuve.value = "";
  confirmationEnVol = true;
  let resultat;
  try {
    if (cleAction(action) === "retirer_compte") {
      resultat = await client.retirerCompte(reference, secret);
    } else if (cleAction(action) === "attribuer_role") {
      resultat = await client.attribuerRole(reference, roleChoisi.value, secret);
    } else if (cleAction(action) === "retirer_role") {
      resultat = await client.retirerRole(reference, roleChoisi.value, secret);
    } else {
      return;
    }
  } finally {
    confirmationEnVol = false;
  }
  if (resultat.ok === false) {
    if (generation < confirmationAboutie) return;
    erreur.value = resultat.erreur;
    return;
  }
  if (generation !== generationConfirmation) return;
  confirmationAboutie = generation;
  erreur.value = null;
  memoriserFiche(resultat.valeur);
  actionEnCours.value = null;
  await charger();
}

function choisirListe(action: ActionOfferte): void {
  if (cleAction(action) === "creer_compte") return;
  if (CLES_FICHE.has(cleAction(action))) {
    void atteindreActionCompte(action);
    return;
  }
  if (action.destination) emit("naviguer", action.destination);
  else emit("action", action);
}

function choisirFiche(action: ActionOfferte): void {
  if (exigePreuve(action) || CLES_FICHE.has(cleAction(action))) {
    void ouvrirFormulairePreuve(action);
    return;
  }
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
    <template v-if="liste">
      <EnTeteObjet :objet="liste" />
      <p v-if="liste.roles_projet">{{ liste.roles_projet.mention ?? liste.roles_projet.libelle }}</p>
      <p v-if="liste.roles_projet?.capacite" class="indisponible">{{ liste.roles_projet.capacite }}</p>
      <Capacite
        v-for="cap in liste.roles_projet?.capacites ?? []"
        :key="cap.identifiant"
        :capacite="cap"
      />
      <table>
        <tbody>
          <tr v-for="compte in liste.comptes" :key="compte.reference">
            <td>
              <button type="button" class="bouton secondaire" @click="ouvrir(compte)">
                {{ compte.nom_affiche }}
              </button>
            </td>
            <td>{{ compte.identifiant ?? compte.identifiant_connexion }}</td>
            <td>{{ compte.libelle }}</td>
            <td>{{ (compte.roles ?? []).map((r) => r.libelle).join(", ") || (compte.roles_libelles ?? []).join(", ") }}</td>
          </tr>
        </tbody>
      </table>
      <form @submit.prevent="creer">
        <FormulaireChamps
          :champs="(liste.champs_creation ?? []) as ChampSaisie[]"
          :modele="creation"
        />
        <ActionsOffertes :actions="actionsCreation" @choisir="creer" />
      </form>
      <ActionsOffertes :actions="actionsListe" @choisir="choisirListe" />
    </template>
  </section>

  <section v-if="fiche" class="carte">
    <EnTeteObjet :objet="fiche" />
    <p>{{ fiche.nom_affiche }}</p>
    <p>{{ fiche.identifiant ?? fiche.identifiant_connexion }}</p>
    <p>{{ fiche.libelle }}</p>
    <p>{{ (fiche.roles ?? []).map((r) => r.libelle).join(", ") || (fiche.roles_libelles ?? []).join(", ") }}</p>
    <label v-if="rolesAttribuables">
      <select v-model="roleChoisi">
        <option v-for="role in rolesAttribuables" :key="role.identifiant" :value="role.identifiant">
          {{ role.libelle }}
        </option>
      </select>
    </label>
    <ActionsOffertes :actions="actionsFiche" @choisir="choisirFiche" />
    <form v-if="actionEnCours" class="preuve" @submit.prevent="confirmerAction">
      <p>{{ actionEnCours.libelle }}</p>
      <label v-if="champPreuve">
        <span>{{ champPreuve.libelle }}</span>
        <input v-model="preuve" type="password" autocomplete="new-password" />
      </label>
      <button type="submit" class="bouton">{{ actionEnCours.libelle }}</button>
    </form>
  </section>
</template>
