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

function affirmerObjetAbsent(texte: string): void {
  expect(texte).toContain(refusInexistant.motif);
  expect(texte).toContain(refusInexistant.qui_doit_agir);
  expect(texte).toContain(refusInexistant.action_suivante);
  expect(texte).not.toContain(messageSansRole);
  expect(texte).not.toContain(libelleCatalogue("premiers_pas.vcenter"));
  expect(texte).not.toContain(libelleCatalogue("projets.aucun"));
  expect(texte).not.toContain(libelleCatalogue("action.creer_compte"));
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

  it("montre l'absence de l'objet Comptes sur /comptes, jamais l'objet Sans rôle", async () => {
    window.history.replaceState({}, "", "/comptes");
    const wrapper = mount(App);
    await flushPromises();
    affirmerObjetAbsent(wrapper.text());
    expect(clientMock.listerComptes).toHaveBeenCalled();
    expect(clientMock.lireSansRole).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/comptes");
    wrapper.unmount();
  });

  it("montre l'absence de l'objet Journal sur /journal, jamais l'objet Sans rôle", async () => {
    window.history.replaceState({}, "", "/journal");
    const wrapper = mount(App);
    await flushPromises();
    affirmerObjetAbsent(wrapper.text());
    expect(clientMock.lireJournal).toHaveBeenCalled();
    expect(clientMock.lireSansRole).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/journal");
    wrapper.unmount();
  });

  it("montre l'absence de l'objet Premiers pas sur /premiers-pas, jamais l'objet Sans rôle", async () => {
    window.history.replaceState({}, "", "/premiers-pas");
    const wrapper = mount(App);
    await flushPromises();
    affirmerObjetAbsent(wrapper.text());
    expect(clientMock.lirePremiersPas).toHaveBeenCalled();
    expect(clientMock.lireSansRole).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/premiers-pas");
    wrapper.unmount();
  });
});
