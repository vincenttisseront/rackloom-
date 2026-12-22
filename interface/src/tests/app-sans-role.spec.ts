import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.vue";
import type { ErreurLisible, ReponsePremiersPas, ReponseSession } from "../echange/types";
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
  action_suivante: "Revenir à un écran de votre périmètre.",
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
      { cle: "ouvrir_premiers_pas", libelle: libelleCatalogue("action.ouvrir_premiers_pas") },
    ],
    destination: "premiers-pas",
    personne: {
      nom_affiche: "Admin Test Socle",
      roles_libelles: [libelleCatalogue("role.administrateur_plateforme")],
    },
    message_sans_role: null,
  };
}

function premiersPas(): ReponsePremiersPas {
  return {
    identite_lisible: libelleCatalogue("premiers_pas.ecran"),
    etat: "incomplet",
    libelle: libelleCatalogue("premiers_pas.ecran"),
    qui_doit_agir: libelleCatalogue("acteur.administrateur"),
    action_suivante: libelleCatalogue("suite.lire_premiers_pas"),
    actions_offertes: [],
    etapes: [
      {
        libelle: libelleCatalogue("premiers_pas.vcenter"),
        obligatoire: true,
        niveau: libelleCatalogue("integration.non_configure"),
        capacite: libelleCatalogue("capacite.non_disponible"),
      },
    ],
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

describe("écran sans rôle selon la personne", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/sans-role");
  });

  afterEach(() => {
    window.history.replaceState({}, "", "/");
  });

  it("laisse le refus serveur sur /sans-role pour un administrateur, sans Premiers pas", async () => {
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    clientMock.lireSansRole.mockResolvedValue({ ok: false, erreur: refusInexistant });
    clientMock.lirePremiersPas.mockResolvedValue({ ok: true, valeur: premiersPas() });
    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain(refusInexistant.motif);
    expect(wrapper.text()).toContain(refusInexistant.qui_doit_agir);
    expect(wrapper.text()).toContain(refusInexistant.action_suivante);
    expect(wrapper.text()).not.toContain(messageSansRole);
    expect(wrapper.text()).not.toContain(libelleCatalogue("premiers_pas.vcenter"));
    expect(window.location.pathname).toBe("/sans-role");
    wrapper.unmount();
  });

  it("garde l'écran sans rôle à l'arrivée, sans chemin demandé", async () => {
    window.history.replaceState({}, "", "/");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionSansRole() });
    clientMock.lireSansRole.mockResolvedValue({
      ok: true,
      valeur: {
        ...sessionSansRole(),
        etat: "sans_role",
        libelle: libelleCatalogue("role.sans_role"),
        message_sans_role: messageSansRole,
      },
    });
    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain(messageSansRole);
    expect(wrapper.text()).not.toContain(refusInexistant.motif);
    expect(clientMock.lireProjets).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("affiche le message catalogue complet pour une personne sans rôle", async () => {
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionSansRole() });
    clientMock.lireSansRole.mockResolvedValue({
      ok: true,
      valeur: {
        ...sessionSansRole(),
        etat: "sans_role",
        libelle: libelleCatalogue("role.sans_role"),
        message_sans_role: messageSansRole,
      },
    });
    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain(messageSansRole);
    expect(wrapper.text()).not.toContain(refusInexistant.motif);
    wrapper.unmount();
  });
});
