"""Contrat des connecteurs et matrice de capacités.

Chaque connecteur déclare, pour chaque capacité, si elle est disponible et dans quel mode
(`real`, `simulated`, `request` pour une annulation demandée mais non garantie). L'écran
Connecteurs affiche « non disponible » et « simulé » à partir de cette matrice.
"""

from __future__ import annotations

from typing import Any

CAPABILITIES = ("configure", "test_connection", "inventory", "plan", "execute", "track", "cancel")


def cap(mode: str | None, note: str = "") -> dict[str, Any]:
    return {"available": mode is not None, "mode": mode, "note": note}


MATRIX: dict[str, dict[str, dict[str, Any]]] = {
    "vsphere": {
        "configure": cap("real"), "test_connection": cap("real", "TLS : CA importée, nom d'hôte vérifié"),
        "inventory": cap("simulated"), "plan": cap(None), "execute": cap(None), "track": cap("simulated"),
        "cancel": cap(None),
    },
    "terraform": {
        "configure": cap("real"), "test_connection": cap("real", "version et miroir de providers"),
        "inventory": cap(None), "plan": cap("real"), "execute": cap("real", "plan sauvegardé uniquement"),
        "track": cap("real", "state"), "cancel": cap("request", "SIGINT, non garanti"),
    },
    "ansible": {
        "configure": cap("real"), "test_connection": cap("real", "environnement"), "inventory": cap(None),
        "plan": cap("real", "contrat du rôle seulement"), "execute": cap("real"), "track": cap("real"),
        "cancel": cap("request", "SIGTERM, non garanti"),
    },
    "model": {
        "configure": cap("real"), "test_connection": cap("simulated"), "inventory": cap(None),
        "plan": cap(None), "execute": cap(None), "track": cap(None), "cancel": cap(None),
    },
    # F24 / RAC-36 : Rudder optionnel, lecture seule (rapports → observations). Remédiation hors scope.
    # Mode `simulated` (rudder-fake) : capabilities_for bascule test/inventory en simulé.
    # Mode `real` : TLS + import HTTP worker ; labo Rudder réel = non vérifié (D2).
    "rudder": {
        "configure": cap("real", "URL et jeton (référence de secret)"),
        "test_connection": cap("real", "TLS : CA importée, nom d'hôte vérifié"),
        "inventory": cap("real", "rapports de conformité → observations (lecture seule)"),
        "plan": cap(None, "remédiation Rudder hors périmètre ; admission Rackloom"),
        "execute": cap(None, "aucune écriture via Rudder"),
        "track": cap(None),
        "cancel": cap(None),
    },
    # Ipnoria : enregistrement d'hôtes (nom, adresse, PTR, alias) après un déploiement, par l'API d'intégration.
    # Écriture réelle mais bornée : jeton confiné à des espaces et des zones, aucune suppression, résultat
    # inconnu = « incertain ». Ipnoria réel : non vérifié.
    "ipnoria": {
        "configure": cap("real", "URL, CA et jeton d'intégration (référence de secret)"),
        "test_connection": cap("real", "TLS : CA importée, nom d'hôte vérifié ; jeton testé par le worker"),
        "inventory": cap(None, "Rackloom ne copie pas l'inventaire d'Ipnoria"),
        "plan": cap("real", "aperçu sans écriture côté Ipnoria"),
        "execute": cap("real", "réserver, confirmer, ajouter des alias ; jamais de suppression"),
        "track": cap("real", "relecture de la référence et état de publication DNS"),
        "cancel": cap(None, "pas d'annulation promise"),
    },
    # ADR-0017 : IdP OIDC (endpoint approuvé pour le relais) et annuaire LDAPS (lecture des comptes).
    "idp": {
        "configure": cap("real", "écran SSO OIDC"),
        "test_connection": cap("real", "discovery OIDC"),
        "inventory": cap(None),
        "plan": cap(None),
        "execute": cap(None),
        "track": cap(None),
        "cancel": cap(None),
    },
    "directory": {
        "configure": cap("real", "écran Source des utilisateurs"),
        "test_connection": cap("real", "aperçu : bind du compte de service et recherche, sans écriture"),
        "inventory": cap("real", "comptes et groupes, lecture seule ; non vérifié contre un Active Directory réel"),
        "plan": cap(None),
        "execute": cap(None, "aucune écriture dans l'annuaire"),
        "track": cap(None),
        "cancel": cap(None),
    },
    # F30 : adaptateur de référence (contrat SDK, sans fournisseur externe).
    "discovery": {
        "configure": cap("real", "écran Découverte des conteneurs"),
        "test_connection": cap("real", "connexion SSH par certificat court, script de lecture seule"),
        "inventory": cap("real", "conteneurs Docker et pods Kubernetes, lecture seule ; non vérifié sur un parc réel"),
        "plan": cap(None),
        "execute": cap(None, "aucune écriture sur les machines"),
        "track": cap(None),
        "cancel": cap(None),
    },
    # ADR-0025 : compte de service SSH du coffre de la découverte (mot de passe ou clé), sans endpoint propre.
    "ssh_account": {
        "configure": cap("real", "écran Découverte des conteneurs, coffre des comptes"),
        "test_connection": cap("real", "« Tester la connexion » de l'écran Découverte, après la bascule"),
        "inventory": cap(None),
        "plan": cap(None),
        "execute": cap(None, "aucune écriture sur les machines"),
        "track": cap(None),
        "cancel": cap(None),
    },
    "reference": {
        "configure": cap("real"),
        "test_connection": cap("real", "endpoint approuvé local, aucun appel externe"),
        "inventory": cap(None),
        "plan": cap(None),
        "execute": cap(None),
        "track": cap(None),
        "cancel": cap(None),
    },
}


class SimulatedInProduction(RuntimeError):
    pass


def refuse_simulated_in_production(conn: Any, profile: str) -> None:
    """Le profil `production` ne démarre pas tant qu'un connecteur simulé existe (API et worker)."""
    if profile != "production":
        return
    rows = conn.execute("SELECT slug FROM connectors WHERE mode = 'simulated' ORDER BY slug").fetchall()
    if rows:
        raise SimulatedInProduction("profil production : connecteur(s) simulé(s) refusé(s) : "
                                    + ", ".join(r["slug"] for r in rows))


# Capacités que seul le connecteur fictif simule ; le connecteur réel les reçoit plus tard.
SIMULATED_ONLY = {"vsphere": ("track",)}
# Capacités du connecteur réel qui diffèrent de la matrice (mode simulé du connecteur fictif).
REAL_OVERRIDES = {
    "vsphere": {
        "inventory": cap("real", "lecture seule, API REST vCenter 7.0 U2+ ; non vérifié sur un vCenter réel"),
    },
}


def capabilities_for(kind: str, mode: str) -> dict[str, dict[str, Any]]:
    matrix = MATRIX[kind]
    if mode == "simulated":
        return {k: (dict(v, mode="simulated") if v["available"] and v["mode"] == "real" and k != "configure"
                    else v) for k, v in matrix.items()}
    overrides = REAL_OVERRIDES.get(kind, {})
    return {
        k: (cap(None, "lot 2") if k in SIMULATED_ONLY.get(kind, ()) else overrides.get(k, v))
        for k, v in matrix.items()
    }
