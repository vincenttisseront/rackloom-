"""Parcours « Déployer une application » : lecture de la phrase, sans rien inventer (fonction pure).

Niveau de preuve : testé localement.
"""

from __future__ import annotations

from rackloom.express import reading


def _catalog(hosts=None, second_project=False):
    finance = {
        "slug": "finance",
        "name": "Finance",
        "code": "fin",
        "closed": False,
        "environments": [
            {"slug": "dev", "name": "Développement", "kind": "dev", "is_production": False},
            {"slug": "staging", "name": "Préproduction", "kind": "staging", "is_production": False},
            {"slug": "prod", "name": "Production", "kind": "prod", "is_production": True},
        ],
        "apps": [
            {
                "slug": "facturation",
                "title": "Facturation",
                "versions": [3, 2, 1],
                "deployed": {"staging": 2},
                "hosting": {"staging": "h1"},
            },
            {"slug": "paie", "title": "Paie", "versions": [1], "deployed": {}, "hosting": {}},
        ],
        "hosts": {
            "dev": [],
            "staging": hosts
            if hosts is not None
            else [{"id": "h1", "label": "fin-staging-ctr-01", "names": ["fin-staging-ctr-01"]}],
            "prod": [],
        },
        "repos": [{"full_name": "acme/facturation", "name": "facturation", "app": "facturation", "environment": "dev"}],
    }
    projects = [finance]
    if second_project:
        projects.append({**finance, "slug": "rh", "name": "Ressources humaines", "code": "rh", "apps": []})
    return {"projects": projects, "requester": "Alice Martin"}


def _f(result, fid):
    return next(f for f in result["fields"] if f["id"] == fid)


SENTENCE = (
    "Déploie la nouvelle version de mon application de facturation sur la VM de staging "
    "déjà utilisée par l'équipe Finance."
)


def test_phrase_exemple_reformulee_avec_les_origines():
    r = reading.read(SENTENCE, _catalog())
    assert _f(r, "project")["origin"] == reading.EXPLICIT
    assert _f(r, "application")["value"] == "facturation" and _f(r, "application")["origin"] == reading.EXPLICIT
    assert _f(r, "environment")["value"] == "staging" and _f(r, "environment")["origin"] == reading.EXPLICIT
    # La VM n'est pas citée par son nom : c'est celle où l'application est en service, connue par Rackloom.
    assert _f(r, "host")["value"] == "h1" and _f(r, "host")["origin"] == reading.KNOWN
    # « La nouvelle version » : la dernière publiée est proposée, jamais appliquée sans confirmation.
    version = _f(r, "version")
    assert version["origin"] == reading.PROPOSED and version["value"] == 3
    assert "version" not in r["effective"]
    assert any(q["field"] == "version" and q["proposed"] == 3 for q in r["questions"])
    assert _f(r, "source")["value"] == "acme/facturation" and _f(r, "source")["origin"] == reading.KNOWN
    assert _f(r, "requester")["value"] == "Alice Martin" and _f(r, "requester")["origin"] == reading.KNOWN
    assert _f(r, "moment")["origin"] == reading.PROPOSED and "moment" not in r["effective"]
    assert not r["warnings"] and not r["machine_creation"]
    assert r["summary"].startswith("Déployer Facturation dans une version à préciser sur la VM existante")


def test_un_choix_l_emporte_et_ne_devient_jamais_fourni():
    r = reading.read(SENTENCE, _catalog(), {"version": 3, "moment": "asap"})
    assert _f(r, "version")["origin"] == reading.CHOSEN and r["effective"]["version"] == 3
    assert _f(r, "moment")["origin"] == reading.CHOSEN
    # Un choix hors des versions publiées est ignoré : rien n'est inventé.
    r = reading.read(SENTENCE, _catalog(), {"version": 9})
    assert "version" not in r["effective"]


def test_cible_ambigue_choisie_par_la_personne():
    hosts = [
        {"id": "h1", "label": "fin-staging-ctr-01", "names": ["fin-staging-ctr-01"]},
        {"id": "h2", "label": "fin-staging-ctr-02", "names": ["fin-staging-ctr-02"]},
    ]
    cat = _catalog(hosts)
    cat["projects"][0]["apps"][0]["hosting"] = {}
    cat["projects"][0]["apps"][0]["deployed"] = {}
    r = reading.read("Déploie facturation en staging", cat)
    assert _f(r, "host")["origin"] == reading.MISSING and "host" not in r["effective"]
    q = next(q for q in r["questions"] if q["field"] == "host")
    assert {c["value"] for c in q["choices"]} == {"h1", "h2"} and q["proposed"] is None
    # La VM nommée dans la phrase est retenue.
    r = reading.read("Déploie facturation en staging sur fin-staging-ctr-02", cat)
    assert r["effective"]["host"] == "h2" and _f(r, "host")["origin"] == reading.EXPLICIT


def test_rien_n_est_invente_version_inconnue_adresse_secret():
    r = reading.read("Déploie facturation version 1.4.2 en staging sur 10.0.0.12 mot de passe: hunter2", _catalog())
    assert "version" not in r["effective"]
    assert any(i["code"] == "version_unknown" for i in r["incoherences"])
    codes = {w["code"] for w in r["warnings"]}
    assert codes == {"secret_in_text", "technical_value_ignored"} and r["has_secret"]
    # Aucune valeur saisie n'est renvoyée dans un avertissement.
    assert not any("10.0.0.12" in w["message"] or "hunter2" in w["message"] for w in r["warnings"])
    r = reading.read("Déploie facturation version 7 en staging", _catalog())
    assert "version" not in r["effective"] and any(i["code"] == "version_unknown" for i in r["incoherences"])


def test_creation_de_vm_signalee_et_production_jamais_par_defaut():
    r = reading.read("Crée une nouvelle VM pour la facturation", _catalog())
    assert r["machine_creation"]
    # Aucun environnement cité : la production n'est jamais proposée.
    q = next(q for q in r["questions"] if q["field"] == "environment")
    assert q["proposed"] != "prod"
    r = reading.read("Déploie facturation en production", _catalog(), {"environment": "staging"})
    assert any(i["code"] == "production_mentioned" for i in r["incoherences"])


def test_plusieurs_projets_et_aucune_vm():
    r = reading.read("Déploie la paie en dev", _catalog(second_project=True))
    # La paie n'existe que dans Finance : projet connu par déduction.
    assert _f(r, "project")["origin"] == reading.KNOWN
    assert _f(r, "host")["origin"] == reading.MISSING and "ne crée pas de VM" in _f(r, "host")["note"]
    r = reading.read("Déploie une application", _catalog(second_project=True))
    assert _f(r, "project")["origin"] == reading.MISSING
    assert {c["value"] for c in next(q for q in r["questions"] if q["field"] == "project")["choices"]} == {
        "finance",
        "rh",
    }


def test_moment_ecrit_mais_non_interprete():
    r = reading.read("Déploie facturation en staging demain soir", _catalog())
    m = _f(r, "moment")
    assert m["origin"] == reading.MISSING and "demain" in m["note"]
    r = reading.read("Déploie facturation en staging dès que possible", _catalog())
    assert _f(r, "moment")["origin"] == reading.EXPLICIT and r["effective"]["moment"] == "asap"
