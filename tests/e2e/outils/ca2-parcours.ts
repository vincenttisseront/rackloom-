import { expect, type Page } from "@playwright/test";
import { libelleDuCatalogue } from "./catalogue.ts";
import {
  affirmerBandeauAbsentSansRechargementIncoherent,
  affirmerBandeauPresentSelonServeur,
  affirmerEcritureAuditeurRefusee,
  affirmerRefusAuditeurComptes,
} from "./echange.ts";
import { objetJournalAttendu } from "./i01b.ts";
import { chargerJeuNeuve } from "./jeux.ts";
import {
  activerDemonstration,
  affirmerEntreeJournal,
  affirmerUnSeulSeDeconnecter,
  attribuerRole,
  creerCompteLocal,
  creerPremierCompte,
  desactiverDemonstration,
  exigerApplianceNeuve,
  ouvrirComptes,
  ouvrirDetailEntree,
  ouvrirFicheCompte,
  ouvrirJournal,
  retirerCompte,
  retirerRole,
  seConnecter,
  seDeconnecter,
  tenterAttribuerRolePreuveRefusee,
} from "./parcours.ts";
import { remettreApplianceNeuve } from "./remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./secrets.ts";

async function verifierEntree(
  page: Page,
  action: string,
  nom: string,
  secrets: string[],
  nomObjet: string,
): Promise<void> {
  await ouvrirJournal(page);
  await affirmerUnSeulSeDeconnecter(page);
  await ouvrirDetailEntree(page, action);
  await affirmerEntreeJournal(page, action, nom, secrets, nomObjet);
}

export async function executerCa2JournalChaqueAction(page: Page): Promise<void> {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
    personnes.auditeur_global.identifiant,
    personnes.compte_retirable.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);
  const secretAuditeur = secretDe(secrets, personnes.auditeur_global.identifiant);
  const secretRetirable = secretDe(secrets, personnes.compte_retirable.identifiant);
  const noms = {
    administrateur: personnes.premier_administrateur.nom_affiche,
    compteCree: personnes.auditeur_global.nom_affiche,
    compteRetire: personnes.compte_retirable.nom_affiche,
    role: "Auditeur",
  };

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await affirmerUnSeulSeDeconnecter(page);
  await verifierEntree(
    page,
    "création du premier compte",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("création du premier compte", noms),
  );
  await verifierEntree(
    page,
    "connexion",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("connexion", noms),
  );

  await seDeconnecter(page);
  await seConnecter(page, personnes.premier_administrateur.identifiant, "secret-incorrect-essai");
  await expect(page.getByText(libelleDuCatalogue("La connexion a échoué")).first()).toBeVisible();
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await verifierEntree(
    page,
    "échec de connexion",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("échec de connexion", noms),
  );

  await seDeconnecter(page);
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await verifierEntree(
    page,
    "déconnexion",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("déconnexion", noms),
  );

  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.auditeur_global.nom_affiche,
    personnes.auditeur_global.identifiant,
    secretAuditeur,
  );
  await verifierEntree(
    page,
    "création de compte",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("création de compte", noms),
  );

  await ouvrirComptes(page);
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Auditeur")).first()).toBeVisible();
  await verifierEntree(
    page,
    "attribution de rôle",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("attribution de rôle", noms),
  );
  await expect(page.getByText(libelleDuCatalogue("Auditeur")).first()).toBeVisible();

  await ouvrirComptes(page);
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await retirerRole(page, "Auditeur", secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();
  await verifierEntree(
    page,
    "retrait de rôle",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("retrait de rôle", noms),
  );

  await ouvrirComptes(page);
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await tenterAttribuerRolePreuveRefusee(page, "Auditeur", "preuve-refusee-essai");
  await expect(page.getByText(libelleDuCatalogue("Sans rôle")).first()).toBeVisible();
  await expect(page.getByText(libelleDuCatalogue("La preuve d'identité a été refusée")).first()).toBeVisible();
  await verifierEntree(
    page,
    "preuve d'identité refusée",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("preuve d'identité refusée", noms),
  );

  await ouvrirComptes(page);
  await creerCompteLocal(
    page,
    personnes.compte_retirable.nom_affiche,
    personnes.compte_retirable.identifiant,
    secretRetirable,
  );
  await ouvrirFicheCompte(page, personnes.compte_retirable.nom_affiche);
  await retirerCompte(page, secretAdmin);
  await expect(page.getByText(libelleDuCatalogue("Retiré")).first()).toBeVisible();
  await verifierEntree(
    page,
    "retrait de compte",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("retrait de compte", noms),
  );

  await activerDemonstration(page, secretAdmin);
  await affirmerBandeauPresentSelonServeur(page);
  await verifierEntree(
    page,
    "activation du mode démonstration",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("activation du mode démonstration", noms),
  );
  await desactiverDemonstration(page, secretAdmin);
  await affirmerBandeauAbsentSansRechargementIncoherent(page);
  await affirmerUnSeulSeDeconnecter(page);
  await verifierEntree(
    page,
    "désactivation du mode démonstration",
    personnes.premier_administrateur.nom_affiche,
    secretsListe,
    objetJournalAttendu("désactivation du mode démonstration", noms),
  );
  await expect(page.getByText(libelleDuCatalogue("Mode démonstration actif"))).toHaveCount(0);

  await ouvrirComptes(page);
  await ouvrirFicheCompte(page, personnes.auditeur_global.nom_affiche);
  await attribuerRole(page, "Auditeur", secretAdmin);
  await seDeconnecter(page);
  await seConnecter(page, personnes.auditeur_global.identifiant, secretAuditeur);
  await affirmerUnSeulSeDeconnecter(page);
  await affirmerRefusAuditeurComptes(page);
  const secretTentative = secretDe(
    chargerOuGenererSecrets(jeu.secrets.fichier_local, [
      "tentative.auditeur.socle@rackloom.demo.invalid",
    ]),
    "tentative.auditeur.socle@rackloom.demo.invalid",
  );
  await affirmerEcritureAuditeurRefusee(page, secretTentative);

  await seDeconnecter(page);
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await verifierEntree(
    page,
    "action refusée",
    personnes.auditeur_global.nom_affiche,
    [...secretsListe, secretTentative],
    objetJournalAttendu("action refusée", noms),
  );
  await ouvrirComptes(page);
  await expect(page.getByText("Tentative Auditeur Socle")).toHaveCount(0);
}
