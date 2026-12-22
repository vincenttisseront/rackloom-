import { describe, expect, it } from "vitest";
import { MagasinFige } from "../echange/fige/magasin";
import { contientCodeInterne } from "../echange/affichage";
import { catalogueDisponible, lireCatalogue, valeursCatalogue } from "./lire-catalogue";
import { cheminDepuisEcran, ecranDepuisChemin } from "../echange/navigation";
import { secretEcran, secretsDemoEcran } from "./secrets-ecran";

function textes(valeur: unknown, acc: string[] = []): string[] {
  if (typeof valeur === "string") acc.push(valeur);
  else if (Array.isArray(valeur)) valeur.forEach((v) => textes(v, acc));
  else if (valeur && typeof valeur === "object") {
    for (const [cle, v] of Object.entries(valeur as Record<string, unknown>)) {
      if (cle === "secret" || cle === "reference" || cle === "etat" || cle === "identifiant") continue;
      textes(v, acc);
    }
  }
  return acc;
}

describe("réponses figées I01", () => {
  it("amorce, connecte, liste les manques, sans dire prête", () => {
    const magasin = new MagasinFige("neuve");
    const secret = secretEcran();
    const accueil = magasin.lireAccueil();
    expect(accueil.libelle).toBe("Créer le premier compte");
    expect(accueil.sso.niveau_libelle).toBe("non disponible");
    expect(accueil.annuaire.niveau_libelle).toBe("non disponible");
    expect(accueil.bandeau).toBeNull();

    const creation = magasin.creerPremierCompte({
      nom_affiche: "Admin Test",
      identifiant: "admin@rackloom.demo.invalid",
      secret,
      confirmation: secret,
    });
    expect("motif" in creation).toBe(false);
    if ("motif" in creation) return;
    expect(JSON.stringify(creation)).not.toContain(secret);

    const session = magasin.seConnecter({
      identifiant: "admin@rackloom.demo.invalid",
      secret,
    });
    expect("motif" in session).toBe(false);
    if ("motif" in session) return;
    expect(session.destination).toBe("premiers-pas");

    const pas = magasin.lirePremiersPas();
    expect("motif" in pas).toBe(false);
    if ("motif" in pas) return;
    expect(pas.etapes).toHaveLength(4);
    expect(pas.aucun_ecran_ne_dit_prete).toBe(true);
    const visibles = textes(pas).join("\n");
    expect(visibles).not.toMatch(/prête/i);
    expect(visibles).toContain("non disponible");
    expect(visibles).toContain("L'appliance fonctionne sans IA");
  });

  it("n’expose aucun code interne dans les textes visibles", () => {
    const secrets = secretsDemoEcran();
    const magasin = new MagasinFige("demo", secrets);
    magasin.seConnecter({
      identifiant: "admin@rackloom.demo.invalid",
      secret: secrets.admin,
    });
    const paquets = [
      magasin.lireAccueil(),
      magasin.lireSession(),
      magasin.lirePremiersPas(),
      magasin.listerComptes(),
      magasin.lireJournal({}),
      magasin.lireProjets(),
      magasin.lireSansRole(),
    ];
    for (const paquet of paquets) {
      for (const texte of textes(paquet)) {
        expect(contientCodeInterne(texte)).toBe(false);
        expect(texte).not.toMatch(/\bjob\b/i);
      }
    }
  });

  it("active le bandeau de démonstration, y compris avant connexion", () => {
    const secrets = secretsDemoEcran();
    const magasin = new MagasinFige("demo", secrets);
    magasin.seConnecter({
      identifiant: "admin@rackloom.demo.invalid",
      secret: secrets.admin,
    });
    const active = magasin.activerDemo(secrets.admin);
    expect("motif" in active).toBe(false);
    magasin.seDeconnecter();
    const accueil = magasin.lireAccueil();
    expect(accueil.bandeau?.visible).toBe(true);
    expect(accueil.bandeau?.libelle).toBe("Mode démonstration actif");
  });

  it("informe la personne sans rôle", () => {
    const secrets = secretsDemoEcran();
    const magasin = new MagasinFige("demo", secrets);
    const session = magasin.seConnecter({
      identifiant: "sans-role@rackloom.demo.invalid",
      secret: secrets.sansRole,
    });
    expect("motif" in session).toBe(false);
    if ("motif" in session) return;
    expect(session.destination).toBe("sans-role");
    expect(session.libelle).toContain("administrateur de plateforme");
    const journal = magasin.lireJournal({});
    expect("motif" in journal).toBe(true);
  });

  it("lit le chemin demandé pour ouvrir l'écran correspondant", () => {
    expect(ecranDepuisChemin("/comptes")).toBe("comptes");
    expect(ecranDepuisChemin("/journal")).toBe("journal");
    expect(ecranDepuisChemin("/")).toBeUndefined();
    expect(cheminDepuisEcran("comptes")).toBe("/comptes");
    expect(cheminDepuisEcran("journal")).toBe("/journal");
    expect(ecranDepuisChemin("/projets")).toBe("projets");
    expect(ecranDepuisChemin("/sans-role")).toBe("sans-role");
    expect(ecranDepuisChemin("/role-projet")).toBe("role-projet");
    expect(cheminDepuisEcran("role-projet")).toBe("/role-projet");
  });

  it("lit l'objet Projets sans reprendre Premiers pas", () => {
    const secrets = secretsDemoEcran();
    const magasin = new MagasinFige("demo", secrets);
    magasin.seConnecter({
      identifiant: "admin@rackloom.demo.invalid",
      secret: secrets.admin,
    });
    const projets = magasin.lireProjets();
    expect("motif" in projets).toBe(false);
    if ("motif" in projets) return;
    const visibles = textes(projets).join("\n");
    expect(visibles).toContain("Aucun projet n'existe");
    expect(visibles).toContain("non disponible");
    expect(projets.identite_lisible).toBe("Projets");
    expect(projets.libelle).not.toBe("Premiers pas");
    expect(visibles).not.toContain("Connecter vCenter");
    expect("etapes" in projets).toBe(false);
  });

  it("refuse l'écran sans rôle dès qu'un rôle est attribué", () => {
    const secrets = secretsDemoEcran();
    const magasin = new MagasinFige("demo", secrets);
    magasin.seConnecter({
      identifiant: "admin@rackloom.demo.invalid",
      secret: secrets.admin,
    });
    const refus = magasin.lireSansRole();
    expect("motif" in refus).toBe(true);
    if (!("motif" in refus)) return;
    expect(refus.motif).toBe("L'objet n'existe pas.");
    expect(JSON.stringify(refus)).not.toContain("Vous n'avez encore aucun rôle");
  });

  it("lit le catalogue serveur lorsqu'il est publié", () => {
    expect(catalogueDisponible()).toBe(true);
    const catalogue = lireCatalogue();
    const valeurs = valeursCatalogue(catalogue);
    expect(valeurs.size).toBeGreaterThan(0);
    expect(valeurs.has("Créer le premier compte")).toBe(true);
    expect(valeurs.has("Mode démonstration actif")).toBe(true);
    expect(valeurs.has("non disponible")).toBe(true);
    expect(catalogue["libelles.premiers_pas.interdit_prete"]).toBeTruthy();
    expect(catalogue["texte_generique"]).toBe("Libellé indisponible");
  });
});
