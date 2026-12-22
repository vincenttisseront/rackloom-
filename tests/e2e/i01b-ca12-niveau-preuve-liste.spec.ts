import { test } from "@playwright/test";
import { affirmerEcranHonneteI01b, affirmerNiveauPreuveChaqueLigne } from "./outils/i01b.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirDetailEntree,
  ouvrirFicheCompte,
  ouvrirJournal,
  seConnecter,
  seDeconnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";
import { expect } from "@playwright/test";
import { lireEchange } from "./outils/echange.ts";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { texteVisible } from "./outils/honnetete.ts";

enregistrerGardesI01();

test("CA-I01b-12 — chaque ligne du journal montre son niveau de preuve", async ({ page }) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.auditeur_global.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretAuditeur = secretDe(secrets, personnes.auditeur_global.identifiant);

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
    personnes.auditeur_global.nom_affiche,
    personnes.auditeur_global.identifiant,
    secretAuditeur,
  );
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await seDeconnecter(page);

  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await ouvrirJournal(page);
  await affirmerNiveauPreuveChaqueLigne(page);
  await affirmerEcranHonneteI01b(page, secretsListe);

  await ouvrirDetailEntree(page, "attribution de rôle");
  const lecture = await lireEchange(page, "/api/journal");
  expect(lecture.statut).toBe(200);
  const entrees = lecture.corps.entrees as Array<Record<string, unknown>>;
  const attribution = entrees.find(
    (entree) =>
      String(entree.action_libelle ?? entree.action) === libelleDuCatalogue("attribution de rôle"),
  );
  expect(attribution, "l'entrée d'attribution est lisible").toBeTruthy();
  const detail = await lireEchange(
    page,
    `/api/journal/${encodeURIComponent(String((attribution as Record<string, unknown>).reference))}`,
  );
  expect(detail.statut).toBe(200);
  expect(detail.corps.niveau_preuve).toBe((attribution as Record<string, unknown>).niveau_preuve);
  const texte = await texteVisible(page);
  expect(texte).toContain(String(detail.corps.niveau_preuve));
  expect(texte).toContain(String(detail.corps.objet_libelle ?? detail.corps.objet));
  await affirmerEcranHonneteI01b(page, secretsListe);
});
