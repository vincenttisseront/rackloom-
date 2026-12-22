import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Comptes from "../ecrans/Comptes.vue";
import Projets from "../ecrans/Projets.vue";
import SansRole from "../ecrans/SansRole.vue";
import { appliquerBandeau, sessionVue } from "../etat";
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
  action_suivante: "Revenir à un écran de votre périmètre.",
};

const refusAuditeur: ErreurLisible = {
  motif: libelleCatalogue("motif.auditeur_lecture"),
  qui_doit_agir: libelleCatalogue("acteur.administrateur"),
  action_suivante: libelleCatalogue("suite.s_adresser_admin"),
};

const messageSansRole = libelleCatalogue("sans_role.message");

const clientMock = vi.hoisted(() => ({
  lireSansRole: vi.fn(),
  lireProjets: vi.fn(),
  listerComptes: vi.fn(),
  lireCompte: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function objetSansRole(): ReponseSession {
  return {
    identite_lisible: "Sans Rôle",
    etat: "sans_role",
    libelle: libelleCatalogue("role.sans_role"),
    qui_doit_agir: libelleCatalogue("acteur.sans_role"),
    action_suivante: libelleCatalogue("suite.s_adresser_admin"),
    actions_offertes: [
      {
        cle: "se_deconnecter",
        libelle: libelleCatalogue("action.se_deconnecter"),
      },
    ],
    destination: "sans-role",
    message_sans_role: messageSansRole,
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
    actions_offertes: [
      {
        cle: "ouvrir_projets",
        libelle: libelleCatalogue("action.ouvrir_projets"),
      },
    ],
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

describe("refus et objets d'écran", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("affiche le message catalogue pour une personne vraiment sans rôle", async () => {
    clientMock.lireSansRole.mockResolvedValue({ ok: true, valeur: objetSansRole() });
    const wrapper = mount(SansRole);
    await flushPromises();
    expect(wrapper.text()).toContain(messageSansRole);
    expect(wrapper.text()).not.toContain(refusInexistant.motif);
  });

  it("affiche le motif serveur si l'écran sans rôle n'existe pas", async () => {
    clientMock.lireSansRole.mockResolvedValue({ ok: false, erreur: refusInexistant });
    const wrapper = mount(SansRole);
    await flushPromises();
    expect(wrapper.text()).toContain(refusInexistant.motif);
    expect(wrapper.text()).toContain(refusInexistant.qui_doit_agir);
    expect(wrapper.text()).toContain(refusInexistant.action_suivante);
    expect(wrapper.text()).not.toContain(messageSansRole);
    expect(wrapper.emitted("refus")?.[0]?.[0]).toEqual(refusInexistant);
  });

  it("affiche l'objet Projets du serveur, sans Premiers pas", async () => {
    clientMock.lireProjets.mockResolvedValue({ ok: true, valeur: objetProjets() });
    const wrapper = mount(Projets);
    await flushPromises();
    expect(clientMock.lireProjets).toHaveBeenCalledOnce();
    expect(wrapper.text()).toContain(objetProjets().libelle);
    expect(wrapper.text()).toContain(objetProjets().creation.niveau_libelle);
    expect(wrapper.text()).toContain(objetProjets().qui_doit_agir);
    expect(wrapper.text()).toContain(objetProjets().action_suivante);
    expect(wrapper.text()).not.toContain("Premiers pas");
    expect(wrapper.text()).not.toContain("Connecter vCenter");
    expect(wrapper.findAll("article.etape")).toHaveLength(1);
  });

  it("affiche le refus serveur sur Projets sans écran de substitution", async () => {
    clientMock.lireProjets.mockResolvedValue({ ok: false, erreur: refusInexistant });
    const wrapper = mount(Projets);
    await flushPromises();
    expect(wrapper.text()).toContain(refusInexistant.motif);
    expect(wrapper.text()).toContain(refusInexistant.qui_doit_agir);
    expect(wrapper.text()).toContain(refusInexistant.action_suivante);
    expect(wrapper.text()).not.toContain("Premiers pas");
    expect(wrapper.text()).not.toContain("Connecter vCenter");
  });

  it("affiche le refus serveur lorsqu'un auditeur ouvre les comptes", async () => {
    clientMock.listerComptes.mockResolvedValue({ ok: false, erreur: refusAuditeur });
    const wrapper = mount(Comptes);
    await flushPromises();
    expect(wrapper.text()).toContain(refusAuditeur.motif);
    expect(wrapper.text()).toContain(refusAuditeur.qui_doit_agir);
    expect(wrapper.text()).toContain(refusAuditeur.action_suivante);
    expect(wrapper.find("table").exists()).toBe(false);
    expect(wrapper.text()).not.toContain(libelleCatalogue("action.creer_compte"));
  });

  it("masque le bandeau lorsque le serveur renvoie son absence", () => {
    appliquerBandeau({
      visible: true,
      libelle: libelleCatalogue("demonstration.actif"),
    });
    expect(sessionVue.bandeau.visible).toBe(true);
    appliquerBandeau(null);
    expect(sessionVue.bandeau.visible).toBe(false);
    expect(sessionVue.bandeau.libelle).toBe("");
  });
});
