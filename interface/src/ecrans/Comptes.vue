<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { client } from "../echange/client";
import type {
  ActionOfferte,
  ChampSaisie,
  CompteVisible,
  ErreurLisible,
  ReponseComptes,
} from "../echange/types";
import { cleAction, exigePreuve } from "../echange/actions";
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

async function charger(): Promise<void> {
  const resultat = await client.listerComptes();
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    liste.value = null;
    return;
  }
  erreur.value = null;
  liste.value = resultat.valeur;
  if (!roleChoisi.value && resultat.valeur.roles_attribuables?.[0]) {
    roleChoisi.value = resultat.valeur.roles_attribuables[0].identifiant;
  }
  if (resultat.valeur.bandeau) {
    emit("bandeau", resultat.valeur.bandeau.visible, resultat.valeur.bandeau.libelle);
  }
}

async function ouvrir(compte: CompteVisible): Promise<void> {
  const resultat = await client.lireCompte(compte.reference);
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    return;
  }
  fiche.value = resultat.valeur;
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
  fiche.value = resultat.valeur;
  await charger();
}

async function confirmerAction(): Promise<void> {
  if (!fiche.value || !actionEnCours.value) return;
  const secret = preuve.value;
  preuve.value = "";
  let resultat;
  if (cleAction(actionEnCours.value) === "retirer_compte") {
    resultat = await client.retirerCompte(fiche.value.reference, secret);
  } else if (cleAction(actionEnCours.value) === "attribuer_role") {
    resultat = await client.attribuerRole(fiche.value.reference, roleChoisi.value, secret);
  } else if (cleAction(actionEnCours.value) === "retirer_role") {
    resultat = await client.retirerRole(fiche.value.reference, roleChoisi.value, secret);
  } else {
    return;
  }
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    return;
  }
  erreur.value = null;
  fiche.value = resultat.valeur;
  actionEnCours.value = null;
  await charger();
}

function choisirListe(action: ActionOfferte): void {
  if (cleAction(action) === "creer_compte") return;
  if (action.destination) emit("naviguer", action.destination);
  else emit("action", action);
}

function choisirFiche(action: ActionOfferte): void {
  if (exigePreuve(action)) {
    actionEnCours.value = action;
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
        <ActionsOffertes
          :actions="(liste.actions_offertes ?? []).filter((a) => cleAction(a) === 'creer_compte')"
          @choisir="creer"
        />
      </form>
      <ActionsOffertes
        :actions="(liste.actions_offertes ?? []).filter((a) => cleAction(a) !== 'creer_compte')"
        @choisir="choisirListe"
      />
    </template>
  </section>

  <section v-if="fiche" class="carte">
    <EnTeteObjet :objet="fiche" />
    <p>{{ fiche.nom_affiche }}</p>
    <p>{{ fiche.identifiant ?? fiche.identifiant_connexion }}</p>
    <p>{{ fiche.libelle }}</p>
    <p>{{ (fiche.roles ?? []).map((r) => r.libelle).join(", ") || (fiche.roles_libelles ?? []).join(", ") }}</p>
    <label v-if="liste?.roles_attribuables">
      <select v-model="roleChoisi">
        <option v-for="role in liste.roles_attribuables" :key="role.identifiant" :value="role.identifiant">
          {{ role.libelle }}
        </option>
      </select>
    </label>
    <ActionsOffertes :actions="fiche.actions_offertes ?? []" @choisir="choisirFiche" />
    <form v-if="actionEnCours" class="preuve" @submit.prevent="confirmerAction">
      <p>{{ actionEnCours.libelle }}</p>
      <label v-if="liste?.champ_preuve">
        <span>{{ liste.champ_preuve.libelle }}</span>
        <input v-model="preuve" type="password" autocomplete="new-password" />
      </label>
      <button type="submit" class="bouton">{{ actionEnCours.libelle }}</button>
    </form>
  </section>
</template>
