import { expect, test, type Page } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange } from "./outils/echange.ts";
import {
  attribuerRoleProjetFixture,
  poserSituationMembreFixture,
  retirerSituationMembreFixture,
  type CasSituationMembre,
} from "./outils/fixture-role-projet.ts";
import {
  affirmerAbsenceCodeInterne,
  affirmerAbsenceSecret,
  affirmerJamaisPrete,
  texteVisible,
} from "./outils/honnetete.ts";
import { chargerJeuMembreProjetFixture, chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

const LIBELLES_DE_ROLE = [
  "Référent",
  "Opérateur",
  "Approbateur",
  "Auditeur",
  "Administrateur de plateforme",
] as const;

function texteChamp(valeur: unknown, champ: string): string {
  expect(typeof valeur, `la session doit renvoyer ${champ}`).toBe("string");
  const texte = String(valeur).trim();
  expect(texte.length, `${champ} ne doit pas être vide`).toBeGreaterThan(0);
  return texte;
}

function affirmerActionNEstPasUnRole(actionSuivante: string): void {
  for (const role of LIBELLES_DE_ROLE) {
    expect(
      actionSuivante,
      `un libellé de rôle n'est jamais une action suivante : « ${role} »`,
    ).not.toBe(libelleDuCatalogue(role));
  }
}

async function ouvrirArriveeMembre(page: Page): Promise<Record<string, unknown>> {
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") }),
    "le membre de projet est connecté sur son écran d'arrivée",
  ).toHaveCount(1);
  await expect(
    page.getByRole("button", { name: libelleDuCatalogue("Se déconnecter") }),
  ).toBeVisible();
  const session = await lireEchange(page, "/api/session");
  expect(session.statut, "la session du membre de projet est lisible").toBe(200);
  expect(session.corps.destination, "la destination du membre est la clé de navigation role_projet").toBe(
    "role_projet",
  );
  const texte = await texteVisible(page);
  expect(texte.trim().length, "l'écran d'arrivée du membre n'est jamais vide").toBeGreaterThan(0);
  expect(texte, "la clé de navigation n'est pas un libellé d'écran").not.toContain("role_projet");
  expect(texte).not.toContain("Finance");
  expect(texte).not.toContain("Paie");
  await expect(page.getByRole("heading", { name: libelleDuCatalogue("Premiers pas") })).toHaveCount(0);
  return session.corps;
}

async function affirmerEcranArrivee(
  page: Page,
  secrets: string[],
  attendu: {
    cas: CasSituationMembre;
    quiDoitAgir: string | ((valeur: string) => void);
    actionSuivante: string;
    texteVisibleAttendu: string;
  },
): Promise<void> {
  const session = await ouvrirArriveeMembre(page);
  const quiDoitAgir = texteChamp(session.qui_doit_agir, "qui_doit_agir");
  const actionSuivante = texteChamp(session.action_suivante, "action_suivante");
  expect(quiDoitAgir, "qui doit agir et l'action suivante restent deux champs distincts").not.toBe(
    actionSuivante,
  );
  affirmerActionNEstPasUnRole(actionSuivante);
  expect(actionSuivante).toBe(attendu.actionSuivante);

  if (typeof attendu.quiDoitAgir === "string") {
    expect(quiDoitAgir).toBe(attendu.quiDoitAgir);
  } else {
    attendu.quiDoitAgir(quiDoitAgir);
  }

  if (typeof session.texte_attente === "string" && session.texte_attente.trim()) {
    expect(session.texte_attente.trim()).toBe(attendu.texteVisibleAttendu);
  }

  const texte = await texteVisible(page);
  expect(texte, `l'écran d'arrivée affiche le résultat du cas ${attendu.cas}`).toContain(
    attendu.texteVisibleAttendu,
  );
  expect(texte, "l'écran d'arrivée affiche qui doit agir").toContain(quiDoitAgir);
  expect(texte, "l'écran d'arrivée affiche l'action suivante").toContain(actionSuivante);
  await expect(page.getByText(attendu.texteVisibleAttendu).first()).toBeVisible();
  expect(texte, "« Référent » n'est jamais l'action suivante affichée").not.toMatch(
    /action suivante\s*:?\s*Référent/i,
  );
  await affirmerAbsenceSecret(page, secrets);
  await affirmerAbsenceCodeInterne(page);
  await affirmerJamaisPrete(page);
}

