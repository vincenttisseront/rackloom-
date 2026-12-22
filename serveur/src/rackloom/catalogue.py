"""Catalogue unique des libellés I01. L'interface ne le redéfinit pas."""

from __future__ import annotations

from typing import Any

TEXTE_GENERIQUE = "Libellé indisponible"

# Identifiants de construction : jamais affichés à l'écran.

LIBELLES: dict[str, str] = {
    # Appliance
    "appliance.non_amorcee": "Créer le premier compte",
    "appliance.amorcee": "Connexion",
    "appliance.sso": "non disponible",
    "appliance.annuaire": "non disponible",
    "capacite.sso": "SSO",
    "capacite.annuaire": "Annuaire",
    # Champs de saisie
    "champ.nom_affiche": "Nom affiché",
    "champ.identifiant": "Identifiant de connexion",
    "champ.secret_connexion": "Secret de connexion",
    "champ.confirmation_secret": "Confirmation du secret",
    "champ.secret_initial": "Secret initial",
    "origine.saisie_par_vous": "saisie par vous",
    "origine.manquante": "manquante",
    # Filtres du journal
    "filtre.personne": "Personne",
    "filtre.action": "Action",
    "filtre.projet": "Projet",
    "filtre.periode": "Période",
    "filtre.depuis": "Depuis",
    "filtre.jusqu_a": "Jusqu'à",
    "periode.aujourdhui": "Aujourd'hui",
    "periode.hier": "Hier",
    "periode.sept_jours": "7 derniers jours",
    "periode.trente_jours": "30 derniers jours",
    "ecran.comptes": "Comptes",
    "ecran.projets": "Projets",
    "projets.aucun": "Aucun projet n'existe",
    "projets.vide": "Aucun projet n'existe",
    "projets.creation": "Créer un premier projet",
    "motif.connexion_echouee_sans_point": "La connexion a échoué",
    "journal.filtre_vide_sans_point": "Aucune entrée ne correspond à ces filtres",
    # Compte
    "compte.actif": "Actif",
    "compte.sans_role": "Sans rôle",
    "compte.retire": "Retiré",
    # Session
    "session.absente": "Connexion",
    "session.ouverte": "Connecté",
    "session.preuve": "Confirmation de l'identité",
    "session.expiree": "La session a expiré",
    "session.exigee": "La connexion est exigée.",
    # Rôles
    "role.administrateur_plateforme": "Administrateur de plateforme",
    "role.auditeur": "Auditeur",
    "role.referent": "Référent",
    "role.operateur": "Opérateur",
    "role.approbateur": "Approbateur",
    "role.sans_role": "Sans rôle",
    "portee.globale": "Globale",
    "portee.projet": "Un projet",
    # Premiers pas
    "premiers_pas.ecran": "Premiers pas",
    "premiers_pas.incomplet": "Premiers pas",
    "premiers_pas.vcenter": "Connecter vCenter",
    "premiers_pas.github": "Connecter GitHub",
    "premiers_pas.ia": "Connecter l'IA (facultatif)",
    "premiers_pas.projet": "Créer un premier projet",
    "premiers_pas.ia_facultative": "L'appliance fonctionne sans IA",
    "premiers_pas.aucun_projet": "Aucun projet n'existe",
    "premiers_pas.interdit_prete": "Aucun écran n'annonce l'appliance utilisable sans projet",
    "date.verifie_le": "Vérifié le",
    "date.releve_le": "Relevé le",
    "date.non_verifie": "(non vérifié)",
    "date.simule_le": "Simulé le",
    "source.faits_integration": "Faits d'intégration de l'appliance",
    "source.projets_appliance": "Registre des projets de l'appliance",
    # Intégrations
    "integration.non_configure": "non configuré",
    "integration.configuree": "configurée",
    "integration.joignable": "joignable",
    "integration.verifiee": "vérifiée",
    "integration.operationnelle": "opérationnelle",
    "integration.non_disponible": "non disponible",
    "integration.non_verifie": "non vérifié",
    "integration.simule": "Simulé",
    "capacite.non_disponible": "non disponible",
    # Démonstration
    "demonstration.inactif": "Mode démonstration inactif",
    "demonstration.actif": "Mode démonstration actif",
    "badge.simule": "Simulé",
    # Journal
    "journal.ecran": "Journal d'audit",
    "journal.perimetre.plateforme": "plateforme seule",
    "journal.perimetre.projet": "Un projet",
    "journal.perimetre.tous": "Tous les projets",
    "journal.vide": "Le journal ne contient encore aucune entrée.",
    "journal.filtre_vide": "Aucune entrée ne correspond à ces filtres.",
    "journal.aucun_projet": "Aucun projet n'existe",
    "journal.ajout_seul": "Aucune action de modification ni d'effacement n'est offerte",
    # Actions journal
    "journal.action.amorcage": "création du premier compte",
    "journal.action.connexion": "connexion",
    "journal.action.echec_connexion": "échec de connexion",
    "journal.action.deconnexion": "déconnexion",
    "journal.action.creation_compte": "création de compte",
    "journal.action.retrait_compte": "retrait de compte",
    "journal.action.attribution_role": "attribution de rôle",
    "journal.action.retrait_role": "retrait de rôle",
    "journal.action.preuve_refusee": "preuve d'identité refusée",
    "journal.action.demonstration_activee": "activation du mode démonstration",
    "journal.action.demonstration_desactivee": "désactivation du mode démonstration",
    "journal.action.refusee": "action refusée",
    # Actions offertes
    "action.creer_premier_compte": "Créer le compte administrateur",
    "action.se_connecter": "Se connecter",
    "action.se_deconnecter": "Se déconnecter",
    "action.confirmer_identite": "Confirmer votre identité",
    "action.creer_compte": "Créer un compte",
    "action.retirer_compte": "Retirer le compte",
    "action.attribuer_role": "Attribuer un rôle",
    "action.retirer_role": "Retirer un rôle",
    "action.consulter_journal": "Journal d'audit",
    "action.voir_detail": "Voir le détail",
    "action.filtrer": "Filtrer",
    "action.activer_demonstration": "Activer le mode démonstration",
    "action.desactiver_demonstration": "Désactiver le mode démonstration",
    "action.ouvrir_premiers_pas": "Premiers pas",
    "action.ouvrir_projets": "Projets",
    # Personne sans rôle
    "sans_role.message": (
        "Vous n'avez encore aucun rôle. Vous ne voyez aucune donnée de projet. "
        "Adressez-vous à un administrateur de plateforme."
    ),
    # Qui doit agir
    "acteur.premiere_personne": "La première personne",
    "acteur.personne": "La personne",
    "acteur.titulaire": "La personne titulaire",
    "acteur.administrateur": "Administrateur de plateforme",
    "acteur.auditeur": "Auditeur",
    "acteur.sans_role": "Un administrateur de plateforme",
    "acteur.personne_sans_role": "La personne sans rôle",
    # Actions suivantes
    "suite.creer_premier_compte": "Créer le compte administrateur de plateforme",
    "suite.se_connecter": "Se connecter",
    "suite.se_reconnecter": "Se reconnecter",
    "suite.lire_premiers_pas": "Lire le premier manque affiché",
    "suite.creation_projet_indisponible": "Lire que la création de projet est non disponible",
    "suite.attribuer_role": "Attribuer un rôle, ou ouvrir « Premiers pas »",
    "suite.lire_journal": "Filtrer, ou ouvrir le détail d'une entrée",
    "suite.s_adresser_admin": "S'adresser à un administrateur de plateforme",
    "suite.revenir_perimetre": "Revenir à un écran de son périmètre.",
    "suite.confirmer_identite": "Confirmer votre identité, puis recommencer l'action",
    "suite.lire_marquage": "Lire le marquage ; ne pas prendre le simulé pour du réel",
    "suite.lire_historique": "Lire l'historique",
    "suite.aucune_action": "Aucune action attendue de votre part",
    "suite.completer_brouillon": "Compléter le brouillon",
    "suite.attribuer_ressources": "attribuer les ressources",
    "attente.prefixe": "En attente de",
    # Motifs
    "motif.objet_inexistant": "L'objet n'existe pas.",
    "motif.droit_insuffisant": "Cette action n'est pas permise. Un administrateur de plateforme peut agir.",
    "motif.auditeur_lecture": "L'auditeur ne fait que lire. Un administrateur de plateforme peut agir.",
    "motif.connexion_echouee": "La connexion a échoué.",
    "motif.compte_retire": "Ce compte ne peut plus se connecter.",
    "motif.session_expiree": "La session a expiré.",
    "motif.deja_amorcee": "Le premier compte existe déjà. L'amorçage n'est plus proposé.",
    "motif.confirmation_differente": "Les deux saisies du secret ne correspondent pas.",
    "motif.champ_manquant": "Un champ obligatoire est manquant.",
    "motif.secret_faible": "Le secret de connexion est trop court.",
    "motif.identifiant_utilise": "Cet identifiant est déjà utilisé.",
    "motif.preuve_exigee": "La preuve d'identité récente est exigée.",
    "motif.preuve_refusee": "La preuve d'identité a été refusée.",
    "motif.preuve_ancienne": "La preuve n'est plus récente.",
    "motif.dernier_admin": (
        "Il doit rester au moins un administrateur de plateforme capable de se connecter."
    ),
    "motif.role_deja": "Le rôle est déjà attribué.",
    "motif.role_absent": "Ce rôle n'est pas attribué à cette personne.",
    "motif.role_projet": (
        "Aucun projet n'existe encore. La création d'un projet est non disponible."
    ),
    "motif.operateur_approbateur": (
        "Ces rôles sont attribués par le référent du projet. "
        "En l'absence de projet, aucune attribution de substitution n'est offerte."
    ),
    "motif.journal_ajout_seul": "Le journal est en ajout seul.",
    "motif.demonstration_non_confirmee": (
        "Le mode démonstration n'a pas été confirmé. L'état reste inchangé."
    ),
    "motif.base_indisponible": "Base indisponible. PostgreSQL locale ne répond pas.",
    "motif.migration_impossible": (
        "Migration impossible. Les données existantes n'ont pas été modifiées."
    ),
    "motif.csrf": "La demande n'a pas pu être acceptée. Recommencez depuis l'écran.",
    "motif.secret_journal": "L'ajout au journal a été refusé.",
    "motif.saisie_incomplete": "La saisie est incomplète.",
    "motif.hors_i01": "non disponible",
    "motif.periode_inconnue": (
        "Cette période n'est pas reconnue. Choisissez une période proposée."
    ),
    # Preuve
    "preuve.reel_verifie": "réel vérifié",
    "preuve.reel_non_verifie": "réel non vérifié",
    "preuve.simule": "simulé",
    # Honnêteté, posés dès I01, jamais affichés comme résultat de mise en service
    "honnetete.succes": "Succès",
    "honnetete.termine_incomplet": "Terminé (vérification incomplète)",
    "honnetete.termine_simule": "Terminé (simulé)",
    "honnetete.echec": "Échec",
    "honnetete.incertain": "Résultat incertain",
    "honnetete.bloquee": "Bloquée avant exécution",
    "honnetete.conforme": "Conforme",
    "honnetete.ecart": "Écart",
    "honnetete.lecture_perimee": "Lecture périmée",
    "honnetete.non_observe": "Non observé",
    "honnetete.observation_indisponible": "Observation indisponible",
    "honnetete.inventaire_requis": "inventaire requis",
    "honnetete.acces_requis": "accès requis",
    # Démarrage, exploitant
    "demarrage.base_indisponible": "Base indisponible",
    "demarrage.migration_impossible": "Migration impossible",
    # Destination après connexion
    "destination.premiers_pas": "Premiers pas",
    "destination.journal": "Journal d'audit",
    "destination.sans_role": "Sans rôle",
    "personne.non_identifiee": "Personne non identifiée",
    "objet.appliance": "Appliance",
    "objet.session": "Session",
    "objet.connexion": "Connexion",
}

