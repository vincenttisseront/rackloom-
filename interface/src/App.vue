<script setup lang="ts">
import { onMounted, ref } from "vue";
import { client } from "./echange/client";
import type { ActionOfferte, ErreurLisible, ReponseAccueil, ReponseSession } from "./echange/types";
import { cleAction } from "./echange/actions";
import { ecranDepuisAction, ecranDepuisDestination } from "./echange/navigation";
import Bandeau from "./composants/Bandeau.vue";
import PanneauErreur from "./composants/PanneauErreur.vue";
import Amorcage from "./ecrans/Amorcage.vue";
import Connexion from "./ecrans/Connexion.vue";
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

async function chargerAccueil(): Promise<void> {
  const resultat = await client.lireAccueil();
  if (!resultat.ok) {
    erreur.value = resultat.erreur;
    return;
  }
  erreur.value = null;
  accueil.value = resultat.valeur;
  if (resultat.valeur.bandeau) bandeau.value = resultat.valeur.bandeau;
  const destination = ecranDepuisDestination(resultat.valeur.destination, resultat.valeur.etat);
  if (destination === "amorcage") {
    session.value = null;
    ecran.value = "amorcage";
    return;
  }
  await chargerSession();
}

async function chargerSession(): Promise<void> {
  const resultat = await client.lireSession();
  if (!resultat.ok) {
    session.value = null;
    ecran.value = accueil.value?.etat === "non_amorcee" ? "amorcage" : "connexion";
    return;
  }
  session.value = resultat.valeur;
  if (resultat.valeur.bandeau) bandeau.value = resultat.valeur.bandeau;
  ecran.value = ecranDepuisDestination(resultat.valeur.destination, resultat.valeur.etat);
}

async function apresConnexion(destination: string): Promise<void> {
  const sessionLue = await client.lireSession();
  if (sessionLue.ok === false) {
    await chargerAccueil();
    if (destination) ecran.value = ecranDepuisDestination(destination);
    return;
  }
  session.value = sessionLue.valeur;
  if (sessionLue.valeur.bandeau) bandeau.value = sessionLue.valeur.bandeau;
  ecran.value = ecranDepuisDestination(destination || sessionLue.valeur.destination, sessionLue.valeur.etat);
}

async function traiterAction(action: ActionOfferte): Promise<void> {
  if (cleAction(action) === "se_deconnecter") {
    await client.seDeconnecter();
    session.value = null;
    await chargerAccueil();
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
  void chargerAccueil();
});
</script>

<template>
  <div class="coquille">
    <Bandeau :bandeau="bandeau" />
    <header class="entete">
      <p class="marque">{{ accueil?.identite_lisible ?? session?.identite_lisible }}</p>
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
      <Amorcage v-if="ecran === 'amorcage' && accueil" :accueil="accueil" @suivant="apresConnexion" />
      <Connexion v-else-if="ecran === 'connexion' && accueil" :accueil="accueil" @suivant="apresConnexion" />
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
