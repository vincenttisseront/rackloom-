import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.vue";
import type {
  CompteVisible,
  ReponseComptes,
  ReponseJournal,
  ReponsePremiersPas,
  ReponseProjets,
  ReponseSession,
} from "../echange/types";
import { lireCatalogue } from "./lire-catalogue";

const catalogue = lireCatalogue();

function libelleCatalogue(cle: string): string {
  const valeur = catalogue[`libelles.${cle}`] ?? catalogue[cle];
  if (!valeur) throw new Error(`libellé absent du catalogue : ${cle}`);
  return valeur;
}

const clientMock = vi.hoisted(() => ({
  lireSession: vi.fn(),
  lireAccueil: vi.fn(),
  lireSansRole: vi.fn(),
  lirePremiersPas: vi.fn(),
  lireJournal: vi.fn(),
  lireProjets: vi.fn(),
  listerComptes: vi.fn(),
  lireCompte: vi.fn(),
  lireDemonstration: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function compterBoutons(wrapper: ReturnType<typeof mount>, libelle: string): number {
  return wrapper.findAll("button").filter((bouton) => bouton.text() === libelle).length;
}

function boutonHorsNav(wrapper: ReturnType<typeof mount>, libelle: string) {
  return wrapper.findAll("button").find((bouton) => {
    if (bouton.text() !== libelle) return false;
    return !bouton.element.closest("nav");
  });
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
      { cle: "ouvrir_premiers_pas", libelle: libelleCatalogue("action.ouvrir_premiers_pas") },
      { cle: "ouvrir_projets", libelle: libelleCatalogue("action.ouvrir_projets") },
      { cle: "creer_compte", libelle: libelleCatalogue("action.creer_compte") },
      { cle: "attribuer_role", libelle: libelleCatalogue("action.attribuer_role") },
      { cle: "retirer_role", libelle: libelleCatalogue("action.retirer_role") },
      { cle: "consulter_journal", libelle: libelleCatalogue("action.consulter_journal") },
      { cle: "activer_demonstration", libelle: libelleCatalogue("action.activer_demonstration") },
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
    message_sans_role: libelleCatalogue("sans_role.message"),
  };
}

function premiersPas(): ReponsePremiersPas {
  return {
    identite_lisible: libelleCatalogue("premiers_pas.ecran"),
    etat: "incomplet",
    libelle: libelleCatalogue("premiers_pas.ecran"),
    qui_doit_agir: "Admin Test Socle",
    action_suivante: libelleCatalogue("suite.lire_premiers_pas"),
    actions_offertes: sessionAdmin().actions_offertes,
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

function projetsAdmin(): ReponseProjets {
  return {
    identite_lisible: libelleCatalogue("ecran.projets"),
    etat: "vide",
    libelle: libelleCatalogue("projets.aucun"),
    message: libelleCatalogue("projets.aucun"),
    qui_doit_agir: libelleCatalogue("acteur.administrateur"),
    action_suivante: libelleCatalogue("suite.creation_projet_indisponible"),
    actions_offertes: sessionAdmin().actions_offertes,
    projets: [],
    creation: {
      libelle: libelleCatalogue("projets.creation"),
      capacite: libelleCatalogue("capacite.non_disponible"),
      niveau: libelleCatalogue("capacite.non_disponible"),
      niveau_libelle: libelleCatalogue("capacite.non_disponible"),
      actions_offertes: [],
    },
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
  };
}

function journalAdmin(): ReponseJournal {
  const filtrerLibelle =
    catalogue["libelles.action.filtrer"] ?? catalogue["action.filtrer"] ?? "Filtre offert par le serveur";
  return {
    identite_lisible: libelleCatalogue("journal.ecran"),
    etat: "ajout_seul",
    libelle: libelleCatalogue("journal.ecran"),
    qui_doit_agir: "Admin Test Socle",
    action_suivante: libelleCatalogue("suite.lire_journal"),
    actions_offertes: [
      ...sessionAdmin().actions_offertes,
      { cle: "filtrer", libelle: filtrerLibelle },
      { cle: "voir_detail", libelle: libelleCatalogue("action.voir_detail") },
    ],
    perimetre: libelleCatalogue("journal.perimetre.plateforme"),
    entrees: [
      {
        identite_lisible: libelleCatalogue("journal.action.connexion"),
        etat: "ajout_seul",
        libelle: libelleCatalogue("journal.action.connexion"),
        qui_doit_agir: "Admin Test Socle",
        action_suivante: libelleCatalogue("suite.lire_journal"),
        actions_offertes: [
          { cle: "voir_detail", libelle: libelleCatalogue("action.voir_detail") },
        ],
        date_heure: "22/12/2026 15:20",
        personne: "Admin Test Socle",
        action: libelleCatalogue("journal.action.connexion"),
        objet: libelleCatalogue("objet.session"),
        reference: "entree-1",
        niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
      },
    ],
    filtres: [{ nom: "personne", libelle: libelleCatalogue("filtre.personne") }],
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
  };
}

function compteSansRole(): CompteVisible {
  return {
    identite_lisible: "Auditeur Test Socle",
    etat: "sans_role",
    libelle: libelleCatalogue("compte.sans_role"),
    qui_doit_agir: libelleCatalogue("acteur.administrateur"),
    action_suivante: libelleCatalogue("suite.attribuer_role"),
    actions_offertes: [
      { cle: "retirer_compte", libelle: libelleCatalogue("action.retirer_compte") },
      { cle: "attribuer_role", libelle: libelleCatalogue("action.attribuer_role") },
    ],
    reference: "compte-auditeur",
    nom_affiche: "Auditeur Test Socle",
    identifiant: "auditeur@rackloom.demo.invalid",
    roles: [],
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
  };
}

function compteAvecRole(): CompteVisible {
  return {
    ...compteSansRole(),
    etat: "actif",
    libelle: libelleCatalogue("compte.actif"),
    roles: [{ libelle: libelleCatalogue("role.auditeur") }],
    actions_offertes: [
      { cle: "retirer_compte", libelle: libelleCatalogue("action.retirer_compte") },
      { cle: "attribuer_role", libelle: libelleCatalogue("action.attribuer_role") },
      { cle: "retirer_role", libelle: libelleCatalogue("action.retirer_role") },
    ],
  };
}

function listeComptes(compte: CompteVisible): ReponseComptes {
  return {
    identite_lisible: libelleCatalogue("ecran.comptes"),
    etat: "liste",
    libelle: libelleCatalogue("ecran.comptes"),
    qui_doit_agir: libelleCatalogue("acteur.administrateur"),
    action_suivante: libelleCatalogue("suite.attribuer_role"),
    actions_offertes: sessionAdmin().actions_offertes,
    comptes: [compte],
    champs_creation: [
      { nom: "nom_affiche", libelle: libelleCatalogue("champ.nom_affiche") },
      { nom: "identifiant", libelle: libelleCatalogue("champ.identifiant") },
      { nom: "secret", libelle: libelleCatalogue("champ.secret_initial"), secret: true },
      { nom: "confirmation", libelle: libelleCatalogue("champ.confirmation_secret"), secret: true },
    ],
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
  };
}

describe("actions offertes uniques", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    clientMock.lirePremiersPas.mockResolvedValue({ ok: true, valeur: premiersPas() });
    clientMock.lireJournal.mockResolvedValue({ ok: true, valeur: journalAdmin() });
    clientMock.lireProjets.mockResolvedValue({ ok: true, valeur: projetsAdmin() });
    clientMock.listerComptes.mockResolvedValue({ ok: true, valeur: listeComptes(compteSansRole()) });
    clientMock.lireCompte.mockResolvedValue({ ok: true, valeur: compteSansRole() });
    clientMock.lireSansRole.mockResolvedValue({
      ok: true,
      valeur: {
        ...sessionSansRole(),
        etat: "sans_role",
        libelle: libelleCatalogue("role.sans_role"),
      },
    });
  });

  afterEach(() => {
    window.history.replaceState({}, "", "/");
  });

  it("n'affiche Se déconnecter qu'une fois sur Premiers pas", async () => {
    window.history.replaceState({}, "", "/premiers-pas");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    const wrapper = mount(App);
    await flushPromises();
    expect(compterBoutons(wrapper, libelleCatalogue("action.se_deconnecter"))).toBe(1);
    expect(wrapper.get("nav").text()).toContain(libelleCatalogue("action.se_deconnecter"));
    wrapper.unmount();
  });

  it("n'affiche Créer un compte qu'une fois sur Premiers pas, hors de l'en-tête", async () => {
    window.history.replaceState({}, "", "/premiers-pas");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    const wrapper = mount(App);
    await flushPromises();
    expect(compterBoutons(wrapper, libelleCatalogue("action.creer_compte"))).toBe(1);
    expect(wrapper.get("nav").text()).not.toContain(libelleCatalogue("action.creer_compte"));
    expect(wrapper.get("nav").text()).toContain(libelleCatalogue("action.ouvrir_premiers_pas"));
    expect(wrapper.get("nav").text()).toContain(libelleCatalogue("action.consulter_journal"));
    wrapper.unmount();
  });

  it("garde Créer un compte visible une fois sur Projets, hors de l'en-tête", async () => {
    window.history.replaceState({}, "", "/projets");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    const wrapper = mount(App);
    await flushPromises();
    expect(compterBoutons(wrapper, libelleCatalogue("action.creer_compte"))).toBe(1);
    expect(wrapper.get("nav").text()).not.toContain(libelleCatalogue("action.creer_compte"));
    expect(wrapper.get("nav").text()).toContain(libelleCatalogue("action.se_deconnecter"));
    wrapper.unmount();
  });

  it("garde Créer un compte visible une fois après lecture du journal", async () => {
    window.history.replaceState({}, "", "/journal");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    const wrapper = mount(App);
    await flushPromises();
    expect(wrapper.text()).toContain(libelleCatalogue("journal.ecran"));
    expect(compterBoutons(wrapper, libelleCatalogue("action.creer_compte"))).toBe(1);
    expect(wrapper.get("nav").text()).not.toContain(libelleCatalogue("action.creer_compte"));
    expect(compterBoutons(wrapper, libelleCatalogue("action.se_deconnecter"))).toBe(1);
    expect(wrapper.get("nav").text()).toContain(libelleCatalogue("action.se_deconnecter"));
    expect(compterBoutons(wrapper, libelleCatalogue("action.filtrer"))).toBe(1);
    expect(compterBoutons(wrapper, libelleCatalogue("action.voir_detail"))).toBe(1);
    wrapper.unmount();
  });

  it("ouvre les comptes au clic de Créer un compte depuis le journal", async () => {
    window.history.replaceState({}, "", "/journal");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    const wrapper = mount(App);
    await flushPromises();
    const bouton = boutonHorsNav(wrapper, libelleCatalogue("action.creer_compte"));
    expect(bouton).toBeTruthy();
    await bouton!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain(libelleCatalogue("ecran.comptes"));
    expect(compterBoutons(wrapper, libelleCatalogue("action.creer_compte"))).toBe(1);
    expect(wrapper.get("nav").text()).not.toContain(libelleCatalogue("action.creer_compte"));
    expect(clientMock.listerComptes).toHaveBeenCalled();
    wrapper.unmount();
  });

  it("ouvre les comptes au clic de Créer un compte depuis Premiers pas et Projets", async () => {
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });

    window.history.replaceState({}, "", "/premiers-pas");
    const premiers = mount(App);
    await flushPromises();
    await boutonHorsNav(premiers, libelleCatalogue("action.creer_compte"))!.trigger("click");
    await flushPromises();
    expect(premiers.text()).toContain(libelleCatalogue("ecran.comptes"));
    premiers.unmount();

    window.history.replaceState({}, "", "/projets");
    const projets = mount(App);
    await flushPromises();
    await boutonHorsNav(projets, libelleCatalogue("action.creer_compte"))!.trigger("click");
    await flushPromises();
    expect(projets.text()).toContain(libelleCatalogue("ecran.comptes"));
    projets.unmount();
  });

  it("n'affiche Créer un compte qu'une fois sur l'objet Comptes", async () => {
    window.history.replaceState({}, "", "/comptes");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    const wrapper = mount(App);
    await flushPromises();
    expect(compterBoutons(wrapper, libelleCatalogue("action.creer_compte"))).toBe(1);
    expect(wrapper.get("nav").text()).not.toContain(libelleCatalogue("action.creer_compte"));
    expect(wrapper.get("form").text()).toContain(libelleCatalogue("action.creer_compte"));
    expect(compterBoutons(wrapper, libelleCatalogue("action.se_deconnecter"))).toBe(1);
    wrapper.unmount();
  });

  it("garde Attribuer un rôle et Retirer un rôle utilisables une fois sur la fiche", async () => {
    window.history.replaceState({}, "", "/comptes");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    clientMock.listerComptes.mockResolvedValue({ ok: true, valeur: listeComptes(compteAvecRole()) });
    clientMock.lireCompte.mockResolvedValue({ ok: true, valeur: compteAvecRole() });
    const wrapper = mount(App);
    await flushPromises();
    await wrapper.get("button.bouton.secondaire").trigger("click");
    await flushPromises();
    const fiche = wrapper.findAll("section.carte")[1];
    expect(fiche).toBeTruthy();
    expect(compterBoutons(wrapper, libelleCatalogue("action.attribuer_role"))).toBe(1);
    expect(compterBoutons(wrapper, libelleCatalogue("action.retirer_role"))).toBe(1);
    expect(fiche!.text()).toContain(libelleCatalogue("action.attribuer_role"));
    expect(fiche!.text()).toContain(libelleCatalogue("action.retirer_role"));
    await fiche!
      .findAll("button")
      .find((bouton) => bouton.text() === libelleCatalogue("action.attribuer_role"))!
      .trigger("click");
    await flushPromises();
    expect(wrapper.find("form.preuve").exists()).toBe(true);
    wrapper.unmount();
  });

  it("n'affiche Se déconnecter qu'une fois sur le journal", async () => {
    window.history.replaceState({}, "", "/journal");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionAdmin() });
    const wrapper = mount(App);
    await flushPromises();
    expect(compterBoutons(wrapper, libelleCatalogue("action.se_deconnecter"))).toBe(1);
    expect(wrapper.get("nav").text()).toContain(libelleCatalogue("action.se_deconnecter"));
    wrapper.unmount();
  });

  it("n'affiche Se déconnecter qu'une fois pour la personne sans rôle", async () => {
    window.history.replaceState({}, "", "/sans-role");
    clientMock.lireSession.mockResolvedValue({ ok: true, valeur: sessionSansRole() });
    const wrapper = mount(App);
    await flushPromises();
    expect(compterBoutons(wrapper, libelleCatalogue("action.se_deconnecter"))).toBe(1);
    expect(wrapper.get("nav").text()).toContain(libelleCatalogue("action.se_deconnecter"));
    expect(wrapper.text()).toContain(libelleCatalogue("sans_role.message"));
    wrapper.unmount();
  });
});