ROLES_CATALOGUE: list[dict[str, str]] = [
    {
        "cle": "administrateur_plateforme",
        "libelle": LIBELLES["role.administrateur_plateforme"],
        "portee": "globale",
        "portee_libelle": LIBELLES["portee.globale"],
        "attribuable_en_i01": "oui",
    },
    {
        "cle": "auditeur",
        "libelle": LIBELLES["role.auditeur"],
        "portee": "globale",
        "portee_libelle": LIBELLES["portee.globale"],
        "attribuable_en_i01": "oui",
    },
    {
        "cle": "auditeur",
        "libelle": LIBELLES["role.auditeur"],
        "portee": "projet",
        "portee_libelle": LIBELLES["portee.projet"],
        "attribuable_en_i01": "non",
    },
    {
        "cle": "referent",
        "libelle": LIBELLES["role.referent"],
        "portee": "projet",
        "portee_libelle": LIBELLES["portee.projet"],
        "attribuable_en_i01": "non",
    },
    {
        "cle": "operateur",
        "libelle": LIBELLES["role.operateur"],
        "portee": "projet",
        "portee_libelle": LIBELLES["portee.projet"],
        "attribuable_en_i01": "non",
    },
    {
        "cle": "approbateur",
        "libelle": LIBELLES["role.approbateur"],
        "portee": "projet",
        "portee_libelle": LIBELLES["portee.projet"],
        "attribuable_en_i01": "non",
    },
]

