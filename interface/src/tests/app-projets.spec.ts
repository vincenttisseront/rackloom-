import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.vue";
import type { ErreurLisible, ReponseProjets, ReponseSession } from "../echange/types";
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
  lireDemonstration: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function sessionAdmin(): ReponseSession {
  return {
    identite_lisible: "Admin Test Socle",
    etat: "ouverte",
    libelle: libelleCatalogue("session.ouverte"),
    qui_doit_agir: "Admin Test Socle",
    action_suivante: libelleCatalogue("premiers_pas.ecran"),
    actions_offertes: [
      { cle: "ouvrir_projets", libelle: libelleCatalogue("action.ouvrir_projets") },
    ],
    destination: "premiers-pas",
    personne: {
      nom_affiche: "Admin Test Socle",
      roles_libelles: [libelleCatalogue("role.administrateur_plateforme")],
    },
    message_sans_role: null,
  };
}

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

function sessionMembreProjet(): ReponseSession {
  return {
    identite_lisible: "Référent Test Socle",
    etat: "ouverte",
    libelle: libelleCatalogue("session.ouverte"),
    qui_doit_agir: "Référent Test Socle",
    action_suivante: libelleCatalogue("role.referent"),
    actions_offertes: [
      { cle: "se_deconnecter", libelle: libelleCatalogue("action.se_deconnecter") },
    ],
    destination: "role_projet",
    personne: {
      nom_affiche: "Référent Test Socle",
      roles_libelles: [libelleCatalogue("role.referent")],
    },
    message_sans_role: null,
  };
}

function objetProjets(): ReponseProjets {
  return {
    identite_lisible: libelleCatalogue("ecran.projets"),
    etat: "vide",
    libelle: libelleCatalogue("projets.aucun"),
    message: libelleCatalogue("projets.aucun"),
    qui_doit_agir: libelleCatalogue("acteur.administrateur"),
    action_suivante: libelleCatalogue("suite.creation_projet_indisponible"),
    actions_offertes: [],
    projets: [],
    creation: {
      libelle: libelleCatalogue("projets.creation"),
      capacite: libelleCatalogue("capacite.non_disponible"),
      niveau: libelleCatalogue("capacite.non_disponible"),
      niveau_libelle: libelleCatalogue("capacite.non_disponible"),
      actions_offertes: [],
    },
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
    bandeau: null,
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

describe("/projets selon le profil", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/projets");
  });

  afterEach(() => {
    window.history.replaceState({}, "", "/");
  });

  it("montre l'absence de l'objet Projets sur /projets, jamais l'objet Sans rôle", async () => {
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionSansRole() });
    clientMock.lireSansRole.mockResolvedValue({ ok: true, valeur: objetSansRole() });
    clientMock.lireProjets.mockResolvedValue({ ok: false, erreur: refusInexistant });
    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain(refusInexistant.motif);
    expect(wrapper.text()).toContain(refusInexistant.qui_doit_agir);
    expect(wrapper.text()).toContain(refusInexistant.action_suivante);
    expect(wrapper.text()).not.toContain(messageSansRole);
    expect(wrapper.text()).not.toContain(libelleCatalogue("projets.aucun"));
    expect(wrapper.text()).not.toContain(libelleCatalogue("premiers_pas.vcenter"));
    expect(wrapper.text()).not.toContain(libelleCatalogue("premiers_pas.ecran"));
    expect(clientMock.lireProjets).toHaveBeenCalled();
    expect(clientMock.lireSansRole).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/projets");
    wrapper.unmount();
  });

  it("montre l'état vide administrateur sur /projets, sans le message sans rôle", async () => {
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    clientMock.lireProjets.mockResolvedValue({ ok: true, valeur: objetProjets() });
    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain(libelleCatalogue("projets.aucun"));
    expect(wrapper.text()).toContain(libelleCatalogue("capacite.non_disponible"));
    expect(wrapper.text()).not.toContain(messageSansRole);
    expect(wrapper.text()).not.toContain(libelleCatalogue("premiers_pas.vcenter"));
    expect(clientMock.lireSansRole).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("montre le refus serveur de Projets pour un membre de projet, sans message sans rôle", async () => {
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionMembreProjet() });
    clientMock.lireProjets.mockResolvedValue({ ok: false, erreur: refusInexistant });
    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain(refusInexistant.motif);
    expect(wrapper.text()).toContain(refusInexistant.qui_doit_agir);
    expect(wrapper.text()).toContain(refusInexistant.action_suivante);
    expect(wrapper.text()).not.toContain(messageSansRole);
    expect(wrapper.text()).not.toContain(libelleCatalogue("premiers_pas.vcenter"));
    expect(wrapper.text()).not.toContain(libelleCatalogue("projets.aucun"));
    expect(clientMock.lireSansRole).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});

describe("/sans-role pour la personne sans rôle", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/sans-role");
  });

  afterEach(() => {
    window.history.replaceState({}, "", "/");
  });

  it("garde le message sans rôle sur /sans-role", async () => {
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionSansRole() });
    clientMock.lireSansRole.mockResolvedValue({ ok: true, valeur: objetSansRole() });
    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain(messageSansRole);
    expect(wrapper.text()).not.toContain(refusInexistant.motif);
    wrapper.unmount();
  });
});
