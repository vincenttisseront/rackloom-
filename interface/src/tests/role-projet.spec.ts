import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.vue";
import RoleProjet from "../ecrans/RoleProjet.vue";
import type { ReponseSession } from "../echange/types";
import { ecranDepuisDestination } from "../echange/navigation";
import { lireCatalogue } from "./lire-catalogue";

const catalogue = lireCatalogue();

function libelleCatalogue(cle: string): string {
  const valeur = catalogue[`libelles.${cle}`] ?? catalogue[cle];
  if (!valeur) throw new Error(`libellé absent du catalogue : ${cle}`);
  return valeur;
}

const NOM_MEMBRE = "Membre Projet Test Socle";
const ROLES = [
  libelleCatalogue("role.referent"),
  libelleCatalogue("role.operateur"),
  libelleCatalogue("role.approbateur"),
  libelleCatalogue("role.auditeur"),
  libelleCatalogue("role.administrateur_plateforme"),
  libelleCatalogue("role.sans_role"),
];

const clientMock = vi.hoisted(() => ({
  lireSession: vi.fn(),
  lireAccueil: vi.fn(),
  lireSansRole: vi.fn(),
  lirePremiersPas: vi.fn(),
  lireJournal: vi.fn(),
  lireProjets: vi.fn(),
  lireDemonstration: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function sessionMembre(partiel: Partial<ReponseSession> = {}): ReponseSession {
  return {
    identite_lisible: NOM_MEMBRE,
    etat: "ouverte",
    libelle: libelleCatalogue("session.ouverte"),
    qui_doit_agir: NOM_MEMBRE,
    action_suivante: libelleCatalogue("suite.aucune_action"),
    actions_offertes: [
      { cle: "se_deconnecter", libelle: libelleCatalogue("action.se_deconnecter") },
    ],
    destination: "role_projet",
    personne: {
      nom_affiche: NOM_MEMBRE,
      roles_libelles: [libelleCatalogue("role.referent")],
    },
    message_sans_role: null,
    texte_attente: null,
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
    ...partiel,
  };
}

function affirmerActionDistincte(session: ReponseSession, texte: string): void {
  expect(session.qui_doit_agir).toBeTruthy();
  expect(session.action_suivante).toBeTruthy();
  expect(texte).toContain(session.qui_doit_agir);
  expect(texte).toContain(session.action_suivante);
  expect(ROLES).not.toContain(session.action_suivante);
  expect(texte).not.toContain("role_projet");
  expect(texte).not.toContain("Finance");
  expect(texte).not.toContain("Paie");
  expect(texte.trim().length).toBeGreaterThan(0);
}

describe("membre de projet : arrivée et action suivante", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/");
  });

  afterEach(() => {
    window.history.replaceState({}, "", "/");
  });

  it("mappe la clé de navigation role_projet vers l'écran d'arrivée du membre", () => {
    expect(ecranDepuisDestination("role_projet")).toBe("role-projet");
    expect(ecranDepuisDestination("role_projet")).not.toBe("role_projet");
  });

  it("affiche « Aucune action attendue de votre part » et n'est jamais vide", async () => {
    const session = sessionMembre();
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: session });
    const wrapper = mount(App);
    await flushPromises();
    const texte = wrapper.text();
    affirmerActionDistincte(session, texte);
    expect(texte).toContain(libelleCatalogue("suite.aucune_action"));
    expect(texte).not.toContain(libelleCatalogue("suite.completer_brouillon"));
    expect(clientMock.lirePremiersPas).not.toHaveBeenCalled();
    expect(clientMock.lireProjets).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("affiche l'action reçue lorsque le membre a quelque chose à faire", async () => {
    const session = sessionMembre({
      action_suivante: libelleCatalogue("suite.completer_brouillon"),
    });
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: session });
    const wrapper = mount(App);
    await flushPromises();
    const texte = wrapper.text();
    affirmerActionDistincte(session, texte);
    expect(texte).toContain(libelleCatalogue("suite.completer_brouillon"));
    expect(session.action_suivante).not.toBe(libelleCatalogue("role.referent"));
    wrapper.unmount();
  });

  it("affiche le texte d'attente reçu tel quel lorsque quelqu'un d'autre doit agir", async () => {
    const qui = "Marie Durand (référente)";
    const action = libelleCatalogue("suite.attribuer_ressources");
    const texteAttente = `${libelleCatalogue("attente.prefixe")} ${qui} : ${action}`;
    const session = sessionMembre({
      qui_doit_agir: qui,
      action_suivante: action,
      texte_attente: texteAttente,
    });
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: session });
    const wrapper = mount(App);
    await flushPromises();
    const texte = wrapper.text();
    affirmerActionDistincte(session, texte);
    expect(texte).toContain(qui);
    expect(texte).toContain(action);
    expect(texte).toContain(texteAttente);
    expect(session.action_suivante).not.toBe(libelleCatalogue("role.referent"));
    wrapper.unmount();
  });

  it("n'affiche jamais un libellé de rôle comme action suivante sur l'écran du membre", async () => {
    const session = sessionMembre({
      action_suivante: libelleCatalogue("suite.aucune_action"),
    });
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: session });
    const wrapper = mount(RoleProjet);
    await flushPromises();
    const texte = wrapper.text();
    expect(texte).toContain(session.qui_doit_agir);
    expect(texte).toContain(session.action_suivante);
    expect(texte).not.toContain(libelleCatalogue("role.referent"));
    wrapper.unmount();
  });
});
