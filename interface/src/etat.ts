import { reactive } from "vue";
import type { ActionOfferte, Bandeau, ErreurLisible, ReponseSession } from "./echange/types";

export const sessionVue = reactive({
  chargee: false,
  destination: "accueil",
  identite: "",
  libelle: "",
  qui_doit_agir: "",
  action_suivante: "",
  actions: [] as ActionOfferte[],
  navigation: [] as ActionOfferte[],
  bandeau: { visible: false, libelle: "" } as Bandeau,
  personneNom: "",
  roles: [] as string[],
  erreur: null as ErreurLisible | null,
});

export function appliquerBandeau(bandeau?: Bandeau | null): void {
  sessionVue.bandeau = bandeau?.visible ? bandeau : { visible: false, libelle: "" };
}

export function appliquerSession(session: ReponseSession): void {
  sessionVue.chargee = true;
  sessionVue.destination = session.destination;
  sessionVue.identite = session.identite_lisible;
  sessionVue.libelle = session.libelle;
  sessionVue.qui_doit_agir = session.qui_doit_agir;
  sessionVue.action_suivante = session.action_suivante;
  sessionVue.actions = session.actions_offertes ?? [];
  sessionVue.navigation = session.navigation ?? [];
  appliquerBandeau(session.bandeau_demonstration ?? session.bandeau ?? null);
  sessionVue.personneNom = session.personne?.nom_affiche ?? "";
  sessionVue.roles = session.personne?.roles_libelles ?? [];
  sessionVue.erreur = null;
}

export function appliquerErreur(erreur: ErreurLisible): void {
  sessionVue.erreur = erreur;
}

export function viderErreur(): void {
  sessionVue.erreur = null;
}
