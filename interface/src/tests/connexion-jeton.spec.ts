import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.vue";
import type { ErreurLisible, ReponseAccueil, ReponseSession } from "../echange/types";
import { lireCatalogue } from "./lire-catalogue";

const catalogue = lireCatalogue();

function libelleCatalogue(cle: string): string {
  const valeur = catalogue[`libelles.${cle}`] ?? catalogue[cle];
  if (!valeur) throw new Error(`libellé absent du catalogue : ${cle}`);
  return valeur;
}

const echecConnexion: ErreurLisible = {
  motif: libelleCatalogue("motif.connexion_echouee"),
  qui_doit_agir: libelleCatalogue("acteur.personne"),
  action_suivante: libelleCatalogue("suite.s_adresser_admin"),
};

const clientMock = vi.hoisted(() => ({
  lireSession: vi.fn(),
  lireAccueil: vi.fn(),
  seConnecter: vi.fn(),
  lireDemonstration: vi.fn(),
  lirePremiersPas: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function accueilConnexion(): ReponseAccueil {
  return {
    identite_lisible: libelleCatalogue("appliance.amorcee"),
    etat: "amorcee",
    libelle: libelleCatalogue("appliance.amorcee"),
    qui_doit_agir: libelleCatalogue("acteur.personne"),
    action_suivante: libelleCatalogue("suite.se_connecter"),
    actions_offertes: [{ cle: "se_connecter", libelle: libelleCatalogue("action.se_connecter") }],
    destination: "connexion",
    sso: {
      libelle: libelleCatalogue("capacite.sso"),
      niveau_libelle: libelleCatalogue("capacite.non_disponible"),
    },
    annuaire: {
      libelle: libelleCatalogue("capacite.annuaire"),
      niveau_libelle: libelleCatalogue("capacite.non_disponible"),
    },
    champs: [
      { nom: "identifiant", libelle: libelleCatalogue("champ.identifiant") },
      { nom: "secret", libelle: libelleCatalogue("champ.secret_connexion"), secret: true },
    ],
  };
}

function sessionAdmin(): ReponseSession {
  return {
    identite_lisible: "Admin Test Socle",
    etat: "ouverte",
    libelle: libelleCatalogue("session.ouverte"),
    qui_doit_agir: "Admin Test Socle",
    action_suivante: libelleCatalogue("suite.lire_premiers_pas"),
    actions_offertes: [
      { cle: "se_deconnecter", libelle: libelleCatalogue("action.se_deconnecter") },
    ],
    destination: "premiers-pas",
    personne: {
      nom_affiche: "Admin Test Socle",
      roles_libelles: [libelleCatalogue("role.administrateur_plateforme")],
    },
  };
}

describe("jeton anonyme après un échec de connexion", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/");
    clientMock.lireSession.mockResolvedValue({
      ok: false,
      erreur: {
        motif: libelleCatalogue("session.exigee"),
        qui_doit_agir: libelleCatalogue("acteur.personne"),
        action_suivante: libelleCatalogue("suite.se_connecter"),
      },
    });
    clientMock.lireAccueil.mockResolvedValue({ ok: true, valeur: accueilConnexion() });
    clientMock.lireDemonstration.mockResolvedValue({
      ok: true,
      valeur: { bandeau: null, bandeau_demonstration: null },
    });
  });

  afterEach(() => {
    window.history.replaceState({}, "", "/");
  });

  it("relit l'accueil après un échec, puis accepte une reconnexion valide", async () => {
    const wrapper = mount(App);
    await flushPromises();
    expect(clientMock.lireAccueil).toHaveBeenCalledTimes(1);

    clientMock.seConnecter.mockResolvedValueOnce({ ok: false, erreur: echecConnexion });
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain(echecConnexion.motif);
    expect(wrapper.text()).not.toContain(libelleCatalogue("motif.csrf"));
    expect(clientMock.lireAccueil.mock.calls.length).toBeGreaterThan(1);

    clientMock.seConnecter.mockResolvedValueOnce({ ok: true, valeur: sessionAdmin() });
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    clientMock.lirePremiersPas.mockResolvedValue({
      ok: true,
      valeur: {
        identite_lisible: libelleCatalogue("premiers_pas.ecran"),
        etat: "incomplet",
        libelle: libelleCatalogue("premiers_pas.ecran"),
        qui_doit_agir: "Admin Test Socle",
        action_suivante: libelleCatalogue("suite.lire_premiers_pas"),
        actions_offertes: [],
        etapes: [],
      },
    });
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(clientMock.seConnecter).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).not.toContain(libelleCatalogue("motif.csrf"));
    wrapper.unmount();
  });
});
