<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { client } from "../echange/client";
import type {
  ActionOfferte,
  ChampSaisie,
  EntreeJournal,
  ErreurLisible,
  ReponseJournal,
} from "../echange/types";
import { actionFiltreJournal, actionVoirDetailJournal } from "../echange/actions";
import EnTeteObjet from "../composants/EnTeteObjet.vue";
import PanneauErreur from "../composants/PanneauErreur.vue";

const emit = defineEmits<{
  naviguer: [destination: string];
  action: [action: ActionOfferte];
  bandeau: [visible: boolean, libelle: string];
}>();

const journal = ref<ReponseJournal | null>(null);
const detail = ref<EntreeJournal | null>(null);
const erreur = ref<ErreurLisible | null>(null);
const filtres = reactive<Record<string, string>>({
  personne: "",
  action: "",
  projet: "",
  depuis: "",
  jusqu_a: "",
  periode: "",
});

const actionFiltre = computed(() => actionFiltreJournal(journal.value?.actions_offertes));

function actionDetail(entree: EntreeJournal) {
  return actionVoirDetailJournal(entree.actions_offertes);
}

function entreeEncoreListee(reference: string | undefined, entrees: EntreeJournal[]): boolean {
  if (!reference) return false;
  return entrees.some((entree) => entree.reference === reference);
}

function retirerDetailHorsListe(entrees: EntreeJournal[]): void {
  if (!detail.value) return;
  if (!entreeEncoreListee(detail.value.reference, entrees)) detail.value = null;
}

async function charger(): Promise<void> {
  const demande: {
    personne?: string;
    action?: string;
    projet?: string;
    depuis?: string;
    jusqu_a?: string;
    periode?: string;
  } = {};
  if (filtres.personne) demande.personne = filtres.personne;
  if (filtres.action) demande.action = filtres.action;
  if (filtres.projet) demande.projet = filtres.projet;
  if (filtres.depuis) demande.depuis = filtres.depuis;
  if (filtres.jusqu_a) demande.jusqu_a = filtres.jusqu_a;
  if (filtres.periode) demande.periode = filtres.periode;
  const resultat = await client.lireJournal(demande);
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    journal.value = null;
    detail.value = null;
    return;
  }
  erreur.value = null;
  journal.value = resultat.valeur;
  retirerDetailHorsListe(resultat.valeur.entrees);
  emit(
    "bandeau",
    Boolean(resultat.valeur.bandeau?.visible),
    resultat.valeur.bandeau?.libelle ?? "",
  );
}

async function ouvrir(entree: EntreeJournal): Promise<void> {
  const resultat = await client.lireEntree(entree.reference);
  if (resultat.ok === false) {
    erreur.value = resultat.erreur;
    return;
  }
  const reference = resultat.valeur.reference ?? entree.reference;
  const entrees = journal.value?.entrees ?? [];
  if (!entreeEncoreListee(reference, entrees)) return;
  detail.value = resultat.valeur;
}

function valeursFiltre(champ: ChampSaisie): string[] {
  if (champ.valeurs && champ.valeurs.length > 0) return champ.valeurs;
  if (champ.nom === "periode" && journal.value?.periodes_acceptees?.length) {
    return journal.value.periodes_acceptees;
  }
  return [];
}

onMounted(() => {
  void charger();
});
</script>

<template>
  <section class="carte">
    <PanneauErreur :erreur="erreur" />
    <template v-if="journal">
      <EnTeteObjet :objet="journal" />
      <p>{{ journal.perimetre_libelle ?? journal.perimetre }}</p>
      <p v-if="journal.ajout_seul">{{ journal.ajout_seul }}</p>
      <p v-if="journal.mention_filtre_projet">{{ journal.mention_filtre_projet }}</p>
      <form class="grille" @submit.prevent="charger">
        <label v-for="champ in journal.filtres ?? []" :key="champ.nom">
          <span>{{ champ.libelle }}</span>
          <select
            v-if="valeursFiltre(champ).length > 0"
            v-model="filtres[champ.nom]"
            :name="champ.nom"
            @change="charger"
          >
            <option value=""></option>
            <option v-for="valeur in valeursFiltre(champ)" :key="valeur" :value="valeur">
              {{ valeur }}
            </option>
          </select>
          <input v-else v-model="filtres[champ.nom]" type="text" :name="champ.nom" />
        </label>
        <button v-if="actionFiltre" type="submit" class="bouton">{{ actionFiltre.libelle }}</button>
      </form>
      <p v-if="journal.entrees.length === 0">{{ journal.message ?? journal.message_liste_vide }}</p>
      <table v-else>
        <tbody>
          <tr v-for="entree in journal.entrees" :key="entree.reference">
            <td>{{ entree.date_heure }}</td>
            <td>{{ entree.personne }}</td>
            <td>{{ entree.action ?? entree.action_libelle }}</td>
            <td>{{ entree.objet ?? entree.objet_libelle }}</td>
            <td v-if="entree.niveau_preuve">{{ entree.niveau_preuve }}</td>
            <td>
              <button
                v-if="actionDetail(entree)"
                type="button"
                class="bouton secondaire"
                @click="ouvrir(entree)"
              >
                {{ actionDetail(entree)?.libelle }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
  <section v-if="detail" class="carte">
    <EnTeteObjet :objet="detail" />
    <p>{{ detail.date_heure }}</p>
    <p>{{ detail.personne }}</p>
    <p>{{ detail.action ?? detail.action_libelle }}</p>
    <p>{{ detail.objet ?? detail.objet_libelle }}</p>
    <p>{{ detail.perimetre ?? detail.perimetre_libelle }}</p>
    <p v-if="detail.detail">{{ detail.detail }}</p>
    <p v-if="detail.niveau_preuve">{{ detail.niveau_preuve }}</p>
  </section>
</template>
