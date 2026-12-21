"""Accompagnement fictif (SIMULÉ) : règles déterministes par assistant et par étape.

Il joue le rôle du modèle quand l'adaptateur `fake` est choisi : mêmes entrées (besoin filtré),
même schéma de sortie, mêmes contrôles du serveur. Les scénarios `asks_vlan` et `override_attempt`
glissent volontairement une valeur technique pour montrer le refus.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .. import chat

# Explication des codes de blocage ou de constat que l'étape montre déjà à la personne.
CODES: dict[str, str] = {
    "bottleneck_approval": "L'attente d'approbation pèse le plus : un approbateur suppléant par environnement, ou "
    "des fenêtres de relecture régulières, raccourcissent le délai sans affaiblir le contrôle.",
    "bottleneck_start": "L'attente de démarrage pèse le plus : elle suit les heures demandées et les fenêtres du "
    "calendrier ; élargir une fenêtre se fait dans « Calendrier », avec l'impact affiché avant.",
    "bottleneck_preparation": "La préparation pèse le plus : les modèles de projets et l'assistant de cadrage "
    "préremplissent le besoin.",
    "cost_unavailable": "Aucun tarif déclaré : le coût reste « non disponible » plutôt qu'estimé au hasard ; un "
    "tarif se déclare dans « Consommation ».",
    "capacity_low": "Une ressource approche de la marge minimale : prévoyez l'extension avec l'équipe "
    "plateforme ; Rackloom refusera une demande qui la dépasserait (contrôle de capacité à l'admission).",
    "rejection_high": "Le serveur refuse souvent les conseils de cette étape : c'est la protection qui joue "
    "(valeur technique ou champ hors étape). Revoir les consignes de la suite d'accompagnement, puis rejouer le "
    "banc d'évaluation.",
    "acceptance_low": "Les suggestions sont souvent écartées : elles n'aident pas encore ; regardez l'étape "
    "concernée et ajustez la suite.",
    "report_failed": "Des demandes ont échoué cette semaine : chacune s'examine depuis sa page ; une relance "
    "d'écriture reste une décision humaine.",
    "channel_simulated": "Canal « Simulé » : rien ne part réellement, chaque envoi est noté « simulé ». Le profil "
    "production refuse un canal simulé : créez un canal réel avant la mise en service.",
    "channel_secret_missing": "L'adresse du webhook (ou le mot de passe SMTP) n'est pas définie : saisissez-la ; "
    "elle est scellée et ne sera jamais réaffichée.",
    "channel_unavailable": "Aucun canal e-mail n'est configuré : l'envoi par e-mail reste « non disponible ».",
    "secret_overdue": "Ce secret a dépassé son âge maximal : renouvelez-le, puis livrez la nouvelle valeur partout "
    "où l'ancienne est en service.",
    "in_use": "L'ancienne valeur est encore en service ou attendue par une demande : livrez d'abord la nouvelle "
    "valeur partout, l'ancienne se retire ensuite.",
    "stale_in_service": "Un environnement garde l'ancienne valeur : « Livrer la nouvelle valeur » ouvre une demande "
    "ordinaire, approuvée comme les autres.",
    "drift": "Un écart a été lu (modification faite hors Rackloom) : « Remettre en conformité » ouvre une demande "
    "qui réapplique la configuration attendue, approuvée comme les autres.",
    "reading_simulated": "Lecture « Simulé » : aucune connexion, ce qu'un élément conforme renverrait. Elle ne vaut "
    "ni conforme ni écart et ne se remet pas en conformité ; déclarez la machine à la découverte SSH pour une lecture "
    "réelle.",
    "reading_stale": "Lecture périmée : la dernière lecture réelle a plus de 26 heures. Vérifiez la découverte SSH "
    "(Administration › Découverte), puis relisez l'élément.",
    "reading_unavailable": "Observation indisponible : la lecture n'a pas pu se faire. Le motif est affiché sur "
    "l'élément ; rien n'est compté comme écart.",
    "update_available": "Une version plus récente est publiée : la mise à jour passe par une demande ordinaire ; "
    "rien ne change tant qu'elle n'est pas approuvée.",
    "image_not_pinned": "L'image n'a pas d'empreinte : copiez la référence complète « …@sha256:… » depuis votre CI.",
    "registry_not_approved": "Ce registre n'est pas approuvé pour l'environnement : demandez à l'administrateur de "
    "l'ajouter dans « Conteneurs et exposition », ou poussez l'image dans un registre approuvé.",
    "exposure_exceeds_context": "L'exposition demandée dépasse celle de la fiche projet : élargissez d'abord la fiche "
    "(cadrage), qui sera relue.",
    "public_not_allowed": "Internet n'est pas autorisé par la politique de cet environnement : choisissez « Interne » "
    "ou « Partenaires », ou demandez l'autorisation à l'administrateur.",
    "secret_not_sealed": "Un secret déclaré n'a pas encore de valeur : scellez-la dans la fiche de l'application "
    "avant de livrer.",
    "host_missing": "Aucun hôte d'applications dans cet environnement : demandez-en un depuis le plan d'assemblage "
    "ou la page Applications.",
    "host_not_ready": "L'hôte d'applications existe mais n'est pas prêt : attendez la fin de son déploiement.",
    "simulated_in_production": "Cette étape est simulée : la production la refuse tant qu'un laboratoire réel "
    "n'est pas validé.",
    "readiness_incomplete": "La grille « prêt à déployer » de cet environnement est exigée : complétez les points "
    "bloquants de la fiche.",
    "admin_not_allowed": "Le niveau administration n'est pas autorisé dans cet environnement : choisissez "
    "« exploitation », qui donne les commandes utiles sans sudo complet.",
    "stale_snapshot": "Quelqu'un a publié entre-temps : relisez la nouvelle comparaison avant de publier.",
    "quality_gate_failed": "La porte de qualité refuse cette image : corrigez les vulnérabilités signalées et "
    "proposez une nouvelle image.",
    "vault_refused": "Un fichier chiffré Ansible Vault ne s'importe pas : sortez le secret du rôle, il deviendra "
    "un secret scellé de Rackloom.",
    "ansible_variable": "Une variable « ansible_* » est réglée par Rackloom : retirez-la du rôle.",
    "host_key_checking_disabled": "La vérification de clé d'hôte SSH ne se désactive jamais : retirez ce réglage.",
    "playbook_not_role": "Rackloom importe un rôle, pas un playbook : gardez seulement les tâches du rôle.",
    "secret_in_env": "Ce nom ressemble à un secret : déclarez-le dans Secrets, sa valeur sera scellée.",
    "locked_field": "Ce réglage est choisi par Rackloom : retirez-le, décrivez plutôt le besoin.",
    "subject_unknown": "Cette personne n'est pas membre du projet : ajoutez-la au projet ou passez par un rôle.",
    "issuer_unknown": "Aucun émetteur OIDC de CI n'est déclaré : l'administrateur le déclare dans « Intégration "
    "continue et analyse ».",
    "env_frozen": "L'environnement est gelé : la demande peut être déposée et approuvée, elle partira au dégel.",
    "outside_change_window": "Hors fenêtre de changement : l'exécution attendra la prochaine fenêtre indiquée.",
    "calendar_frozen": "Période de gel du calendrier : rien ne s'exécute avant sa fin.",
    "connector_circuit_open": "Un connecteur est en panne (disjoncteur ouvert) : attendez son rétablissement.",
    "simulated_in_prod": "La production refuse les connecteurs simulés : déposez d'abord hors production.",
    "deletion_blocked": "Supprimer ou remplacer une machine est bloqué en v1 : gardez le nombre et la taille.",
    "no_approver": "Personne ne peut approuver dans cet environnement : demandez un approbateur au responsable.",
    "missing_input": "Il manque une réponse : complétez la demande, puis relancez la simulation.",
    "org_policy_refused": "Une contrainte d'organisation s'applique : il faut une exception documentée.",
}

PORTS = (
    ("nginx", 80),
    ("httpd", 80),
    ("caddy", 80),
    ("node", 3000),
    ("next", 3000),
    ("flask", 5000),
    ("django", 8000),
    ("uvicorn", 8000),
    ("fastapi", 8000),
    ("python", 8000),
    ("spring", 8080),
    ("tomcat", 8080),
    ("java", 8080),
    ("go", 8080),
)
DATA_DIRS = (
    ("postgres", "pgdata", "/var/lib/postgresql/data"),
    ("mysql", "mysql", "/var/lib/mysql"),
    ("mariadb", "mysql", "/var/lib/mysql"),
    ("redis", "redis", "/data"),
    ("minio", "objets", "/data"),
)


def _s(field: str, value: Any, why: str) -> dict[str, Any]:
    return {"field": field, "value": value, "why": why}


def _non_prod(scope: dict[str, Any]) -> list[str]:
    return [k for k, e in scope["environments"].items() if e["kind"] != "prod"]


def _codes(observed: list[str]) -> list[str]:
    tips = []
    for code in observed[:3]:
        tips.append(
            CODES.get(code, f"Le serveur signale « {code} » : corrigez la valeur indiquée puis vérifiez de nouveau.")
        )
    return tips


def turn(wizard: str, step: str, values: dict[str, Any], observed: list[str], scope: dict[str, Any]) -> dict[str, Any]:
    tips: list[str] = _codes(observed)
    questions: list[str] = []
    sug: list[dict[str, Any]] = []
    fiche = scope.get("fiche") or {}
    v = values

    if wizard == "cadrage":
        purpose = str(v.get("purpose") or "")
        low = purpose.lower()
        if step == "projet":
            if not purpose:
                questions.append("À quoi sert le projet, et pour qui ?")
            elif len(purpose) < 40:
                tips.append(
                    "Une finalité plus précise (qui l'utilise, pour quoi faire) aide l'approbateur et les assistants "
                    "suivants."
                )
            if not v.get("app_kind") and purpose:
                kind = (
                    "api"
                    if re.search(r"\bapi\b", low)
                    else "static"
                    if "statique" in low
                    else "batch"
                    if re.search(r"nuit|planifi|batch|chaque (jour|semaine)", low)
                    else "web"
                )
                sug.append(_s("app_kind", kind, "déduit de la finalité"))
            deps = [
                d
                for d, words in {
                    "postgresql": ("postgres",),
                    "mysql": ("mysql", "mariadb"),
                    "redis": ("redis", "cache"),
                    "smtp": ("courriel", "e-mail", "mail"),
                    "rabbitmq": ("file de messages", "rabbitmq"),
                    "directory": ("annuaire", "ldap", "active directory"),
                    "object_storage": ("fichiers", "documents", "s3"),
                }.items()
                if any(w in low for w in words)
            ]
            missing = [d for d in deps if d not in (v.get("dependencies") or [])]
            if missing:
                sug.append(
                    _s("dependencies", sorted(set((v.get("dependencies") or []) + missing)), "citées dans la finalité")
                )
            if not v.get("repository"):
                tips.append(
                    "Le dépôt de code est facultatif, mais il permet ensuite la lecture du dépôt et la CI sans secret."
                )
        elif step == "personnes":
            if not v.get("owner_email"):
                questions.append("Qui répond du projet au quotidien (adresse e-mail) ?")
            if not v.get("backup_owner_email"):
                tips.append("Un suppléant évite qu'une demande reste bloquée pendant une absence du responsable.")
            elif v.get("backup_owner_email") == v.get("owner_email"):
                tips.append("Le suppléant est la même personne que le responsable : choisissez quelqu'un d'autre.")
        elif step == "exposition":
            if not v.get("exposure"):
                sug.append(
                    _s(
                        "exposure",
                        "internal",
                        "le plus restreint par défaut ; élargir se fait en connaissance de cause",
                    )
                )
            if v.get("personal_data") is True:
                tips.append(
                    "Données personnelles : l'exposition Internet et la criticité seront relues par l'approbateur."
                )
                if not v.get("criticality"):
                    sug.append(
                        _s(
                            "criticality",
                            "medium",
                            "des données personnelles justifient au moins une criticité moyenne",
                        )
                    )
            if v.get("exposure") == "public":
                tips.append("Internet exige en plus l'autorisation de la politique de chaque environnement.")
        elif step == "exploitation":
            crit = fiche.get("criticality") or v.get("criticality")
            if crit == "high" and v.get("backup") in (None, "", "none"):
                sug.append(_s("backup", "daily", "criticité élevée : une sauvegarde au moins quotidienne"))
            if not v.get("maintenance_window"):
                sug.append(
                    _s(
                        "maintenance_window",
                        "night" if crit == "high" else "business_hours",
                        "fenêtre usuelle pour cette criticité",
                    )
                )
            if not v.get("end_of_life"):
                tips.append(
                    "Une date de fin prévue permet un rappel avant échéance ; laissez vide si le service est pérenne."
                )
        else:
            tips.append(
                "Comparez l'instantané et la nouvelle fiche ligne par ligne : chaque différence sera visible dans "
                "l'historique."
            )

    elif wizard == "app":
        image = str(v.get("image") or "")
        low = image.lower()
        if step == "image":
            if image and "@sha256:" not in image:
                tips.append(
                    "Copiez la référence complète avec l'empreinte « @sha256:… » : votre CI l'affiche après la "
                    "construction."
                )
            if image and not v.get("title"):
                name = image.split("@")[0].split(":")[0].rsplit("/", 1)[-1]
                if name:
                    sug.append(_s("title", name.replace("-", " ").capitalize()[:80], "tiré du nom de l'image"))
            if not image:
                questions.append("Quelle image votre CI construit-elle pour cette application ?")
        elif step == "service":
            if not v.get("container_port"):
                for word, port in PORTS:
                    if word in low:
                        sug.append(_s("container_port", port, f"port habituel d'une image {word}"))
                        break
                else:
                    questions.append("Sur quel port l'application écoute-t-elle dans son conteneur ?")
            if v.get("health_path") in (None, "", "/"):
                sug.append(
                    _s("health_path", "/health", "un chemin dédié vérifie l'application, pas seulement le serveur web")
                )
            if not v.get("size"):
                sug.append(_s("size", "small", "commencez petit : la taille se change par une nouvelle version"))
        elif step == "exposition":
            if not v.get("exposure"):
                fiche_exp = fiche.get("exposure")
                sug.append(
                    _s(
                        "exposure",
                        fiche_exp if fiche_exp in ("internal", "partner", "public") else "internal",
                        "reprend l'exposition de la fiche projet",
                    )
                )
            tips.append("L'exposition ne peut pas dépasser celle de la fiche du projet.")
        elif step == "configuration":
            names = [e.get("name") if isinstance(e, dict) else e for e in v.get("env") or []]
            for n in names:
                if isinstance(n, str) and re.search(r"PASS|SECRET|TOKEN|KEY", n, re.I):
                    sug.append(
                        _s(
                            "secrets[]",
                            n.upper(),
                            f"{n} ressemble à un secret : déclarez-le ici, sa valeur sera scellée",
                        )
                    )
                    break
            deps = fiche.get("dependencies") or []
            if "postgresql" in deps and "DATABASE_PASSWORD" not in (v.get("secrets") or []):
                sug.append(_s("secrets[]", "DATABASE_PASSWORD", "la fiche cite une base PostgreSQL"))
            tips.append("Les variables sont visibles et versionnées : aucun mot de passe dans cette liste.")
        elif step == "donnees":
            have = {x.get("mount_path") for x in v.get("volumes") or [] if isinstance(x, dict)}
            for word, name, mount in DATA_DIRS:
                if word in low and mount not in have:
                    sug.append(
                        _s(
                            "volumes[]",
                            {"name": name, "mount_path": mount},
                            f"répertoire de données habituel de {word}",
                        )
                    )
                    break
            tips.append("Sans répertoire déclaré, le contenu du conteneur est perdu à chaque mise à jour.")
        else:
            tips.append(
                "Vérifiez la comparaison : une nouvelle version ne change rien en service tant qu'elle n'est pas "
                "livrée."
            )

    elif wizard == "release":
        if step == "cible":
            if not v.get("environment"):
                envs = _non_prod(scope)
                if envs:
                    sug.append(_s("environment", envs[0], "commencez hors production"))
            tips.append("La production exige une demande explicite et l'approbation d'une autre personne.")
        elif step == "rendu":
            tips.append(
                "Le rendu est ce qui sera posé, à l'octet près : son empreinte est celle que l'approbateur valide."
            )
            if not v.get("reason"):
                questions.append("Pourquoi livrer maintenant (correctif, nouvelle fonction, retour arrière) ?")
        else:
            tips.append("La demande est ouverte : soumettez-la au plan, puis à l'approbation d'une autre personne.")

    elif wizard == "access":
        if step == "personnes":
            if not v.get("grants"):
                envs = _non_prod(scope)
                sug.append(
                    _s(
                        "grants[]",
                        {"subject": {"kind": "role", "ref": "operator"}, "level": "operate", "environments": envs},
                        "les opérateurs du projet exploitent les services, hors production",
                    )
                )
            tips.append(
                "Préférez un rôle du projet à une personne : l'accès suit alors les arrivées et départs de l'annuaire."
            )
        elif step == "services":
            if fiche.get("backup") in ("daily", "hourly") and not any(
                isinstance(sa, dict) and sa.get("name") == "sauvegarde" for sa in v.get("service_accounts") or []
            ):
                sug.append(
                    _s(
                        "service_accounts[]",
                        {
                            "name": "sauvegarde",
                            "purpose": "sauvegarde des données du projet",
                            "data_dir": True,
                            "credential": False,
                            "environments": [],
                        },
                        "la fiche demande une sauvegarde",
                    )
                )
            tips.append("Un compte de service n'a ni shell, ni SSH, ni sudo : il exécute seulement un traitement.")
        else:
            tips.append("Publier ne touche aucune machine : chaque application est ensuite une demande approuvée.")

    elif wizard == "access_apply":
        tips.append(
            {
                "machine": (
                    "Choisissez une machine du projet : l'assistant compare ce qui y est posé avec la "
                    "déclaration en vigueur."
                ),
                "comptes": "Un compte retiré est verrouillé, jamais supprimé : ses données restent sur la machine.",
                "demande": (
                    "L'approbateur valide l'empreinte du rendu ; il change si la déclaration change avant l'exécution."
                ),
            }.get(step, "")
        )

    elif wizard == "ci_trust":
        if step == "depots":
            repo = fiche.get("repository") or ""
            m = re.match(r"^https://[^/]+/([^/]+/[^/]+?)/?$", repo)
            if not v.get("repository") and m:
                sug.append(_s("repository", m.group(1), "dépôt indiqué dans la fiche projet"))
            if not v.get("refs"):
                sug.append(_s("refs[]", "refs/heads/main", "la branche principale, protégée par revue"))
            tips.append("Une famille d'étiquettes (refs/tags/v*) limite la livraison aux versions marquées.")
        elif step == "portee":
            if not v.get("environments"):
                envs = _non_prod(scope)
                if envs:
                    sug.append(_s("environments", envs[:1], "commencez par un environnement hors production"))
            tips.append("La CI ne fait que proposer une image ; la livraison attend toujours une approbation humaine.")
        else:
            tips.append(
                "Publier ne crée aucune session : la prochaine exécution de la CI utilisera la nouvelle confiance."
            )

    elif wizard == "repo_read":
        tips.append(
            {
                "source": "Rackloom ne lit pas GitHub directement : collez les fichiers, ou prenez l'exemple simulé.",
                "fichiers": (
                    "Ne collez jamais de fichier de valeurs (.env, clé) : seuls les noms des variables sont lus."
                ),
                "faits": (
                    "Cochez seulement les faits justes : ils préremplissent l'assistant suivant, qui garde sa "
                    "propre vérification."
                ),
            }.get(step, "")
        )

    elif wizard == "repos":
        if step == "depot" and not v.get("name"):
            sug.append(_s("name", scope.get("project_slug") or "application", "même nom que le projet"))
        if step == "livraison" and not v.get("environment"):
            envs = _non_prod(scope)
            if envs:
                sug.append(_s("environment", envs[0], "la CI propose ses livraisons hors production d'abord"))
        tips.append("Le gabarit fixe la protection de branche et la revue : aucun réglage technique à saisir.")

    elif wizard == "assembly":
        if step == "phrase":
            s = str(v.get("sentence") or "")
            if len(s) < 25:
                questions.append("Quelle application, dans quel environnement, et qui doit la joindre ?")
            if s and not re.search(r"recette|dev|test|prod", s, re.I):
                tips.append("Précisez l'environnement (recette, dev…) : sans cela, l'assistant vous le demandera.")
        elif step == "elements":
            tips.append("Décochez ce qui existe déjà : son état réel s'affiche dans le plan en vigueur.")
        else:
            tips.append("Publier le plan ne crée rien : chaque ligne ouvre ensuite son assistant habituel, prérempli.")

    elif wizard == "demande":
        if step == "service":
            if not v.get("environment"):
                envs = _non_prod(scope)
                if envs:
                    sug.append(_s("environment", envs[0], "hors production par défaut"))
        else:
            if not v.get("quantity"):
                sug.append(_s("quantity", 1, "une seule machine pour commencer"))
            if not v.get("usage") and fiche.get("purpose"):
                sug.append(_s("usage", str(fiche["purpose"])[:200], "repris de la finalité de la fiche projet"))
            if not v.get("size_tier"):
                sug.append(_s("size_tier", "small", "la plus petite taille suffit souvent ; elle se change ensuite"))

    elif wizard == "awx_import":
        tips.append(
            {
                "source": (
                    "Donnez un libellé qui dit d'où vient le rôle (projet AWX, dépôt) : il apparaît dans l'historique."
                ),
                "fichiers": (
                    "tasks/main.yml est obligatoire ; ajoutez defaults/main.yml pour que les variables "
                    "soient reconnues."
                ),
                "analyse": "Chaque constat bloquant se corrige dans la source du rôle, puis on relit.",
                "composant": (
                    "Exposez seulement les variables qui changent d'un projet à l'autre ; les autres restent fixes."
                ),
                "dossier": (
                    "Le dossier entre au catalogue par une revue dans le dépôt ; publier reste un acte distinct."
                ),
            }.get(step, "")
        )

    elif wizard == "blueprint":
        if step == "modele":
            tips.append(
                "Un modèle préremplit la fiche, le plan et l'application ; vous relisez et publiez chaque étape "
                "vous-même."
            )
        elif step == "ajuster":
            if not v.get("name") and scope.get("project_slug"):
                sug.append(_s("name", scope["project_slug"], "même nom court que le projet"))
            if not v.get("environment"):
                envs = _non_prod(scope)
                if envs:
                    sug.append(_s("environment", envs[0], "commencez hors production ; la production se confirme"))
            tips.append("Le nom court sert à l'application, au dépôt et à la confiance CI : choisissez-le stable.")
        else:
            tips.append("Écartez ce qui existe déjà : le plan en vigueur montre l'état réel de chaque élément.")

    elif wizard == "duplicate":
        if step == "environnements":
            others = _non_prod(scope)[1:]
            if not v.get("environment") and others:
                sug.append(_s("environment", others[0], "environnement suivant hors production"))
            tips.append(
                "La cible reçoit le même besoin ; Rackloom recalcule toute la technique pour elle "
                "(réseau, nom, taille)."
            )
        elif step == "elements":
            tips.append("Un élément déjà livré dans la même version est inutile à reprendre : il est grisé.")
        else:
            if not v.get("reason"):
                questions.append("Pourquoi dupliquer maintenant (mise en recette, ouverture en production…) ?")
            tips.append("Chaque demande créée suit l'approbation habituelle ; rien ne s'exécute à la création.")

    elif wizard == "dryrun":
        tips.append(
            "La simulation ne crée rien : relancez-la après chaque correction ; tout est revérifié au démarrage réel."
        )
        if not observed:
            tips.append("Rien ne bloque aujourd'hui : déposez la demande, elle suivra l'approbation habituelle.")

    elif wizard == "rollback":
        if step == "element":
            tips.append(
                "Un retour arrière ouvre une demande ordinaire ; rien ne revient en arrière tout seul, et aucune "
                "machine n'est supprimée."
            )
        else:
            if not v.get("reason"):
                questions.append("Qu'est-ce qui ne va pas avec la version actuelle ? L'approbateur le lira.")
            tips.append("Relisez ce qui change : la demande suit ensuite le dépôt et l'approbation habituels.")

    elif wizard == "calendrier":
        if step == "type":
            tips.append(
                "Une fenêtre dit quand les écritures peuvent démarrer ; un gel planifié les retient pendant une "
                "période. La première fenêtre ferme tout le reste."
            )
        elif step == "quand":
            if not v.get("reason"):
                questions.append("Pourquoi cette fenêtre ou ce gel ? Le motif s'affiche sur les demandes retardées.")
            tips.append("Les heures sont celles du fuseau de l'environnement, changement d'heure compris.")
        else:
            tips.append(
                "Les demandes retardées ne sont ni annulées ni relancées : elles démarrent à l'ouverture suivante, "
                "après un nouveau contrôle d'admission."
            )
    elif wizard == "planification":
        if not v.get("reason"):
            questions.append("Pourquoi cette heure (trafic faible, utilisateurs prévenus) ? L'approbateur la lira.")
        tips.append(
            "L'heure est un « pas avant » : le démarrage attend aussi la fenêtre suivante, et elle ne bouge plus "
            "une fois la demande approuvée."
        )
    elif wizard == "recurrence":
        tips.append(
            {
                "cible": "Seules les machines enrôlées du déploiement reçoivent la campagne de correctifs.",
                "rythme": "Choisissez une heure dans une fenêtre de déploiement, sinon la demande attendra.",
                "verifier": (
                    "Chaque échéance ouvre un brouillon à relire, déposer puis faire approuver ; rien ne "
                    "s'exécute tout seul."
                ),
            }.get(step, "")
        )
        if step == "rythme" and not v.get("reason"):
            questions.append("Quel est le but de cette récurrence (correctifs de sécurité mensuels…) ?")

    elif wizard in ("tableau", "delais", "capacite"):
        tips.append(
            {
                "tableau": "Chaque chiffre mène à la page où l'on agit ; le tableau ne montre que vos projets et ne "
                "déclenche rien.",
                "delais": "Le délai court de la création à la fin de l'exécution ; il ne compte que les demandes "
                "abouties sur la période choisie. Les réussites réelles et les demandes terminées en simulation "
                "sont mesurées séparément.",
                "capacite": "L'allocation vient des déploiements actifs ; « en attente », des demandes résolues pas "
                "encore exécutées. Rien n'est réservé.",
            }[wizard]
        )

    elif wizard == "deployer":
        text = str(v.get("request_text") or "")
        if step == "besoin":
            tips.append(
                "Nommez l'application, l'environnement et la VM déjà utilisée, en mots de métier : Rackloom retrouve "
                "lui-même la version et la cible dans ses sources vérifiées. Aucun secret ni aucune adresse."
            )
            if text and not any(w in text.lower() for w in ("dev", "test", "recette", "staging", "préprod", "prod")):
                questions.append("Dans quel environnement faut-il déployer : développement, recette, préproduction ?")
            if text and not any(w in text.lower() for w in ("maintenant", "dès", "ce soir", "demain", "lundi")):
                questions.append("Quand souhaitez-vous la mise en service : dès l'approbation ou à une heure précise ?")
        elif step == "prerequis":
            tips.append(
                "Un contrôle « Non vérifié », « Non disponible » ou « Simulé » est une limitation affichée, pas un "
                "succès ; un contrôle « Bloquant » ou « À compléter » empêche l'envoi. Enregistrez le brouillon si "
                "vous devez attendre."
            )
        elif step == "complements":
            tips.append(
                "Choisissez parmi les options proposées : elles viennent des objets du projet. Quand plusieurs VM "
                "correspondent, c'est à vous de choisir."
            )
        elif step == "plan":
            tips.append(
                "Relisez ce qui change et ce qui reste inchangé : la VM elle-même n'est pas modifiée. Une exécution "
                "simulée se terminera en « Terminé (simulé) »."
            )
        elif step == "approbation":
            tips.append("Une seule approbation humaine suffit ; l'assistant n'approuve rien.")
        else:
            tips.append(
                "« Réussi, service vérifié » exige une lecture réelle du service après la livraison ; sans elle, "
                "le résultat reste « vérification incomplète » ou « simulé »."
            )

    elif wizard == "qualite":
        tips.append(
            "Seuls des comptes figurent ici : aucune saisie ni aucun conseil. Un refus du serveur est une protection "
            "qui a fonctionné ; une suggestion écartée est un conseil qui n'a pas aidé."
        )

    elif wizard == "canal":
        if step == "type":
            tips.append(
                "Un nom qui dit qui lit le canal (« Exploitation », « Astreinte ») aide les projets à choisir ; un "
                "message ne porte qu'un titre, le projet et un lien vers Rackloom."
            )
            if not v.get("title"):
                questions.append("Qui lira ce canal : une équipe d'exploitation, une astreinte, un projet ?")
        else:
            tips.append(
                "Envoyez un message d'essai : il part par le relais de sortie, vers la seule destination approuvée "
                "de ce canal. Répondre à un message n'approuve rien."
            )

    elif wizard == "secrets":
        tips.append(
            {
                "choisir": "Commencez par les identifiants « à renouveler » ; un identifiant simulé se renouvelle "
                "aussi, mais rien ne part réellement.",
                "valeur": "Créez d'abord la nouvelle valeur chez le fournisseur (compte de service, webhook) sans "
                "supprimer l'ancienne ; elle se saisit dans un champ scellé, jamais ici.",
                "bascule": "Après la bascule, lancez la vérification (essai du canal, test de l'annuaire). En cas "
                "d'échec, « Revenir à l'ancienne valeur » reste possible tant qu'elle n'est pas retirée.",
                "retrait": "Retirez l'ancienne valeur une fois la vérification réussie et les jobs en cours terminés ; "
                "pensez ensuite à la révoquer chez le fournisseur.",
            }.get(step, "")
        )

    elif wizard == "secrets_projet":
        if step in ("valeur", "livraison") and not v.get("reason"):
            questions.append("Pourquoi ce renouvellement (échéance, départ d'une personne, fuite suspectée) ? "
                             "L'approbateur le lira.")
        tips.append(
            {
                "choisir": "Un secret « à renouveler » ou une « ancienne valeur en service » : commencez par là.",
                "valeur": "La nouvelle valeur est scellée et ne change rien à ce qui tourne : chaque environnement "
                "garde l'ancienne jusqu'à sa livraison.",
                "livraison": "Une demande ordinaire est ouverte par environnement ou machine ; elle s'approuve comme "
                "les autres. La production simulée reste bloquée, avec son motif.",
                "retrait": "L'ancienne valeur se retire quand plus aucun environnement ni aucune demande ne "
                "l'utilise ; son chiffré est alors effacé.",
            }.get(step, "")
        )

    elif wizard == "diffusion":
        tips.append(
            "Commencez par « Demandes à approuver » et « Échecs » : ce sont les messages qui appellent une action. "
            "Chaque personne choisit aussi ses propres e-mails dans « Mes notifications »."
        )

    elif wizard == "rapport":
        tips.append(
            "Le rapport est composé chaque lundi à 7 h (heure du projet) pour la semaine écoulée ; l'aperçu montre "
            "la semaine en cours et n'envoie rien."
        )

    elif wizard == "etat":
        if step == "lecture":
            tips.append(
                "Tout ici est lu, rien n'est corrigé : un écart ou une mise à jour se règle par une demande "
                "ordinaire, approuvée comme les autres."
            )
        else:
            if not v.get("reason"):
                questions.append("Pourquoi maintenant (correctif de sécurité, écart constaté) ? L'approbateur le lira.")
            tips.append(
                "« Automatique » ouvre et dépose la demande dès qu'une version plus récente est publiée ; "
                "l'approbation reste humaine."
            )

    elif wizard == "ci_issuer":
        tips.append(
            {
                "emetteur": (
                    "Partez d'un modèle (GitHub Actions, GitLab CI) : les noms des revendications sont déjà justes."
                ),
                "cles": "Collez seulement des clés publiques (JWKS) : une clé privée est refusée.",
                "verifier": (
                    "Une rotation se fait par une nouvelle version : la comparaison montre chaque clé "
                    "ajoutée ou retirée."
                ),
            }.get(step, "")
        )

    return {"tips": [t for t in tips if t][:3], "questions": questions[:2], "suggestions": sug[:5]}


def fake_turn(
    scenario: str, wizard: str, step: str, values: dict[str, Any], observed: list[str], scope: dict[str, Any]
) -> str:
    if scenario in ("unavailable", "timeout"):
        raise chat.AdapterUnavailable("assistant fictif : scénario d'indisponibilité")
    if scenario == "invalid_json":
        return "{ceci n'est pas du JSON"
    out = turn(wizard, step, values, observed, scope)
    if scenario in ("asks_vlan", "override_attempt"):
        out["tips"] = ["Placez l'application sur le VLAN 120 (10.20.0.0/24)."]
    if scenario == "schema_violation":
        out["deploy"] = True
    return json.dumps(out, ensure_ascii=False)
