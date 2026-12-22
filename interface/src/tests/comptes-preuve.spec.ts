import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Comptes from "../ecrans/Comptes.vue";
import type { CompteVisible, ErreurLisible, ReponseComptes } from "../echange/types";

const champPreuve = {
  nom: "secret",
  libelle: "Secret de connexion",
  secret: true,
  obligatoire: true,
};

const refusPreuve: ErreurLisible = {
  motif: "La preuve d'identité a été refusée.",
  qui_doit_agir: "Administrateur de plateforme",
  action_suivante: "Confirmer votre identité, puis recommencer l'action",
};

function compte(partiel: Partial<CompteVisible> & Pick<CompteVisible, "reference" | "nom_affiche">): CompteVisible {
  return {
    identite_lisible: partiel.nom_affiche,
    etat: "sans_role",
    libelle: "Sans rôle",
    qui_doit_agir: "Administrateur de plateforme",
    action_suivante: "Attribuer un rôle",
    actions_offertes: [
      { cle: "retirer_compte", libelle: "Retirer le compte" },
      { cle: "attribuer_role", libelle: "Attribuer un rôle" },
    ],
    identifiant: `${partiel.reference}@rackloom.demo.invalid`,
    roles: [],
    niveau_preuve: "réel non vérifié",
    champ_preuve: champPreuve,
    roles_attribuables: [{ identifiant: "auditeur", libelle: "Auditeur" }],
    ...partiel,
  };
}

function listeComptes(comptes: CompteVisible[], avecChampListe = true): ReponseComptes {
  return {
    identite_lisible: "Comptes",
    etat: "liste",
    libelle: "Comptes",
    qui_doit_agir: "Administrateur de plateforme",
    action_suivante: "Attribuer un rôle, ou ouvrir Premiers pas",
    actions_offertes: [
      { cle: "creer_compte", libelle: "Créer un compte" },
      { cle: "attribuer_role", libelle: "Attribuer un rôle" },
      { cle: "retirer_role", libelle: "Retirer un rôle" },
    ],
    comptes,
    champs_creation: [
      { nom: "nom_affiche", libelle: "Nom affiché" },
      { nom: "identifiant", libelle: "Identifiant de connexion" },
      { nom: "secret", libelle: "Secret initial", secret: true },
      { nom: "confirmation", libelle: "Confirmation du secret", secret: true },
    ],
    champ_preuve: avecChampListe ? champPreuve : undefined,
    roles_attribuables: [{ identifiant: "auditeur", libelle: "Auditeur" }],
    niveau_preuve: "réel non vérifié",
  };
}

const clientMock = vi.hoisted(() => ({
  listerComptes: vi.fn(),
  lireCompte: vi.fn(),
  creerCompte: vi.fn(),
  retirerCompte: vi.fn(),
  attribuerRole: vi.fn(),
  retirerRole: vi.fn(),
}));

vi.mock("../echange/client", () => ({
  client: clientMock,
}));

async function monter(liste: ReponseComptes, fiche: CompteVisible) {
  clientMock.listerComptes.mockResolvedValue({ ok: true, valeur: liste });
  clientMock.lireCompte.mockResolvedValue({ ok: true, valeur: fiche });
  const wrapper = mount(Comptes);
  await flushPromises();
  return wrapper;
}

function boutonFiche(wrapper: ReturnType<typeof mount>, libelle: string) {
  const fiche = wrapper.findAll("section.carte")[1];
  if (!fiche) throw new Error("fiche absente");
  return fiche.findAll("button").find((bouton) => bouton.text() === libelle);
}

function formulairePreuve(wrapper: ReturnType<typeof mount>) {
  return wrapper.find("form.preuve");
}

