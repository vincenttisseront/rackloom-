<script setup lang="ts">
import { onMounted, ref } from "vue";
import { client } from "./echange/client";
import type { ActionOfferte, ErreurLisible, ReponseAccueil, ReponseSession } from "./echange/types";
import { cleAction } from "./echange/actions";
import { ecranDepuisAction, ecranDepuisDestination } from "./echange/navigation";
import Bandeau from "./composants/Bandeau.vue";
import PanneauErreur from "./composants/PanneauErreur.vue";
import EcranEntree from "./ecrans/EcranEntree.vue";
import PremiersPas from "./ecrans/PremiersPas.vue";
import Comptes from "./ecrans/Comptes.vue";
import Journal from "./ecrans/Journal.vue";
import SansRole from "./ecrans/SansRole.vue";
import Projets from "./ecrans/Projets.vue";

const accueil = ref<ReponseAccueil | null>(null);
const session = ref<ReponseSession | null>(null);
const ecran = ref("accueil");
const erreur = ref<ErreurLisible | null>(null);
const bandeau = ref<{ visible: boolean; libelle: string } | null>(null);
const preuveDemo = ref("");
const actionDemo = ref<ActionOfferte | null>(null);

function majBandeau(visible: boolean, libelle: string): void {
  bandeau.value = visible ? { visible, libelle } : null;
}

function appliquerSession(valeur: ReponseSession, destination?: string): void {
  session.value = valeur;
  if (valeur.bandeau) bandeau.value = valeur.bandeau;
  ecran.value = ecranDepuisDestination(destination || valeur.destination, valeur.etat);
}

function appliquerAccueil(valeur: ReponseAccueil): void {
  accueil.value = valeur;
  if (valeur.bandeau) bandeau.value = valeur.bandeau;
  const destination = ecranDepuisDestination(valeur.destination, valeur.etat);
  session.value = null;
  ecran.value = destination === "amorcage" ? "amorcage" : "connexion";
}

async function chargerAccueil(): Promise<void> {
  const resultat = await client.lireAccueil();
  if (!resultat.ok) {
    erreur.value = resultat.erreur;
    return;
  }
  erreur.value = null;
  appliquerAccueil(resultat.valeur);
}

async function chargerSession(): Promise<void> {
  const resultat = await client.lireSession();
  if (!resultat.ok) {
    session.value = null;
    if (!accueil.value) await chargerAccueil();
    else ecran.value = accueil.value.etat === "non_amorcee" ? "amorcage" : "connexion";
    return;
  }
  erreur.value = null;
  appliquerSession(resultat.valeur);
}

async function demarrer(): Promise<void> {
  const sessionLue = await client.lireSession();
  if (sessionLue.ok) {
    appliquerSession(sessionLue.valeur);
    return;
  }
  await chargerAccueil();
}

async function apresAmorcage(): Promise<void> {
  await chargerAccueil();
}

async function apresConnexion(destination: string): Promise<void> {
  const sessionLue = await client.lireSession();
  if (sessionLue.ok === false) {
    erreur.value = sessionLue.erreur;
    if (!accueil.value) await chargerAccueil();
    ecran.value = "connexion";
    return;
  }
  erreur.value = null;
  appliquerSession(sessionLue.valeur, destination);
}

async function traiterAction(action: ActionOfferte): Promise<void> {
  if (cleAction(action) === "se_deconnecter") {
    const resultat = await client.seDeconnecter();
    if (!resultat.ok) {
      erreur.value = resultat.erreur;
      return;
    }
    erreur.value = null;
    appliquerAccueil(resultat.valeur);
    return;
  }
  if (cleAction(action) === "activer_demonstration" || cleAction(action) === "desactiver_demonstration") {
    actionDemo.value = action;
    return;
  }
  const cible = action.destination ?? ecranDepuisAction(cleAction(action));
  if (cible) ecran.value = ecranDepuisDestination(cible);
}

async function confirmerDemo(): Promise<void> {
  if (!actionDemo.value) return;
  const secret = preuveDemo.value;
  preuveDemo.value = "";
  const resultat =
    cleAction(actionDemo.value) === "activer_demonstration"
      ? await client.activerDemo(secret)
      : await client.desactiverDemo(secret);
  if (!resultat.ok) {
    erreur.value = resultat.erreur;
    return;
  }
  erreur.value = null;
  actionDemo.value = null;
  await chargerSession();
}

function naviguer(destination: string): void {
  ecran.value = destination;
}

onMounted(() => {
  void demarrer();
});
</script>

<template>
  <div class="coquille">
    <Bandeau :bandeau="bandeau" />
    <header class="entete">
      <p class="marque">{{ session?.identite_lisible ?? accueil?.identite_lisible }}</p>
      <nav v-if="session" class="nav">
        <button
          v-for="item in session.navigation ?? session.actions_offertes ?? []"
          :key="cleAction(item)"
          type="button"
          class="secondaire"
          @click="traiterAction(item)"
        >
          {{ item.libelle }}
        </button>
      </nav>
      <p v-if="session?.personne" class="meta">
        {{ session.personne.nom_affiche }}
        ·
        {{ session.personne.roles_libelles.join(", ") }}
      </p>
    </header>
    <main class="page">
      <PanneauErreur :erreur="erreur" />
      <EcranEntree
        v-if="(ecran === 'amorcage' || ecran === 'connexion') && accueil"
        :accueil="accueil"
        @amorcage="apresAmorcage"
        @connexion="apresConnexion"
      />
      <PremiersPas
        v-else-if="ecran === 'premiers-pas'"
        @naviguer="naviguer"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <Comptes
        v-else-if="ecran === 'comptes'"
        @naviguer="naviguer"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <Journal
        v-else-if="ecran === 'journal'"
        @naviguer="naviguer"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <SansRole v-else-if="ecran === 'sans-role'" @action="traiterAction" @bandeau="majBandeau" />
      <Projets
        v-else-if="ecran === 'projets'"
        @naviguer="naviguer"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <section v-if="actionDemo" class="carte preuve">
        <p>{{ actionDemo.libelle }}</p>
        <form @submit.prevent="confirmerDemo">
          <label v-if="session?.champ_preuve">
            <span>{{ session.champ_preuve.libelle }}</span>
            <input v-model="preuveDemo" type="password" autocomplete="new-password" />
          </label>
          <button type="submit" class="bouton">{{ actionDemo.libelle }}</button>
        </form>
      </section>
    </main>
  </div>
</template>
