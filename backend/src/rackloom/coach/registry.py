"""Assistants de la WebUI, leurs étapes et les champs de besoin que l'accompagnement peut suggérer.

Un champ suffixé « [] » est une liste : une suggestion y ajoute un élément. Seuls les champs
déclarés ici sont transmis au modèle et peuvent recevoir une suggestion ; tout le reste est retiré
avant l'appel (invariant 13). Les contrôles (`checks.KINDS`) revalident chaque suggestion.
"""

from __future__ import annotations

from typing import Any

# scope : « project » (périmètre du projet), « admin » (administrateur), « author » (auteur de templates),
# « self » (la personne seule ; projet facultatif, choisi en cours d'assistant).
WIZARDS: dict[str, dict[str, Any]] = {
    "cadrage": {
        "label": "Cadrage du projet",
        "scope": "project",
        "steps": {
            "projet": {
                "title": "Le projet",
                "fields": {
                    "purpose": "text500",
                    "app_kind": "app_kind",
                    "dependencies": "dependencies",
                    "repository": "repository",
                },
            },
            "personnes": {
                "title": "Les personnes",
                "fields": {"owner_email": "email", "backup_owner_email": "email"},
            },
            "exposition": {
                "title": "Exposition et données",
                "fields": {"exposure": "context_exposure", "personal_data": "bool", "criticality": "criticality"},
            },
            "exploitation": {
                "title": "Exploitation",
                "fields": {
                    "backup": "backup",
                    "maintenance_window": "maintenance_window",
                    "end_of_life": "date",
                    "notes": "text500",
                },
            },
            "verifier": {"title": "Vérifier et publier", "fields": {}},
        },
    },
    "app": {
        "label": "Définition d’application",
        "scope": "project",
        "steps": {
            "image": {"title": "Image", "fields": {"title": "text80", "image": "image"}},
            "service": {
                "title": "Service",
                "fields": {"container_port": "port", "health_path": "health_path", "size": "size"},
            },
            "exposition": {"title": "Exposition", "fields": {"exposure": "app_exposure"}},
            "configuration": {
                "title": "Configuration",
                "fields": {"env[]": "env_var", "secrets[]": "secret_name"},
            },
            "donnees": {"title": "Données", "fields": {"volumes[]": "volume"}},
            "verifier": {"title": "Vérifier et publier", "fields": {}},
        },
    },
    "release": {
        "label": "Livraison d’application",
        "scope": "project",
        "steps": {
            "cible": {"title": "Version et cible", "fields": {"environment": "environment"}},
            "rendu": {"title": "Rendu et instantané", "fields": {"reason": "text500"}},
            "demande": {"title": "Demande", "fields": {}},
        },
    },
    "deployer": {
        "label": "Déployer une application",
        "scope": "self",
        "steps": {
            "besoin": {"title": "Comprendre le besoin", "fields": {"request_text": "deploy_sentence"}},
            "prerequis": {"title": "Vérifier les prérequis", "fields": {}},
            "complements": {"title": "Compléter les informations manquantes", "fields": {}},
            "plan": {"title": "Présenter le plan de déploiement", "fields": {}},
            "approbation": {"title": "Faire valider et approuver", "fields": {}},
            "execution": {"title": "Exécuter et vérifier", "fields": {}},
        },
    },
    "access": {
        "label": "Déclaration d’accès",
        "scope": "project",
        "steps": {
            "personnes": {"title": "Qui accède", "fields": {"grants[]": "grant"}},
            "services": {"title": "Comptes de service", "fields": {"service_accounts[]": "service_account"}},
            "verifier": {"title": "Vérifier et publier", "fields": {}},
        },
    },
    "access_apply": {
        "label": "Application des accès sur une machine",
        "scope": "project",
        "steps": {
            "machine": {"title": "Machine", "fields": {}},
            "comptes": {"title": "Comptes et instantané", "fields": {"reason": "text500"}},
            "demande": {"title": "Demande", "fields": {}},
        },
    },
    "ci_trust": {
        "label": "Confiance CI",
        "scope": "project",
        "steps": {
            "depots": {"title": "Dépôts et branches", "fields": {"repository": "ci_repo", "refs[]": "ci_ref"}},
            "portee": {"title": "Applications et environnements", "fields": {"environments": "environments"}},
            "verifier": {"title": "Vérifier et publier", "fields": {}},
        },
    },
    "repo_read": {
        "label": "Lecture du dépôt",
        "scope": "project",
        "steps": {
            "source": {"title": "Source", "fields": {}},
            "fichiers": {"title": "Fichiers", "fields": {}},
            "faits": {"title": "Faits à reprendre", "fields": {}},
        },
    },
    "repos": {
        "label": "Dossier de dépôts",
        "scope": "project",
        "steps": {
            "depot": {"title": "Dépôt", "fields": {"name": "repo_name"}},
            "livraison": {"title": "Gabarit et livraison", "fields": {"environment": "environment"}},
            "verifier": {"title": "Vérifier et publier", "fields": {}},
        },
    },
    "assembly": {
        "label": "Plan d’assemblage",
        "scope": "project",
        "steps": {
            "phrase": {"title": "Phrase", "fields": {"sentence": "text500"}},
            "elements": {"title": "Éléments", "fields": {}},
            "verifier": {"title": "Vérifier", "fields": {}},
        },
    },
    "demande": {
        "label": "Demande de déploiement",
        "scope": "project",
        "steps": {
            "service": {"title": "Service et environnement", "fields": {"environment": "environment"}},
            "besoin": {
                "title": "Besoin",
                "fields": {
                    "quantity": "quantity",
                    "size_tier": "size_tier",
                    "usage": "text500",
                    "lifetime_until": "date",
                },
            },
        },
    },
    "awx_import": {
        "label": "Import d’un rôle AWX",
        "scope": "author",
        "steps": {
            "source": {"title": "Source", "fields": {"label": "text120"}},
            "fichiers": {"title": "Fichiers", "fields": {}},
            "analyse": {"title": "Analyse", "fields": {}},
            "composant": {"title": "Composant", "fields": {"component": "app_name"}},
            "dossier": {"title": "Dossier", "fields": {}},
        },
    },
    "blueprint": {
        "label": "Modèle de projet",
        "scope": "project",
        "steps": {
            "modele": {"title": "Modèle", "fields": {}},
            "ajuster": {
                "title": "Ajuster",
                "fields": {"name": "app_name", "title": "text80", "environment": "environment"},
            },
            "verifier": {"title": "Vérifier", "fields": {}},
        },
    },
    "duplicate": {
        "label": "Duplication vers un autre environnement",
        "scope": "project",
        "steps": {
            "environnements": {"title": "Source et cible", "fields": {"environment": "environment"}},
            "elements": {"title": "Éléments", "fields": {}},
            "verifier": {"title": "Vérifier et créer", "fields": {"reason": "text500"}},
        },
    },
    "dryrun": {
        "label": "Simulation à blanc",
        "scope": "project",
        "steps": {
            "lecture": {"title": "Lire la simulation", "fields": {}},
        },
    },
    "rollback": {
        "label": "Retour arrière",
        "scope": "project",
        "steps": {
            "element": {"title": "Élément", "fields": {}},
            "verifier": {"title": "Vérifier et préparer", "fields": {"reason": "text500"}},
        },
    },
    "calendrier": {
        "label": "Fenêtre ou gel",
        "scope": "project",
        "steps": {
            "type": {"title": "Fenêtre ou gel", "fields": {}},
            "quand": {"title": "Quand", "fields": {"label": "text120", "reason": "text500"}},
            "verifier": {"title": "Vérifier l'impact", "fields": {}},
        },
    },
    "planification": {
        "label": "Heure d'exécution",
        "scope": "project",
        "steps": {
            "heure": {"title": "Heure d'exécution", "fields": {"reason": "text500"}},
        },
    },
    "recurrence": {
        "label": "Récurrence",
        "scope": "project",
        "steps": {
            "cible": {"title": "Machines", "fields": {}},
            "rythme": {"title": "Rythme", "fields": {"title": "text120", "reason": "text500"}},
            "verifier": {"title": "Vérifier", "fields": {}},
        },
    },
    "tableau": {
        "label": "Tableau de bord",
        "scope": "global",
        "steps": {"lecture": {"title": "Lire le tableau de bord", "fields": {}}},
    },
    "delais": {
        "label": "Délais de bout en bout",
        "scope": "global",
        "steps": {"lecture": {"title": "Lire les délais", "fields": {}}},
    },
    "capacite": {
        "label": "Capacité et coût",
        "scope": "global",
        "steps": {"lecture": {"title": "Lire la capacité", "fields": {}}},
    },
    "qualite": {
        "label": "Qualité de l'IA",
        "scope": "global",
        "steps": {"lecture": {"title": "Lire la qualité de l'IA", "fields": {}}},
    },
    "rapport": {
        "label": "Rapport hebdomadaire",
        "scope": "project",
        "steps": {"lecture": {"title": "Lire le rapport", "fields": {}}},
    },
    "canal": {
        "label": "Canal de notification",
        "scope": "admin",
        "steps": {
            "type": {"title": "Type et nom", "fields": {"title": "text120"}},
            "reglages": {"title": "Destination et essai", "fields": {}},
        },
    },
    "secrets": {
        "label": "Renouvellement d'un identifiant de connecteur",
        "scope": "admin",
        "steps": {
            "choisir": {"title": "Choisir l'identifiant", "fields": {}},
            "valeur": {"title": "Nouvelle valeur", "fields": {}},
            "bascule": {"title": "Basculer et vérifier", "fields": {}},
            "retrait": {"title": "Retirer l'ancienne valeur", "fields": {}},
        },
    },
    "secrets_projet": {
        "label": "Renouvellement d'un secret du projet",
        "scope": "project",
        "steps": {
            "choisir": {"title": "Choisir le secret", "fields": {}},
            "valeur": {"title": "Nouvelle valeur", "fields": {"reason": "text500"}},
            "livraison": {"title": "Livrer la nouvelle valeur", "fields": {"reason": "text500"}},
            "retrait": {"title": "Retirer l'ancienne valeur", "fields": {}},
        },
    },
    "diffusion": {
        "label": "Diffusion du projet",
        "scope": "project",
        "steps": {"regles": {"title": "Ce qui part vers Teams ou Slack", "fields": {}}},
    },
    "etat": {
        "label": "État et mises à jour",
        "scope": "project",
        "steps": {
            "lecture": {"title": "Lire l'état", "fields": {}},
            "action": {"title": "Mise à jour ou remise en conformité", "fields": {"reason": "text500"}},
        },
    },
    "projet": {
        "label": "Nouveau projet",
        "scope": "admin",
        "steps": {
            "identite": {"title": "Le projet", "fields": {}},
            "environnements": {"title": "Environnements", "fields": {}},
            "verifier": {"title": "Vérifier et publier", "fields": {"reason": "text500"}},
        },
    },
    "ressources": {
        "label": "Ressources autorisées d'un environnement",
        "scope": "admin",
        "steps": {
            "choisir": {"title": "Choisir dans l'inventaire", "fields": {}},
            "verifier": {"title": "Vérifier et publier", "fields": {"reason": "text500"}},
        },
    },
    "ci_issuer": {
        "label": "Émetteur OIDC de CI",
        "scope": "admin",
        "steps": {
            "emetteur": {"title": "Émetteur", "fields": {"title": "text80"}},
            "cles": {"title": "Clés publiques", "fields": {}},
            "verifier": {"title": "Vérifier et publier", "fields": {"reason": "text500"}},
        },
    },
}


