import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PremiersPas from "../ecrans/PremiersPas.vue";
import type { ReponsePremiersPas } from "../echange/types";
import { lireCatalogue } from "./lire-catalogue";

const catalogue = lireCatalogue();

function libelleCatalogue(cle: string): string {
  const valeur = catalogue[`libelles.${cle}`] ?? catalogue[cle];
  if (!valeur) throw new Error(`libellé absent du catalogue : ${cle}`);
  return valeur;
}

const clientMock = vi.hoisted(() => ({
  lirePremiersPas: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function objetPremiersPas(): ReponsePremiersPas {
  const niveauProjet = libelleCatalogue("premiers_pas.aucun_projet");
  const dateVerification = "22/12 à 15:20";
  return {
    identite_lisible: libelleCatalogue("premiers_pas.ecran"),
    etat: "incomplet",
    libelle: libelleCatalogue("premiers_pas.ecran"),
    qui_doit_agir: libelleCatalogue("acteur.administrateur"),
    action_suivante: libelleCatalogue("suite.lire_premiers_pas"),
    actions_offertes: [],
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
    source: libelleCatalogue("source.faits_integration"),
    date: "22/12/2026 15:20",
    fraicheur: libelleCatalogue("preuve.reel_non_verifie"),
    aucun_ecran_ne_dit_prete: true,
    etapes: [
      {
        libelle: libelleCatalogue("premiers_pas.vcenter"),
        obligatoire: true,
        niveau: libelleCatalogue("integration.non_configure"),
        capacite: libelleCatalogue("capacite.non_disponible"),
        faite: false,
        source: libelleCatalogue("source.faits_integration"),
        date: "22/12/2026 15:20",
        date_verification: dateVerification,
        libelle_affichage: `${libelleCatalogue("integration.non_configure")}, ${libelleCatalogue("premiers_pas.verifie_le")} ${dateVerification}`,
        niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
        fraicheur: libelleCatalogue("preuve.reel_non_verifie"),
      },
      {
        libelle: libelleCatalogue("premiers_pas.projet"),
        obligatoire: true,
        niveau: niveauProjet,
        capacite: libelleCatalogue("capacite.non_disponible"),
        faite: false,
        source: libelleCatalogue("source.projets_appliance"),
        date: "22/12/2026 15:20",
        date_verification: dateVerification,
        libelle_affichage: `${niveauProjet}, ${libelleCatalogue("premiers_pas.verifie_le")} ${dateVerification}`,
        niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
        fraicheur: libelleCatalogue("preuve.reel_non_verifie"),
      },
      {
        libelle: libelleCatalogue("premiers_pas.github"),
        obligatoire: true,
        niveau: libelleCatalogue("integration.non_verifie"),
        capacite: libelleCatalogue("capacite.non_disponible"),
        faite: false,
        source: libelleCatalogue("source.faits_integration"),
        date: "22/12/2026 15:20",
        date_verification: dateVerification,
        libelle_affichage: `${libelleCatalogue("integration.non_verifie")}, ${libelleCatalogue("premiers_pas.lu_le")} ${dateVerification}`,
        niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
        fraicheur: libelleCatalogue("integration.non_verifie"),
      },
    ],
  };
}

describe("Premiers pas : source et date de vérification", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("affiche la source et la date renvoyées par le serveur pour chaque étape", async () => {
    const objet = objetPremiersPas();
    clientMock.lirePremiersPas.mockResolvedValue({ ok: true, valeur: objet });
    const wrapper = mount(PremiersPas);
    await flushPromises();
    const texte = wrapper.text();
    expect(texte).toContain(objet.source);
    expect(texte).toContain(objet.date);
    for (const etape of objet.etapes) {
      expect(texte).toContain(etape.libelle_affichage);
      expect(texte).toContain(etape.source);
      expect(texte).toContain(etape.date);
      expect(texte).toContain(etape.date_verification);
      expect(texte).toContain(etape.niveau);
      expect(texte).toContain(etape.niveau_preuve);
    }
    expect(texte).toContain(
      `${libelleCatalogue("premiers_pas.aucun_projet")}, ${libelleCatalogue("premiers_pas.verifie_le")} 22/12 à 15:20`,
    );
    expect(texte).not.toMatch(/\bfait\b/i);
    expect(texte).not.toMatch(/prête/i);
    wrapper.unmount();
  });

  it("affiche le niveau serveur d'une étape non vérifiée, jamais fait", async () => {
    const objet = objetPremiersPas();
    clientMock.lirePremiersPas.mockResolvedValue({ ok: true, valeur: objet });
    const wrapper = mount(PremiersPas);
    await flushPromises();
    expect(wrapper.text()).toContain(libelleCatalogue("integration.non_verifie"));
    expect(wrapper.text()).toContain(libelleCatalogue("integration.non_configure"));
    expect(wrapper.text()).not.toMatch(/\bfait\b/i);
    wrapper.unmount();
  });
});