PERIODES_JOURNAL: tuple[str, ...] = (
    "periode.aujourdhui",
    "periode.hier",
    "periode.sept_jours",
    "periode.trente_jours",
)


def periodes_journal() -> list[str]:
    return [libelle(cle) for cle in PERIODES_JOURNAL]


ACTIONS_JOURNAL = {
    "amorcage": "journal.action.amorcage",
    "connexion": "journal.action.connexion",
    "echec_connexion": "journal.action.echec_connexion",
    "deconnexion": "journal.action.deconnexion",
    "creation_compte": "journal.action.creation_compte",
    "retrait_compte": "journal.action.retrait_compte",
    "attribution_role": "journal.action.attribution_role",
    "retrait_role": "journal.action.retrait_role",
    "preuve_refusee": "journal.action.preuve_refusee",
    "demonstration_activee": "journal.action.demonstration_activee",
    "demonstration_desactivee": "journal.action.demonstration_desactivee",
    "refusee": "journal.action.refusee",
}


def libelle(cle: str) -> str:
    return LIBELLES.get(cle, TEXTE_GENERIQUE)


def action_offerte(cle: str) -> dict[str, str]:
    return {"cle": cle, "libelle": libelle(f"action.{cle}")}


def catalogue_export() -> dict[str, Any]:
    return {
        "texte_generique": TEXTE_GENERIQUE,
        "libelles": dict(LIBELLES),
        "roles": ROLES_CATALOGUE,
        "actions_journal": {cle: libelle(valeur) for cle, valeur in ACTIONS_JOURNAL.items()},
        "periodes_journal": periodes_journal(),
        "interdit_ecran": [
            "prête",
            "job",
            "déploiement",
        ],
    }