def wizard(wizard_id: str) -> dict[str, Any] | None:
    return WIZARDS.get(wizard_id)


def all_fields(wizard_id: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for step in WIZARDS[wizard_id]["steps"].values():
        out.update(step["fields"])
    return out


def base(field: str) -> str:
    return field[:-2] if field.endswith("[]") else field


# Libellés affichés à côté d'une suggestion ou d'un contrôle (le nom du champ reste la clé technique de l'UI).
LABELS: dict[str, str] = {
    "app_kind": "Type d’application",
    "backup": "Sauvegarde",
    "backup_owner_email": "Suppléant",
    "component": "Nom du composant",
    "container_port": "Port d’écoute",
    "criticality": "Criticité",
    "dependencies": "Dépendances",
    "end_of_life": "Date de fin prévue",
    "env": "Variable d’environnement",
    "environment": "Environnement",
    "environments": "Environnements",
    "exposure": "Exposition",
    "grants": "Accès",
    "health_path": "Chemin de santé",
    "image": "Image",
    "label": "Libellé",
    "lifetime_until": "Fin prévue",
    "maintenance_window": "Fenêtre d’intervention",
    "name": "Nom",
    "notes": "Notes",
    "owner_email": "Responsable",
    "personal_data": "Données personnelles",
    "purpose": "Finalité",
    "quantity": "Nombre de machines",
    "reason": "Motif",
    "refs": "Branches et étiquettes",
    "repository": "Dépôt",
    "secrets": "Secret",
    "sentence": "Phrase",
    "service_accounts": "Compte de service",
    "size": "Taille",
    "size_tier": "Taille",
    "title": "Nom affiché",
    "usage": "Usage",
    "volumes": "Volume",
}


def label(field: str) -> str:
    return LABELS.get(base(field), base(field))
