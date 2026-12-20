"""T05 : disponibilité de l'appliance, en six niveaux distincts.

« Installée » ne veut pas dire « prête » : une appliance sans projet ne peut recevoir aucune demande,
et une appliance sans vCenter réel ne crée rien de réel. Chaque niveau dit son état, ce qui manque,
qui peut agir et, seulement si un écran existe, où agir. Une action absente reste absente : on
n'invente pas de lien vers un écran qui n'existe pas.

`assess` est une fonction pure (testée sans base) ; `gather` lit les faits sans rien écrire.
Seuls des comptes et des drapeaux sortent d'ici : aucun nom ni contenu de projet, puisque
l'administrateur de plateforme ne lit pas le contenu d'un projet sans rôle sur celui-ci (D7).
"""

from __future__ import annotations

from typing import Any

from ..db import Conn

ADMIN = "Administrateur de plateforme"

# T11 : l'administrateur de plateforme crée un projet depuis Configuration › Projets.
CREATE_PROJECT: dict[str, str] | None = {"label": "Créer un projet", "to": "/admin/projets"}
CREATE_PROJECT_UNAVAILABLE = (
    "La création d’un projet depuis l’interface n’est pas encore disponible dans cette version."
)

# Limites connues, vraies quelle que soit la configuration de cette version (audit v0.24.0, A-20, A-80, A-81).
# Elles ne disparaissent qu'avec la capacité réelle correspondante, jamais par un réglage.
KNOWN_LIMITS: list[dict[str, str]] = [
    {
        "id": "vm_creation",
        "label": "Création de machines virtuelles",
        "state": "unavailable",
        "detail": "Aucune machine virtuelle réelle n’est créée : le seul modèle de création du catalogue produit "
        "des ressources de labo locales et jetables. vCenter est lu (inventaire), jamais écrit.",
    },
    {
        "id": "simulated_executions",
        "label": "Exécutions sur le parc",
        "state": "simulated",
        "detail": "La livraison d’application, la pose des accès Linux, les correctifs, le redémarrage, la "
        "restauration et le retrait sont simulés : rien n’est modifié sur les machines.",
    },
]


