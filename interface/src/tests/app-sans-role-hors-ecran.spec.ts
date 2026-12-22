import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.vue";
import type { ErreurLisible, ReponseSession } from "../echange/types";
import { lireCatalogue } from "./lire-catalogue";

const catalogue = lireCatalogue();

function libelleCatalogue(cle: string): string {
  const valeur = catalogue[`libelles.${cle}`] ?? catalogue[cle];
  if (!valeur) throw new Error(`libellé absent du catalogue : ${cle}`);
  return valeur;
}

const refusInexistant: ErreurLisible = {
  motif: libelleCatalogue("motif.objet_inexistant"),
  qui_doit_agir: libelleCatalogue("acteur.personne"),
  action_suivante: libelleCatalogue("suite.revenir_perimetre"),
};

const messageSansRole = libelleCatalogue("sans_role.message");

const clientMock = vi.hoisted(() => ({
  lireSession: vi.fn(),
  lireAccueil: vi.fn(),
  lireSansRole: vi.fn(),
  lirePremiersPas: vi.fn(),
  lireJournal: vi.fn(),
  lireProjets: vi.fn(),
  listerComptes: vi.fn(),
  lireDemonstration: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function sessionSansRole(): ReponseSession {
  return {
    identite_lisible: "Sans Role Test Socle",
    etat: "ouverte",
    libelle: libelleCatalogue("session.ouverte"),
    qui_doit_agir: libelleCatalogue("acteur.sans_role"),
    action_suivante: libelleCatalogue("suite.s_adresser_admin"),
    actions_offertes: [
      { cle: "se_deconnecter", libelle: libelleCatalogue("action.se_deconnecter") },
    ],
    destination: "sans-role",
    personne: {
      nom_affiche: "Sans Role Test Socle",
      roles_libelles: [libelleCatalogue("role.sans_role")],
    },
    message_sans_role: messageSansRole,
  };
}

function objetSansRole(): ReponseSession {
  return {
    ...sessionSansRole(),
    etat: "sans_role",
    libelle: libelleCatalogue("role.sans_role"),
    message_sans_role: messageSansRole,
  };
}

function affirmerMessageSeul(texte: string): void {
  expect(texte).toContain(messageSansRole);
  expect(texte).toContain(libelleCatalogue("suite.s_adresser_admin"));
  expect(texte).not.toContain(refusInexistant.motif);
  expect(texte).not.toContain(libelleCatalogue("premiers_pas.ecran"));
  expect(texte).not.toContain(libelleCatalogue("premiers_pas.vcenter"));
  expect(texte).not.toContain(libelleCatalogue("projets.aucun"));
  expect(texte).not.toContain(libelleCatalogue("ecran.comptes"));
  expect(texte).not.toContain(libelleCatalogue("action.creer_compte"));
  expect(texte).not.toContain(libelleCatalogue("journal.ecran"));
}

describe("personne sans rôle hors de son écran", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionSansRole() });
    clientMock.lireSansRole.mockResolvedValue({ ok: true, valeur: objetSansRole() });
    clientMock.listerComptes.mockResolvedValue({ ok: false, erreur: refusInexistant });
    clientMock.lireJournal.mockResolvedValue({ ok: false, erreur: refusInexistant });
    clientMock.lirePremiersPas.mockResolvedValue({ ok: false, erreur: refusInexistant });
    clientMock.lireProjets.mockResolvedValue({ ok: false, erreur: refusInexistant });
  });

  afterEach(() => {
    window.history.replaceState({}, "", "/");
  });

  it("montre uniquement le message sans rôle sur /comptes, sans liste ni 404", async () => {
    window.history.replaceState({}, "", "/comptes");
    const wrapper = mount(App);
    await flushPromises();
    affirmerMessageSeul(wrapper.text());
    expect(clientMock.lireSansRole).toHaveBeenCalled();
    expect(clientMock.listerComptes).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/comptes");
    wrapper.unmount();
  });

  it("montre uniquement le message sans rôle sur /journal, sans journal ni 404", async () => {
    window.history.replaceState({}, "", "/journal");
    const wrapper = mount(App);
    await flushPromises();
    affirmerMessageSeul(wrapper.text());
    expect(clientMock.lireSansRole).toHaveBeenCalled();
    expect(clientMock.lireJournal).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/journal");
    wrapper.unmount();
  });

  it("montre uniquement le message sans rôle sur /premiers-pas", async () => {
    window.history.replaceState({}, "", "/premiers-pas");
    const wrapper = mount(App);
    await flushPromises();
    affirmerMessageSeul(wrapper.text());
    expect(clientMock.lireSansRole).toHaveBeenCalled();
    expect(clientMock.lirePremiersPas).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/premiers-pas");
    wrapper.unmount();
  });
});
