<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { client } from "./echange/client";
import type { ActionOfferte, Bandeau as BandeauVisible, ErreurLisible, ReponseAccueil, ReponseSession } from "./echange/types";
import { actionsEntete, cleAction } from "./echange/actions";
import {
  cheminDepuisEcran,
  ecranDepuisAction,
  ecranDepuisChemin,
  ecranDepuisDestination,
} from "./echange/navigation";
import Bandeau from "./composants/Bandeau.vue";
import PanneauErreur from "./composants/PanneauErreur.vue";
import EcranEntree from "./ecrans/EcranEntree.vue";
import PremiersPas from "./ecrans/PremiersPas.vue";
import Comptes from "./ecrans/Comptes.vue";
import Journal from "./ecrans/Journal.vue";
import SansRole from "./ecrans/SansRole.vue";
import Projets from "./ecrans/Projets.vue";
import RoleProjet from "./ecrans/RoleProjet.vue";

const accueil = ref<ReponseAccueil | null>(null);
const session = ref<ReponseSession | null>(null);
const ecran = ref("accueil");
const erreur = ref<ErreurLisible | null>(null);
const bandeau = ref<{ visible: boolean; libelle: string } | null>(null);
const preuveDemo = ref("");
const actionDemo = ref<ActionOfferte | null>(null);
const generationEcran = ref(0);

const montrerEcranSansRole = computed(() => ecran.value === "sans-role");

const actionsNavigation = computed(() =>
  actionsEntete(
    session.value?.navigation ?? session.value?.actions_offertes ?? [],
    ecran.value,
    actionDemo.value ? cleAction(actionDemo.value) : undefined,
  ),
);

function appliquerBandeau(source: BandeauVisible | null | undefined): void {
  bandeau.value = source?.visible ? { visible: true, libelle: source.libelle } : null;
}

async function relireEtatBandeau(): Promise<void> {
  if (session.value) {
    const sessionLue = await client.lireSession();
    if (sessionLue.ok) {
      session.value = sessionLue.valeur;
      appliquerBandeau(sessionLue.valeur.bandeau_demonstration ?? sessionLue.valeur.bandeau ?? null);
      return;
    }
  }
  const demonstration = await client.lireDemonstration();
  if (demonstration.ok) {
    appliquerBandeau(
      demonstration.valeur.bandeau_demonstration ?? demonstration.valeur.bandeau ?? null,
    );
    return;
  }
  if (!session.value) {
    const accueilLu = await client.lireAccueil();
    if (accueilLu.ok) {
      appliquerBandeau(accueilLu.valeur.bandeau_demonstration ?? accueilLu.valeur.bandeau ?? null);
    }
  }
}

async function majBandeau(_visible?: boolean, _libelle?: string): Promise<void> {
  await relireEtatBandeau();
}

function poserChemin(ecranCible: string): void {
  const chemin = cheminDepuisEcran(ecranCible);
  if (window.location.pathname !== chemin) {
    window.history.pushState({}, "", chemin);
  }
}

function appliquerEcranSession(destination?: string): void {
  if (!session.value) return;
  const demande = ecranDepuisChemin(window.location.pathname);
  ecran.value = demande ?? ecranDepuisDestination(destination || session.value.destination, session.value.etat);
}

function appliquerSession(
  valeur: ReponseSession,
  destination?: string,
  honorerChemin = false,
): void {
  session.value = valeur;
  appliquerBandeau(valeur.bandeau_demonstration ?? valeur.bandeau ?? null);
  if (honorerChemin) appliquerEcranSession(destination);
  else ecran.value = ecranDepuisDestination(destination || valeur.destination, valeur.etat);
  generationEcran.value += 1;
}

function appliquerAccueil(valeur: ReponseAccueil): void {
  accueil.value = valeur;
  appliquerBandeau(valeur.bandeau_demonstration ?? valeur.bandeau ?? null);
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
    await chargerAccueil();
    return;
  }
  erreur.value = null;
  appliquerSession(resultat.valeur);
}

async function demarrer(): Promise<void> {
  const essais = ecranDepuisChemin(window.location.pathname) ? 8 : 1;
  for (let essai = 0; essai < essais; essai += 1) {
    const sessionLue = await client.lireSession();
    if (sessionLue.ok) {
      appliquerSession(sessionLue.valeur, undefined, true);
      return;
    }
    if (essai < essais - 1) {
      await new Promise((resolve) => {
        window.setTimeout(resolve, 50);
      });
    }
  }
  await chargerAccueil();
}

async function apresAmorcage(): Promise<void> {
  await chargerAccueil();
}

async function apresEchecEcritureAnonyme(): Promise<void> {
  const resultat = await client.lireAccueil();
  if (!resultat.ok) {
    erreur.value = resultat.erreur;
    return;
  }
  accueil.value = resultat.valeur;
  appliquerBandeau(resultat.valeur.bandeau_demonstration ?? resultat.valeur.bandeau ?? null);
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
  appliquerSession(sessionLue.valeur, destination, true);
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
    poserChemin("connexion");
    return;
  }
  if (cleAction(action) === "activer_demonstration" || cleAction(action) === "desactiver_demonstration") {
    actionDemo.value = action;
    return;
  }
  const cible = action.destination ?? ecranDepuisAction(cleAction(action));
  if (cible) naviguer(ecranDepuisDestination(cible));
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
  await relireEtatBandeau();
  generationEcran.value += 1;
}

function naviguer(destination: string): void {
  erreur.value = null;
  const cible = ecranDepuisDestination(destination);
  ecran.value = cible;
  poserChemin(cible);
}

function surRetourHistorique(): void {
  erreur.value = null;
  if (session.value) appliquerEcranSession();
}

onMounted(() => {
  window.addEventListener("popstate", surRetourHistorique);
  void demarrer();
});

onUnmounted(() => {
  window.removeEventListener("popstate", surRetourHistorique);
});
</script>

<template>
  <div class="coquille">
    <Bandeau :bandeau="bandeau" />
    <header class="entete">
      <p class="marque">{{ session?.identite_lisible ?? accueil?.identite_lisible }}</p>
      <nav v-if="session" class="nav">
        <button
          v-for="item in actionsNavigation"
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
        @echec="apresEchecEcritureAnonyme"
      />
      <SansRole
        v-else-if="montrerEcranSansRole"
        :key="generationEcran"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <PremiersPas
        v-else-if="ecran === 'premiers-pas'"
        :key="generationEcran"
        @naviguer="naviguer"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <Comptes
        v-else-if="ecran === 'comptes'"
        :key="generationEcran"
        @naviguer="naviguer"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <Journal
        v-else-if="ecran === 'journal'"
        :key="generationEcran"
        @naviguer="naviguer"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <Projets
        v-else-if="ecran === 'projets'"
        :key="generationEcran"
        @naviguer="naviguer"
        @action="traiterAction"
        @bandeau="majBandeau"
      />
      <RoleProjet
        v-else-if="ecran === 'role-projet'"
        :key="generationEcran"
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