def gather(conn: Conn, *, status: dict[str, Any]) -> dict[str, Any]:
    """Faits nécessaires à `assess`. `status` est le résumé déjà calculé par /platform/status."""
    projects = conn.execute("SELECT count(*) AS n FROM projects WHERE closed_at IS NULL").fetchone()
    ready = conn.execute(
        """
        SELECT
          count(DISTINCT p.id) FILTER (WHERE e.id IS NOT NULL) AS with_environment,
          count(DISTINCT p.id) FILTER (WHERE g.id IS NOT NULL) AS with_service,
          count(DISTINCT p.id) FILTER (WHERE b.id IS NOT NULL) AS with_operator,
          count(DISTINCT p.id) FILTER (WHERE g.id IS NOT NULL AND b.id IS NOT NULL) AS ready
        FROM projects p
        LEFT JOIN environments e ON e.project_id = p.id
        LEFT JOIN resource_grants g
          ON g.environment_id = e.id AND g.kind = 'service_template' AND g.revoked_at IS NULL
         AND EXISTS (SELECT 1 FROM template_versions t WHERE t.slug = g.stable_id AND t.status = 'published')
        LEFT JOIN role_bindings b
          ON b.project_id = p.id AND b.role = 'operator' AND b.revoked_at IS NULL
         AND (b.environment_id IS NULL OR b.environment_id = e.id)
        WHERE p.closed_at IS NULL
        """
    ).fetchone()
    return {
        "version": status.get("version"),
        "profile": status.get("profile"),
        "vcenter": status.get("vcenter") or {},
        "inventory": status.get("inventory") or {},
        "assistant": status.get("assistant") or {},
        "identity": status.get("identity") or {},
        "projects": int(projects["n"]) if projects else 0,
        "projects_with_environment": int(ready["with_environment"]) if ready else 0,
        "projects_with_service": int(ready["with_service"]) if ready else 0,
        "projects_with_operator": int(ready["with_operator"]) if ready else 0,
        "projects_ready": int(ready["ready"]) if ready else 0,
    }


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def assess(f: dict[str, Any]) -> dict[str, Any]:
    vc = f["vcenter"]
    inv = f["inventory"]
    assistant = f["assistant"]
    simulated = (vc.get("mode") or inv.get("connector_mode")) == "simulated"
    vc_ok = bool(vc.get("configured") and vc.get("credentials") and vc.get("last_test") == "ok") and not simulated

    levels: list[dict[str, Any]] = []
    levels.append({
        "id": "installed",
        "label": "Appliance installée",
        "state": "ok",
        "detail": f"Version {f.get('version') or 'inconnue'} en service. L’installation seule ne permet "
        "de déposer aucune demande.",
        "actor": None,
        "action": None,
    })

    if vc_ok:
        integ_detail, integ_state = "vCenter répond avec le compte de service enregistré.", "ok"
    elif simulated:
        integ_detail, integ_state = "Le connecteur vCenter est simulé : aucune donnée réelle n’est lue.", "simulated"
    elif vc.get("last_test") == "failed":
        integ_detail, integ_state = "Le dernier test de connexion à vCenter a échoué.", "todo"
    else:
        integ_detail, integ_state = "vCenter n’est pas encore configuré et testé.", "todo"
    if assistant.get("adapter") == "fake":
        integ_detail += " L’assistant actif est l’assistant fictif de démonstration."
    levels.append({
        "id": "integrations",
        "label": "Intégrations configurées",
        "state": integ_state,
        "detail": integ_detail,
        "actor": ADMIN,
        "action": None if integ_state == "ok" else {"label": "Configurer vCenter", "to": "/admin/vcenter"},
    })

    n = f["projects"]
    levels.append({
        "id": "project",
        "label": "Projet créé",
        "state": "ok" if n else "todo",
        "detail": (
            f"{_plural(n, 'projet existe', 'projets existent')} sur l’appliance."
            if n
            else "Aucun projet n’existe. Toute demande se dépose dans un projet : sans projet, personne ne peut "
            "demander, approuver ni suivre un service."
        ),
        "actor": ADMIN,
        "action": None if n else CREATE_PROJECT,
        "unavailable": None if n or CREATE_PROJECT else CREATE_PROJECT_UNAVAILABLE,
    })

    ready = f["projects_ready"]
    if ready:
        ready_detail = f"{_plural(ready, 'projet peut', 'projets peuvent')} recevoir une demande."
    elif not n:
        ready_detail = "Dépend d’un premier projet."
    else:
        missing = []
        if not f["projects_with_environment"]:
            missing.append("un environnement")
        if not f["projects_with_service"]:
            missing.append("un service publié autorisé dans un environnement")
        if not f["projects_with_operator"]:
            missing.append("un opérateur")
        ready_detail = (
            "Aucun projet ne réunit encore un environnement, un service publié autorisé et un opérateur"
            + (f" (manque : {', '.join(missing)})." if missing else ".")
        )
    levels.append({
        "id": "project_ready",
        "label": "Projet prêt à recevoir une demande",
        "state": "ok" if ready else "todo",
        "detail": ready_detail,
        "actor": ADMIN,
        "action": (
            {"label": "Attribuer un rôle d’opérateur", "to": "/admin/utilisateurs"}
            if n and not ready and not f["projects_with_operator"]
            else None
        ),
    })

    if not inv.get("observed_at"):
        res_state, res_detail = "todo", "Aucun inventaire collecté : aucune ressource n’est connue."
    elif simulated or inv.get("connector_mode") == "simulated":
        res_state = "simulated"
        res_detail = "L’inventaire vient d’un connecteur simulé : ces ressources n’existent pas."
    elif inv.get("stale"):
        res_state = "stale"
        res_detail = "La dernière collecte est ancienne : lecture périmée, relancez la collecte."
    else:
        res_state, res_detail = "ok", "Inventaire vCenter réel collecté récemment."
    levels.append({
        "id": "real_resources",
        "label": "Ressources réelles disponibles",
        "state": res_state,
        "detail": res_detail,
        "actor": ADMIN,
        "action": None if res_state == "ok" else {
            "label": "Collecter l’inventaire" if inv.get("observed_at") and not simulated else "Configurer vCenter",
            "to": "/admin/vcenter#inventaire" if inv.get("observed_at") and not simulated else "/admin/vcenter",
        },
    })

    limits = [dict(item) for item in KNOWN_LIMITS]
    if simulated:
        limits.append({"id": "vcenter_simulated", "label": "Inventaire vCenter", "state": "simulated",
                       "detail": "Connecteur vCenter simulé : machines, réseaux et capacités affichés sont fictifs."})
    if assistant.get("adapter") == "fake":
        limits.append({"id": "assistant_fake", "label": "Assistant", "state": "simulated",
                       "detail": "Assistant fictif de démonstration : ses réponses ne viennent d’aucun modèle."})
    levels.append({
        "id": "limits",
        "label": "Capacités simulées ou non vérifiées",
        "state": "limited",
        "detail": f"{_plural(len(limits), 'limite connue', 'limites connues')} dans cette version.",
        "actor": None,
        "action": None,
        "items": limits,
    })

    blocking = [lv for lv in levels[:5] if lv["state"] != "ok"]
    can_receive = not any(lv["id"] in {"project", "project_ready"} for lv in blocking)
    if not n:
        headline = "Aucun projet : l’appliance ne peut encore recevoir aucune demande."
    elif not can_receive:
        headline = "Aucun projet n’est encore prêt à recevoir une demande."
    elif blocking:
        headline = (
            "Un projet peut recevoir une demande, mais l’appliance ne lit encore aucune ressource réelle à jour."
        )
    else:
        headline = (
            "Un projet peut recevoir une demande. Aucune machine virtuelle réelle n’est créée dans cette version."
        )
    return {
        "can_receive_requests": can_receive,
        "real": not blocking,
        "headline": headline,
        "levels": levels,
    }


def public_view(f: dict[str, Any]) -> dict[str, Any]:
    """Ce qu'un utilisateur sans rôle d'administration peut savoir : un projet existe-t-il, et qui agit."""
    return {
        "projects_exist": f["projects"] > 0,
        "who_creates_projects": ADMIN,
        "create_project": CREATE_PROJECT,
        "create_project_unavailable": None if CREATE_PROJECT else CREATE_PROJECT_UNAVAILABLE,
        "known_limits": [dict(item) for item in KNOWN_LIMITS],
    }


def projects_count(conn: Conn) -> int:
    row = conn.execute("SELECT count(*) AS n FROM projects WHERE closed_at IS NULL").fetchone()
    return int(row["n"]) if row else 0
