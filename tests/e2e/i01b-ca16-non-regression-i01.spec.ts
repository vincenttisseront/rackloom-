import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange } from "./outils/echange.ts";
import { attribuerRoleProjetFixture } from "./outils/fixture-role-projet.ts";
import {
  affirmerDetailRetireApresFiltre,
  affirmerEcranHonneteI01b,
  affirmerFiltrerOffert,
  filtrerPeriode,
} from "./outils/i01b.ts";
import { texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  activerDemonstration,
  affirmerPremiersPas,
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  desactiverDemonstration,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirDetailEntree,
  ouvrirFicheCompte,
  ouvrirJournal,
  ouvrirPremiersPas,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA-I01b-16 — non-régression I01 jusqu'au résultat final, avec les corrections I01b", async ({
  page,
}) => {
  test.setTimeout(180_000);
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.auditeur_global.identifiant,
    personnes.personne_sans_role.identifiant,
    personnes.membre_projet.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretAuditeur = secretDe(secrets, personnes.auditeur_global.identifiant);
  const secretSansRole = secretDe(secrets, personnes.personne_sans_role.identifiant);
  const secretMembre = secretDe(secrets, personnes.membre_projet.identifiant);
  const messageSansRole = libelleDuCatalogue(
    "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. Adressez-vous à un administrateur de plateforme.",
  );
  const objetInexistant = libelleDuCatalogue("L'objet n'existe pas.");

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await affirmerPremiersPas(page, secretsListe);
  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(libelleDuCatalogue("Aucun projet n'existe")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("non disponible")).first()).toBeVisible();
  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.auditeur_global.nom_affiche,
    personnes.auditeur_global.identifiant,
    secretAuditeur,
  );
  await creerCompteLocal(
    page,
    personnes.personne_sans_role.nom_affiche,
    personnes.personne_sans_role.identifiant,
    secretSansRole,
  );
  await creerCompteLocal(
    page,
    personnes.membre_projet.nom_affiche,
    personnes.membre_projet.identifiant,
    secretMembre,
  );
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Auditeur")).first()).toBeVisible();

  await ouvrirJournal(page);
  await affirmerFiltrerOffert(page);
  await ouvrirDetailEntree(page, "attribution de rôle");
  const lectureJournal = await lireEchange(page, "/api/journal");
  expect(lectureJournal.statut).toBe(200);
  const entreesJournal = lectureJournal.corps.entrees as Array<Record<string, unknown>>;
  const attribution = entreesJournal.find(
    (entree) =>
      String(entree.action_libelle ?? entree.action) === libelleDuCatalogue("attribution de rôle"),
  );
  expect(attribution, "l'entrée d'attribution est lisible").toBeTruthy();
  const detailAttribution = await lireEchange(
    page,
    `/api/journal/${encodeURIComponent(String((attribution as Record<string, unknown>).reference))}`,
  );
  expect(detailAttribution.statut).toBe(200);
  const texteDetailOuvert = String(
    detailAttribution.corps.detail ?? detailAttribution.corps.identite_lisible ?? "",
  );
  expect(texteDetailOuvert.trim().length).toBeGreaterThan(0);
  const texteDetail = await texteVisible(page);
  expect(texteDetail).toContain(personnes.auditeur_global.nom_affiche);
  expect(texteDetail).toContain(texteDetailOuvert);
  await filtrerPeriode(page, libelleDuCatalogue("Hier"));
  await affirmerDetailRetireApresFiltre(page, texteDetailOuvert);

  await ouvrirPremiersPas(page);
  await activerDemonstration(page, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif")).first()).toBeVisible();
  await affirmerPremiersPas(page, secretsListe);
  await desactiverDemonstration(page, secretAdmin);
  await seDeconnecter(page);

  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await ouvrirJournal(page);
  await expect(page.getByText(libelleDuCatalogue("plateforme seule")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("création du premier compte")).first()).toBeVisible();
  await affirmerEcranHonneteI01b(page, secretsListe);
  await seDeconnecter(page);

  await seConnecter(page, personnes.personne_sans_role.identifiant, secretSansRole);
  await expect(page.getByText(messageSansRole).first()).toBeVisible();
  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  expect(page.url()).toContain("/projets");
  await expect(page.getByText(objetInexistant).first()).toBeVisible();
  await expect(page.getByText(messageSansRole)).toHaveCount(0);
  await seDeconnecter(page);

  attribuerRoleProjetFixture(personnes.membre_projet.identifiant);
  await seConnecter(page, personnes.membre_projet.identifiant, secretMembre);
  const arrivee = await texteVisible(page);
  expect(arrivee.trim().length).toBeGreaterThan(0);
  expect(arrivee).toContain(libelleDuCatalogue("Aucune action attendue de votre part"));
  await page.goto(new URL("/projets", page.url()).toString(), { waitUntil: "domcontentloaded" });
  await expect(page.getByText(objetInexistant).first()).toBeVisible();
  await affirmerEcranHonneteI01b(page, secretsListe);
});
