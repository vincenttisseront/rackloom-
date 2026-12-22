import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Journal from "../ecrans/Journal.vue";
import type { ReponseJournal } from "../echange/types";
import { lireCatalogue } from "./lire-catalogue";

const catalogue = lireCatalogue();

function libelleCatalogue(cle: string): string {
  const valeur = catalogue[`libelles.${cle}`] ?? catalogue[cle];
  if (!valeur) throw new Error(`libellé absent du catalogue : ${cle}`);
  return valeur;
}

function periodesCatalogue(): string[] {
  return [0, 1, 2, 3]
    .map((i) => catalogue[`periodes_journal[${i}]`])
    .filter((valeur): valeur is string => Boolean(valeur));
}

const clientMock = vi.hoisted(() => ({
  lireJournal: vi.fn(),
  lireEntree: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function journalAvec(partiel: Partial<ReponseJournal> = {}): ReponseJournal {
  const periodes = periodesCatalogue();
  return {
    identite_lisible: libelleCatalogue("journal.ecran"),
    etat: "ajout_seul",
    libelle: libelleCatalogue("journal.ecran"),
    qui_doit_agir: libelleCatalogue("acteur.auditeur"),
    action_suivante: libelleCatalogue("suite.lire_journal"),
    actions_offertes: [],
    perimetre: libelleCatalogue("journal.perimetre.plateforme"),
    perimetre_libelle: libelleCatalogue("journal.perimetre.plateforme"),
    entrees: [
      {
        identite_lisible: libelleCatalogue("journal.action.connexion"),
        etat: "ajout_seul",
        libelle: libelleCatalogue("journal.action.connexion"),
        qui_doit_agir: libelleCatalogue("acteur.auditeur"),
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
    message: null,
    filtres: [
      { nom: "personne", libelle: libelleCatalogue("filtre.personne") },
      { nom: "action", libelle: libelleCatalogue("filtre.action") },
      { nom: "projet", libelle: libelleCatalogue("filtre.projet") },
      {
        nom: "periode",
        libelle: libelleCatalogue("filtre.periode"),
        valeurs: periodes,
      },
    ],
    periodes_acceptees: periodes,
    mention_filtre_projet: libelleCatalogue("journal.aucun_projet"),
    ajout_seul: libelleCatalogue("journal.ajout_seul"),
    aucun_projet: true,
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
    ...partiel,
  };
}

describe("filtre Période du journal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("affiche les périodes renvoyées par le serveur et envoie la période choisie", async () => {
    const periodes = periodesCatalogue();
    expect(periodes).toEqual([
      libelleCatalogue("periode.aujourdhui"),
      libelleCatalogue("periode.hier"),
      libelleCatalogue("periode.sept_jours"),
      libelleCatalogue("periode.trente_jours"),
    ]);
    clientMock.lireJournal.mockResolvedValue({ ok: true, valeur: journalAvec() });
    const wrapper = mount(Journal);
    await flushPromises();
    const select = wrapper.get("select[name='periode']");
    for (const periode of periodes) {
      expect(select.text()).toContain(periode);
    }
    clientMock.lireJournal.mockResolvedValue({
      ok: true,
      valeur: journalAvec({
        entrees: [],
        message: libelleCatalogue("journal.filtre_vide"),
      }),
    });
    await select.setValue(libelleCatalogue("periode.hier"));
    await flushPromises();
    expect(clientMock.lireJournal).toHaveBeenLastCalledWith({
      periode: libelleCatalogue("periode.hier"),
    });
    expect(wrapper.text()).toContain(libelleCatalogue("journal.filtre_vide"));
    expect(wrapper.find("table").exists()).toBe(false);
    wrapper.unmount();
  });

  it("affiche la liste réellement renvoyée après le filtre", async () => {
    clientMock.lireJournal.mockResolvedValue({ ok: true, valeur: journalAvec() });
    const wrapper = mount(Journal);
    await flushPromises();
    expect(wrapper.text()).toContain("Admin Test Socle");
    expect(wrapper.text()).toContain(libelleCatalogue("journal.action.connexion"));
    wrapper.unmount();
  });
});
