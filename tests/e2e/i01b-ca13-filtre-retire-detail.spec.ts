import { expect, test } from "@playwright/test";
import { libelleDuCatalogue } from "./outils/catalogue.ts";
import { lireEchange } from "./outils/echange.ts";
import {
  affirmerDetailRetireApresFiltre,
  affirmerEcranHonneteI01b,
  affirmerFiltrerOffert,
  filtrerPeriode,
} from "./outils/i01b.ts";
import { texteVisible } from "./outils/honnetete.ts";
import { chargerJeuNeuve } from "./outils/jeux.ts";
import {
  creerPremierCompte,
  exigerApplianceNeuve,
  ouvrirDetailEntree,
  ouvrirJournal,
  seConnecter,
} from "./outils/parcours.ts";
import { enregistrerGardesI01 } from "./outils/garde-i01.ts";
import { remettreApplianceNeuve } from "./outils/remettre-appliance-neuve.ts";
import { chargerOuGenererSecrets, secretDe, tousLesSecrets } from "./outils/secrets.ts";

enregistrerGardesI01();

test("CA-I01b-13 — le filtre Hier retire aussi le détail hors période", async ({ page }) => {
  remettreApplianceNeuve();
  const jeu = chargerJeuNeuve();
  const personnes = jeu.personnes_a_creer_pendant_le_parcours;
  const secrets = chargerOuGenererSecrets(jeu.secrets.fichier_local, [
    personnes.premier_administrateur.identifiant,
  ]);
  const secretsListe = tousLesSecrets(secrets);
  const secretAdmin = secretDe(secrets, personnes.premier_administrateur.identifiant);

  await exigerApplianceNeuve(page);
  await creerPremierCompte(
    page,
    personnes.premier_administrateur.nom_affiche,
    personnes.premier_administrateur.identifiant,
    secretAdmin,
  );
  await seConnecter(page, personnes.premier_administrateur.identifiant, secretAdmin);
  await ouvrirJournal(page);
  await affirmerFiltrerOffert(page);
  await ouvrirDetailEntree(page, "création du premier compte");

  const lecture = await lireEchange(page, "/api/journal");
  expect(lecture.statut).toBe(200);
  const entrees = lecture.corps.entrees as Array<Record<string, unknown>>;
  const ouverte = entrees.find(
    (entree) =>
      String(entree.action_libelle ?? entree.action) ===
      libelleDuCatalogue("création du premier compte"),
  );
  expect(ouverte, "l'entrée du jour est listée").toBeTruthy();
  const detail = await lireEchange(
    page,
    `/api/journal/${encodeURIComponent(String((ouverte as Record<string, unknown>).reference))}`,
  );
  expect(detail.statut).toBe(200);
  const texteDetail = String(detail.corps.detail ?? detail.corps.identite_lisible ?? "");
  expect(texteDetail.trim().length).toBeGreaterThan(0);
  await expect(page.getByText(texteDetail).first()).toBeVisible();
  expect(await texteVisible(page)).toContain(
    String(detail.corps.objet_libelle ?? detail.corps.objet),
  );

  await filtrerPeriode(page, libelleDuCatalogue("Hier"));
  const hier = await lireEchange(
    page,
    `/api/journal?periode=${encodeURIComponent(libelleDuCatalogue("Hier"))}`,
  );
  expect(hier.statut).toBe(200);
  expect((hier.corps.entrees as unknown[]).length).toBe(0);
  await affirmerDetailRetireApresFiltre(page, texteDetail);
  await affirmerEcranHonneteI01b(page, secretsListe);
});
