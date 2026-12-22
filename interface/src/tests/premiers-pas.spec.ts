import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PremiersPas from "../ecrans/PremiersPas.vue";
import Journal from "../ecrans/Journal.vue";
import Comptes from "../ecrans/Comptes.vue";
import Projets from "../ecrans/Projets.vue";
import SansRole from "../ecrans/SansRole.vue";
import type {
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

const INSTANT_DATE = "22/12 à 15:20";

function dateSelonNiveau(niveau: "reel_verifie" | "reel_non_verifie" | "simule"): string {
  if (niveau === "reel_verifie") {
    return `${libelleCatalogue("date.verifie_le")} ${INSTANT_DATE}`;
  }
  if (niveau === "simule") {
    return `${libelleCatalogue("date.simule_le")} ${INSTANT_DATE}`;
  }
  return `${libelleCatalogue("date.releve_le")} ${INSTANT_DATE} ${libelleCatalogue("date.non_verifie")}`;
}

const clientMock = vi.hoisted(() => ({
  lirePremiersPas: vi.fn(),
  lireJournal: vi.fn(),
  listerComptes: vi.fn(),
  lireProjets: vi.fn(),
  lireSansRole: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

function objetPremiersPas(
  niveau: "reel_verifie" | "reel_non_verifie" | "simule" = "reel_non_verifie",
): ReponsePremiersPas {
  const niveauProjet = libelleCatalogue("premiers_pas.aucun_projet");
  const dateVerification = dateSelonNiveau(niveau);
  const niveauPreuve =
    niveau === "reel_verifie"
      ? libelleCatalogue("preuve.reel_verifie")
      : niveau === "simule"
        ? libelleCatalogue("preuve.simule")
        : libelleCatalogue("preuve.reel_non_verifie");
  const niveauEtape = libelleCatalogue("integration.non_configure");
  return {
    identite_lisible: libelleCatalogue("premiers_pas.ecran"),
    etat: "incomplet",
    libelle: libelleCatalogue("premiers_pas.ecran"),
    qui_doit_agir: libelleCatalogue("acteur.administrateur"),
    action_suivante: libelleCatalogue("suite.lire_premiers_pas"),
    actions_offertes: [],
    niveau_preuve: niveauPreuve,
    source: libelleCatalogue("source.faits_integration"),
    date: "22/12/2026 15:20",
    fraicheur: niveauPreuve,
    aucun_ecran_ne_dit_prete: true,
    etapes: [
      {
        libelle: libelleCatalogue("premiers_pas.vcenter"),
        obligatoire: true,
        niveau: niveauEtape,
        capacite: libelleCatalogue("capacite.non_disponible"),
        faite: false,
        source: libelleCatalogue("source.faits_integration"),
        date: "22/12/2026 15:20",
        date_verification: dateVerification,
        libelle_affichage: `${niveauEtape}, ${dateVerification}`,
        niveau_preuve: niveauPreuve,
        fraicheur: niveauPreuve,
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
        libelle_affichage: `${niveauProjet}, ${dateVerification}`,
        niveau_preuve: niveauPreuve,
        fraicheur: niveauPreuve,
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
        libelle_affichage: `${libelleCatalogue("integration.non_verifie")}, ${dateVerification}`,
        niveau_preuve: niveauPreuve,
        fraicheur: libelleCatalogue("integration.non_verifie"),
      },
    ],
  };
}

function journalI01(): ReponseJournal {
  return {
    identite_lisible: libelleCatalogue("journal.ecran"),
    etat: "ajout_seul",
    libelle: libelleCatalogue("journal.ecran"),
    qui_doit_agir: libelleCatalogue("acteur.auditeur"),
    action_suivante: libelleCatalogue("suite.lire_journal"),
    actions_offertes: [],
    perimetre: libelleCatalogue("journal.perimetre.plateforme"),
    perimetre_libelle: libelleCatalogue("journal.perimetre.plateforme"),
    entrees: [],
    message: libelleCatalogue("journal.vide"),
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
  };
}

function comptesI01(): ReponseComptes {
  return {
    identite_lisible: libelleCatalogue("ecran.comptes"),
    etat: "liste",
    libelle: libelleCatalogue("ecran.comptes"),
    qui_doit_agir: libelleCatalogue("acteur.administrateur"),
    action_suivante: libelleCatalogue("suite.attribuer_role"),
    actions_offertes: [],
    comptes: [],
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
  };
}

function projetsI01(): ReponseProjets {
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
  };
}

function sansRoleI01(): ReponseSession {
  return {
    identite_lisible: "Sans Role Test Socle",
    etat: "sans_role",
    libelle: libelleCatalogue("role.sans_role"),
    qui_doit_agir: libelleCatalogue("acteur.sans_role"),
    action_suivante: libelleCatalogue("suite.s_adresser_admin"),
    actions_offertes: [],
    destination: "sans-role",
    message_sans_role: libelleCatalogue("sans_role.message"),
    niveau_preuve: libelleCatalogue("preuve.reel_non_verifie"),
  };
}

describe("Premiers pas : source et date de vérification", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("affiche la source et la date renvoyées par le serveur pour chaque étape", async () => {
    const objet = objetPremiersPas("reel_non_verifie");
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
    expect(texte).toContain(dateSelonNiveau("reel_non_verifie"));
    expect(texte).not.toContain(libelleCatalogue("date.verifie_le"));
    expect(texte).not.toMatch(/\bfait\b/i);
    expect(texte).not.toMatch(/prête/i);
    wrapper.unmount();
  });

  it("affiche le niveau serveur d'une étape non vérifiée, jamais fait", async () => {
    const objet = objetPremiersPas("reel_non_verifie");
    clientMock.lirePremiersPas.mockResolvedValue({ ok: true, valeur: objet });
    const wrapper = mount(PremiersPas);
    await flushPromises();
    expect(wrapper.text()).toContain(libelleCatalogue("integration.non_verifie"));
    expect(wrapper.text()).toContain(libelleCatalogue("integration.non_configure"));
    expect(wrapper.text()).not.toMatch(/\bfait\b/i);
    wrapper.unmount();
  });

  it("affiche « Relevé le … (non vérifié) » pour une lecture I01 réel non vérifié, jamais « Vérifié le »", async () => {
    const objet = objetPremiersPas("reel_non_verifie");
    clientMock.lirePremiersPas.mockResolvedValue({ ok: true, valeur: objet });
    const wrapper = mount(PremiersPas);
    await flushPromises();
    const texte = wrapper.text();
    const attendu = dateSelonNiveau("reel_non_verifie");
    expect(attendu.startsWith(libelleCatalogue("date.releve_le"))).toBe(true);
    expect(attendu).toContain(libelleCatalogue("date.non_verifie"));
    expect(texte).toContain(attendu);
    expect(texte).not.toContain(libelleCatalogue("date.verifie_le"));
    expect(texte).not.toContain(libelleCatalogue("date.simule_le"));
    wrapper.unmount();
  });

  it("affiche « Vérifié le … » lorsque la réponse figée est réel vérifié", async () => {
    const objet = objetPremiersPas("reel_verifie");
    clientMock.lirePremiersPas.mockResolvedValue({ ok: true, valeur: objet });
    const wrapper = mount(PremiersPas);
    await flushPromises();
    const texte = wrapper.text();
    const attendu = dateSelonNiveau("reel_verifie");
    expect(attendu.startsWith(libelleCatalogue("date.verifie_le"))).toBe(true);
    expect(texte).toContain(attendu);
    expect(texte).toContain(objet.etapes[0]?.libelle_affichage);
    expect(texte).not.toContain(libelleCatalogue("date.releve_le"));
    expect(texte).not.toContain(libelleCatalogue("date.simule_le"));
    wrapper.unmount();
  });

  it("affiche « Simulé le … » lorsque la réponse figée est simulée", async () => {
    const objet = objetPremiersPas("simule");
    clientMock.lirePremiersPas.mockResolvedValue({ ok: true, valeur: objet });
    const wrapper = mount(PremiersPas);
    await flushPromises();
    const texte = wrapper.text();
    const attendu = dateSelonNiveau("simule");
    expect(attendu.startsWith(libelleCatalogue("date.simule_le"))).toBe(true);
    expect(texte).toContain(attendu);
    expect(texte).toContain(objet.etapes[0]?.libelle_affichage);
    expect(texte).not.toContain(libelleCatalogue("date.verifie_le"));
    expect(texte).not.toContain(libelleCatalogue("date.releve_le"));
    wrapper.unmount();
  });
});

describe("autres écrans I01 : aucune date de vérification composée", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("n'invente aucun libellé de date de vérification hors Premiers pas", async () => {
    clientMock.lireJournal.mockResolvedValue({ ok: true, valeur: journalI01() });
    clientMock.listerComptes.mockResolvedValue({ ok: true, valeur: comptesI01() });
    clientMock.lireProjets.mockResolvedValue({ ok: true, valeur: projetsI01() });
    clientMock.lireSansRole.mockResolvedValue({ ok: true, valeur: sansRoleI01() });

    const ecrans = [mount(Journal), mount(Comptes), mount(Projets), mount(SansRole)];
    await flushPromises();
    for (const wrapper of ecrans) {
      const texte = wrapper.text();
      expect(texte).not.toContain(libelleCatalogue("date.verifie_le"));
      expect(texte).not.toContain(libelleCatalogue("date.releve_le"));
      expect(texte).not.toContain(libelleCatalogue("date.simule_le"));
      wrapper.unmount();
    }
  });
});