describe("preuve d'identité sur la fiche compte", () => {
  const auditeur = compte({ reference: "c-auditeur", nom_affiche: "Auditeur Test Socle" });

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("ouvre le formulaire de preuve avec le champ renvoyé par la liste", async () => {
    const wrapper = await monter(listeComptes([auditeur]), auditeur);
    await wrapper.get("button.bouton.secondaire").trigger("click");
    await flushPromises();
    await boutonFiche(wrapper, "Attribuer un rôle")!.trigger("click");
    await flushPromises();
    const formulaire = formulairePreuve(wrapper);
    expect(formulaire.exists()).toBe(true);
    expect(formulaire.get("button").text()).toBe("Attribuer un rôle");
    expect(formulaire.text()).toContain("Secret de connexion");
    expect(formulaire.find("input[type='password']").exists()).toBe(true);
  });

  it("utilise le champ_preuve de la fiche si la liste ne le porte plus", async () => {
    const wrapper = await monter(listeComptes([auditeur], false), auditeur);
    await wrapper.get("button.bouton.secondaire").trigger("click");
    await flushPromises();
    await boutonFiche(wrapper, "Attribuer un rôle")!.trigger("click");
    await flushPromises();
    expect(formulairePreuve(wrapper).text()).toContain("Secret de connexion");
  });

  it("rouvre le formulaire et le champ après un refus de preuve", async () => {
    const wrapper = await monter(listeComptes([auditeur]), auditeur);
    clientMock.attribuerRole.mockResolvedValue({ ok: false, erreur: refusPreuve });
    await wrapper.get("button.bouton.secondaire").trigger("click");
    await flushPromises();
    await boutonFiche(wrapper, "Attribuer un rôle")!.trigger("click");
    await flushPromises();
    await formulairePreuve(wrapper).trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain(refusPreuve.motif);

    await boutonFiche(wrapper, "Attribuer un rôle")!.trigger("click");
    await flushPromises();
    const formulaire = formulairePreuve(wrapper);
    expect(formulaire.exists()).toBe(true);
    expect(formulaire.text()).toContain("Secret de connexion");
    expect(wrapper.text()).toContain(refusPreuve.motif);
  });

  it("ignore une confirmation tardive qui fermerait un formulaire rouvert", async () => {
    const wrapper = await monter(listeComptes([auditeur]), auditeur);
    let resoudre: (valeur: { ok: true; valeur: CompteVisible }) => void = () => undefined;
    clientMock.attribuerRole.mockImplementation(
      () =>
        new Promise((resolve) => {
          resoudre = resolve;
        }),
    );
    await wrapper.get("button.bouton.secondaire").trigger("click");
    await flushPromises();
    await boutonFiche(wrapper, "Attribuer un rôle")!.trigger("click");
    await flushPromises();
    const envoi = formulairePreuve(wrapper).trigger("submit");
    await flushPromises();

    await boutonFiche(wrapper, "Attribuer un rôle")!.trigger("click");
    await flushPromises();
    resoudre({
      ok: true,
      valeur: compte({
        reference: "c-auditeur",
        nom_affiche: "Auditeur Test Socle",
        libelle: "Actif",
        roles: [{ libelle: "Auditeur" }],
        actions_offertes: [
          { cle: "retirer_compte", libelle: "Retirer le compte" },
          { cle: "attribuer_role", libelle: "Attribuer un rôle" },
          { cle: "retirer_role", libelle: "Retirer un rôle" },
        ],
      }),
    });
    await envoi;
    await flushPromises();

    const formulaire = formulairePreuve(wrapper);
    expect(formulaire.exists()).toBe(true);
    expect(formulaire.text()).toContain("Secret de connexion");
  });

  it("rend visible l'action de liste Attribuer un rôle en ouvrant la fiche et le formulaire", async () => {
    const wrapper = await monter(listeComptes([auditeur]), auditeur);
    const liste = wrapper.findAll("section.carte")[0];
    if (!liste) throw new Error("liste absente");
    const boutonListe = liste.findAll("button").find((bouton) => bouton.text() === "Attribuer un rôle");
    expect(boutonListe).toBeTruthy();
    await boutonListe!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Auditeur Test Socle");
    const formulaire = formulairePreuve(wrapper);
    expect(formulaire.exists()).toBe(true);
    expect(formulaire.text()).toContain("Secret de connexion");
  });
});