test("CA14 — le membre de projet voit son écran d'arrivée dans les trois cas", async ({ page }) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const fixture = chargerJeuMembreProjetFixture();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.membre_projet.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretMembre = secretDe(secrets, personnes.membre_projet.identifiant);
  const aucuneAction = libelleDuCatalogue("Aucune action attendue de votre part");
  const completerBrouillon = libelleDuCatalogue("Compléter le brouillon");
  const attribuerRessources = libelleDuCatalogue("attribuer les ressources");
  const prefixeAttente = libelleDuCatalogue("En attente de");
  const autreNom = fixture.situations.autre_agit.autre_nom as string;
  const autreRole = fixture.situations.autre_agit.autre_role_libelle as string;
  const texteAttente = `${prefixeAttente} ${autreNom} (${autreRole}) : ${attribuerRessources}`;

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.membre_projet.nom_affiche,
    personnes.membre_projet.identifiant,
    secretMembre,
  );
  await seDeconnecter(page);

  attribuerRoleProjetFixture(personnes.membre_projet.identifiant);

  poserSituationMembreFixture(personnes.membre_projet.identifiant, "membre_agit");
  await seConnecter(page, personnes.membre_projet.identifiant, secretMembre);
  await affirmerEcranArrivee(page, secretsListe, {
    cas: "membre_agit",
    quiDoitAgir: (valeur) => {
      expect(valeur.length).toBeGreaterThan(0);
      affirmerActionNEstPasUnRole(completerBrouillon);
      expect(valeur, "le membre qui doit agir n'est pas seulement un libellé de rôle").not.toBe(
        libelleDuCatalogue("Référent"),
      );
    },
    actionSuivante: completerBrouillon,
    texteVisibleAttendu: completerBrouillon,
  });
  const texteMembreAgit = await texteVisible(page);
  expect(texteMembreAgit).toContain(completerBrouillon);
  expect(texteMembreAgit).not.toContain(aucuneAction);
  await seDeconnecter(page);

  poserSituationMembreFixture(personnes.membre_projet.identifiant, "autre_agit");
  await seConnecter(page, personnes.membre_projet.identifiant, secretMembre);
  await affirmerEcranArrivee(page, secretsListe, {
    cas: "autre_agit",
    quiDoitAgir: (valeur) => {
      expect(valeur, "qui doit agir nomme la personne").toContain(autreNom);
      expect(valeur, "qui doit agir nomme le rôle de cette personne").toContain(autreRole);
      expect(valeur).not.toBe(attribuerRessources);
    },
    actionSuivante: attribuerRessources,
    texteVisibleAttendu: texteAttente,
  });
  const sessionAutre = await lireEchange(page, "/api/session");
  expect(texteChamp(sessionAutre.corps.qui_doit_agir, "qui_doit_agir")).toContain(autreNom);
  expect(texteChamp(sessionAutre.corps.action_suivante, "action_suivante")).toBe(attribuerRessources);
  expect(sessionAutre.corps.qui_doit_agir).not.toBe(sessionAutre.corps.action_suivante);
  await seDeconnecter(page);

  retirerSituationMembreFixture(personnes.membre_projet.identifiant);
  await seConnecter(page, personnes.membre_projet.identifiant, secretMembre);
  await affirmerEcranArrivee(page, secretsListe, {
    cas: "rien",
    quiDoitAgir: (valeur) => {
      expect(valeur.length).toBeGreaterThan(0);
    },
    actionSuivante: aucuneAction,
    texteVisibleAttendu: aucuneAction,
  });
  const texteRien = await texteVisible(page);
  expect(texteRien.trim().length, "rien à faire n'est jamais un écran vide").toBeGreaterThan(0);
  expect(texteRien).toContain(aucuneAction);
  expect(texteRien).not.toContain(completerBrouillon);
  expect(texteRien).not.toContain(texteAttente);
  await expect(page.getByText(aucuneAction).first()).toBeVisible();
});
