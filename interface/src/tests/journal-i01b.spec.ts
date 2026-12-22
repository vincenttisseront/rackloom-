import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Journal from "../ecrans/Journal.vue";
import type { ActionOfferte, EntreeJournal, ReponseJournal } from "../echange/types";
import { lireCatalogue } from "./lire-catalogue";

const catalogue = lireCatalogue();

function libelleCatalogue(cle: string): string {
  const valeur = catalogue[`libelles.${cle}`] ?? catalogue[cle];
  if (!valeur) throw new Error(`libellé absent du catalogue : ${cle}`);
  return valeur;
}

function libelleFiltrerDepuisCatalogueOuReponse(action: ActionOfferte): string {
  return catalogue["libelles.action.filtrer"] ?? catalogue["action.filtrer"] ?? action.libelle;
}

const clientMock = vi.hoisted(() => ({
  lireJournal: vi.fn(),
  lireEntree: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function actionFiltrerServeur(): ActionOfferte {
  const depuisCatalogue = catalogue["libelles.action.filtrer"] ?? catalogue["action.filtrer"];
  return {
    cle: "filtrer",
    libelle: depuisCatalogue ?? "Filtre offert par le serveur",
  };
}

function entree(partiel: Partial<EntreeJournal> = {}): EntreeJournal {
  return {
    identite_lisible: libelleCatalogue("journal.action.connexion"),
    etat: "ajout_seul",
    libelle: libelleCatalogue("journal.action.connexion"),
    qui_doit_agir: "Admin Test Socle",
    action_suivante: libelleCatalogue("suite.lire_journal"),
    actions_offertes: [{ cle: "voir_detail", libelle: libelleCatalogue("action.voir_detail") }],
    date_heure: "22/12/2026 15:20",
    personne: "Admin Test Socle",
    action: libelleCatalogue("journal.action.connexion"),
    objet: libelleCatalogue("objet.session"),
    perimetre: libelleCatalogue("journal.perimetre.plateforme"),
    reference: "entree-1",
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
    detail: "La personne est connectée.",
    ...partiel,
  };
}

function journalAvec(partiel: Partial<ReponseJournal> = {}): ReponseJournal {
  const filtrer = actionFiltrerServeur();
  return {
    identite_lisible: libelleCatalogue("journal.ecran"),
    etat: "ajout_seul",
    libelle: libelleCatalogue("journal.ecran"),
    qui_doit_agir: "Admin Test Socle",
    action_suivante: libelleCatalogue("suite.lire_journal"),
    actions_offertes: [
      filtrer,
      { cle: "voir_detail", libelle: libelleCatalogue("action.voir_detail") },
      { cle: "se_deconnecter", libelle: libelleCatalogue("action.se_deconnecter") },
    ],
    perimetre: libelleCatalogue("journal.perimetre.plateforme"),
    perimetre_libelle: libelleCatalogue("journal.perimetre.plateforme"),
    entrees: [entree()],
    message: null,
    filtres: [
      { nom: "personne", libelle: libelleCatalogue("filtre.personne") },
      {
        nom: "periode",
        libelle: libelleCatalogue("filtre.periode"),
        valeurs: [
          libelleCatalogue("periode.aujourdhui"),
          libelleCatalogue("periode.hier"),
        ],
      },
    ],
    mention_filtre_projet: libelleCatalogue("journal.aucun_projet"),
    ajout_seul: libelleCatalogue("journal.ajout_seul"),
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
    ...partiel,
  };
}

describe("journal I01b : preuve, filtre et détail", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("montre le niveau de preuve renvoyé par le serveur sur chaque ligne", async () => {
    const premiere = entree({
      reference: "entree-1",
      niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
    });
    const seconde = entree({
      reference: "entree-2",
      action: libelleCatalogue("journal.action.deconnexion"),
      libelle: libelleCatalogue("journal.action.deconnexion"),
      niveau_preuve: libelleCatalogue("preuve.simule"),
    });
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({ entrees: [premiere, seconde] }),
    });
    const wrapper = mount(Journal);
    await flushPromises();
    const lignes = wrapper.findAll("table tbody tr");
    expect(lignes).toHaveLength(2);
    expect(lignes[0]?.text()).toContain(premiere.niveau_preuve);
    expect(lignes[1]?.text()).toContain(seconde.niveau_preuve);
    wrapper.unmount();
  });

  it("rend le bouton de filtre depuis l'action offerte, sans le titre de l'écran", async () => {
    const filtrer = actionFiltrerServeur();
    clientMock.lireJournal.mockResolvedValue({ ok: true, valeur: journalAvec() });
    const wrapper = mount(Journal);
    await flushPromises();
    const bouton = wrapper.get("form button[type='submit']");
    expect(bouton.text()).toBe(libelleFiltrerDepuisCatalogueOuReponse(filtrer));
    expect(bouton.text()).toBe(filtrer.libelle);
    expect(bouton.text()).not.toBe(libelleCatalogue("journal.ecran"));
    expect(wrapper.text()).not.toContain(libelleCatalogue("action.se_deconnecter"));
    wrapper.unmount();
  });

  it("n'affiche pas les actions de session ou de comptes renvoyées avec le journal", async () => {
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({
        actions_offertes: [
          actionFiltrerServeur(),
          { cle: "voir_detail", libelle: libelleCatalogue("action.voir_detail") },
          { cle: "se_deconnecter", libelle: libelleCatalogue("action.se_deconnecter") },
          { cle: "ouvrir_premiers_pas", libelle: libelleCatalogue("action.ouvrir_premiers_pas") },
          { cle: "ouvrir_projets", libelle: libelleCatalogue("action.ouvrir_projets") },
          { cle: "creer_compte", libelle: libelleCatalogue("action.creer_compte") },
          { cle: "attribuer_role", libelle: libelleCatalogue("action.attribuer_role") },
          { cle: "retirer_role", libelle: libelleCatalogue("action.retirer_role") },
          { cle: "consulter_journal", libelle: libelleCatalogue("action.consulter_journal") },
          { cle: "activer_demonstration", libelle: libelleCatalogue("action.activer_demonstration") },
        ],
      }),
    });
    const wrapper = mount(Journal);
    await flushPromises();
    const boutons = wrapper.findAll("button").map((bouton) => bouton.text());
    expect(boutons).toContain(actionFiltrerServeur().libelle);
    expect(boutons).toContain(libelleCatalogue("action.voir_detail"));
    expect(boutons).not.toContain(libelleCatalogue("action.creer_compte"));
    expect(boutons).not.toContain(libelleCatalogue("action.attribuer_role"));
    expect(boutons).not.toContain(libelleCatalogue("action.retirer_role"));
    expect(boutons).not.toContain(libelleCatalogue("action.se_deconnecter"));
    expect(boutons).not.toContain(libelleCatalogue("action.ouvrir_premiers_pas"));
    expect(boutons).not.toContain(libelleCatalogue("action.ouvrir_projets"));
    expect(boutons).not.toContain(libelleCatalogue("action.consulter_journal"));
    expect(boutons).not.toContain(libelleCatalogue("action.activer_demonstration"));
    wrapper.unmount();
  });

  it("n'invente pas le bouton de filtre si le serveur ne l'offre pas", async () => {
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({
        actions_offertes: [{ cle: "voir_detail", libelle: libelleCatalogue("action.voir_detail") }],
      }),
    });
    const wrapper = mount(Journal);
    await flushPromises();
    expect(wrapper.find("form button[type='submit']").exists()).toBe(false);
    expect(wrapper.text()).not.toContain(libelleCatalogue("journal.ecran") + "Filtrer");
    const boutons = wrapper.findAll("form button").map((bouton) => bouton.text());
    expect(boutons).not.toContain(libelleCatalogue("journal.ecran"));
    wrapper.unmount();
  });

  it("retire le détail lorsque le filtre vide la liste", async () => {
    clientMock.lireJournal.mockResolvedValue({ ok: true, valeur: journalAvec() });
    clientMock.lireEntree.mockResolvedValue({ ok: true, valeur: entree() });
    const wrapper = mount(Journal);
    await flushPromises();
    await wrapper.get("button.bouton.secondaire").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("La personne est connectée.");
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({
        entrees: [],
        message: libelleCatalogue("journal.filtre_vide"),
      }),
    });
    await wrapper.get("select[name='periode']").setValue(libelleCatalogue("periode.hier"));
    await flushPromises();
    expect(wrapper.text()).toContain(libelleCatalogue("journal.filtre_vide"));
    expect(wrapper.text()).toContain(libelleCatalogue("filtre.periode"));
    expect(wrapper.text()).not.toContain("La personne est connectée.");
    wrapper.unmount();
  });

  it("retire le détail lorsque le filtre exclut l'entrée ouverte", async () => {
    const ouverte = entree({ reference: "entree-1", detail: "Détail de l'entrée du jour." });
    const autre = entree({
      reference: "entree-2",
      personne: "Auditeur Test Socle",
      action: libelleCatalogue("journal.action.deconnexion"),
      detail: "Autre entrée.",
    });
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({ entrees: [ouverte, autre] }),
    });
    clientMock.lireEntree.mockResolvedValue({ ok: true, valeur: ouverte });
    const wrapper = mount(Journal);
    await flushPromises();
    await wrapper.findAll("button.bouton.secondaire")[0]?.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Détail de l'entrée du jour.");
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({ entrees: [autre] }),
    });
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Auditeur Test Socle");
    expect(wrapper.text()).not.toContain("Détail de l'entrée du jour.");
    wrapper.unmount();
  });

  it("n'affiche pas un détail dont la lecture se termine après un filtre qui vide la liste", async () => {
    const ouverte = entree({ detail: "Détail de l'entrée du jour." });
    let resoudreDetail: (valeur: { ok: true; valeur: EntreeJournal }) => void = () => undefined;
    clientMock.lireJournal.mockResolvedValue({ ok: true, valeur: journalAvec({ entrees: [ouverte] }) });
    clientMock.lireEntree.mockImplementation(
      () =>
        new Promise((resolve) => {
          resoudreDetail = resolve;
        }),
    );
    const wrapper = mount(Journal);
    await flushPromises();
    await wrapper.get("button.bouton.secondaire").trigger("click");
    await flushPromises();
    expect(wrapper.text()).not.toContain("Détail de l'entrée du jour.");
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({
        entrees: [],
        message: libelleCatalogue("journal.filtre_vide"),
      }),
    });
    await wrapper.get("select[name='periode']").setValue(libelleCatalogue("periode.hier"));
    await flushPromises();
    expect(wrapper.text()).toContain(libelleCatalogue("journal.filtre_vide"));
    resoudreDetail({ ok: true, valeur: ouverte });
    await flushPromises();
    expect(wrapper.text()).toContain(libelleCatalogue("journal.filtre_vide"));
    expect(wrapper.text()).toContain(libelleCatalogue("filtre.periode"));
    expect(wrapper.text()).not.toContain("Détail de l'entrée du jour.");
    wrapper.unmount();
  });

  it("n'affiche pas un détail dont la lecture se termine après un filtre qui exclut l'entrée", async () => {
    const ouverte = entree({ reference: "entree-1", detail: "Détail de l'entrée du jour." });
    const autre = entree({
      reference: "entree-2",
      personne: "Auditeur Test Socle",
      action: libelleCatalogue("journal.action.deconnexion"),
      detail: "Autre entrée.",
    });
    let resoudreDetail: (valeur: { ok: true; valeur: EntreeJournal }) => void = () => undefined;
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({ entrees: [ouverte, autre] }),
    });
    clientMock.lireEntree.mockImplementation(
      () =>
        new Promise((resolve) => {
          resoudreDetail = resolve;
        }),
    );
    const wrapper = mount(Journal);
    await flushPromises();
    await wrapper.findAll("button.bouton.secondaire")[0]?.trigger("click");
    await flushPromises();
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({ entrees: [autre] }),
    });
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Auditeur Test Socle");
    resoudreDetail({ ok: true, valeur: ouverte });
    await flushPromises();
    expect(wrapper.text()).toContain("Auditeur Test Socle");
    expect(wrapper.text()).not.toContain("Détail de l'entrée du jour.");
    wrapper.unmount();
  });
});
