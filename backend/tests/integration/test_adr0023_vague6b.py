"""ADR-0023, vague 6b : rotation guidée des secrets.

Niveau de preuve : testé localement (PostgreSQL éphémère). Livraisons d'applications et poses d'accès :
SIMULÉES (comme leurs vagues d'origine). Aucun fournisseur réel n'est appelé.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
import yaml
from test_adr0022_access import DECL, _apply, _publish_access
from test_adr0022_access import _approve as _approve_access
from test_adr0022_apps import APP, _approve, _fiche, _plant_host, _publish, _release
from test_adr0023_vague6a import HOOK, _as_worker, _channel, _from_now

from rackloom import clock, rotation, secrets
from rackloom.channels import send
from rackloom.ids import uuid7
from rackloom.intake import suites

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[3]
NEW_HOOK = "https://relais.example.invalid/webhook/zyxwvutsrqponmlk"


def _item(view, key):
    return next(i for i in view["items"] if i["key"] == key)


# --- État et âge maximal ------------------------------------------------------------------------------


def test_etat_selon_l_age_maximal():
    now = clock.now()
    assert rotation.state(None, 90, now)["status"] == "missing"
    assert rotation.state(now - timedelta(days=10), 90, now)["status"] == "ok"
    soon = rotation.state(now - timedelta(days=80), 90, now)
    assert soon["status"] == "soon" and soon["badge"] == "warn" and "10 j" in soon["label"]
    late = rotation.state(now - timedelta(days=91), 90, now)
    assert late["status"] == "overdue" and late["label"] == "à renouveler" and late["age_days"] == 91


def test_age_maximal_plateforme_et_projet(api, conn, demo):
    admin, alice = api("admin"), api("alice")
    assert admin.get(f"{API}/admin/secrets").json()["policy"]["max_age_days"] == 90
    assert admin.put(f"{API}/admin/secrets/policy", json={"max_age_days": 45, "reason": "Trimestre"}
                     ).status_code == 422
    assert alice.put(f"{API}/admin/secrets/policy", json={"max_age_days": 60, "reason": "x"}).status_code == 403
    r = admin.put(f"{API}/admin/secrets/policy", json={"max_age_days": 60, "reason": "Exigence de l'audit"})
    assert r.status_code == 200 and r.json()["max_age_days"] == 60, r.text
    # Le projet hérite de la plateforme tant qu'il n'a pas son propre âge.
    view = alice.get(f"{API}/projects/vitrine/secrets").json()
    assert view["policy"]["max_age_days"] == 60 and view["policy"]["inherited"] is True
    assert alice.put(f"{API}/projects/vitrine/secrets/policy",
                     json={"max_age_days": 30, "reason": "x"}).status_code == 403
    # Administrateur de plateforme sans rôle dans le projet : le projet n'existe pas pour lui (D7).
    assert admin.put(f"{API}/projects/vitrine/secrets/policy",
                     json={"max_age_days": 30, "reason": "x"}).status_code == 404
    conn.execute("INSERT INTO role_bindings (id, user_id, role, project_id) VALUES (%s, %s, 'project_admin', %s)",
                 (uuid7(), demo.user("alice")["id"], demo.project("vitrine")["id"]))
    conn.commit()
    assert alice.put(f"{API}/projects/vitrine/secrets/policy",
                     json={"max_age_days": 30, "reason": "Données sensibles"}).status_code == 200
    assert alice.get(f"{API}/projects/vitrine/secrets").json()["policy"]["max_age_days"] == 30
    assert api("chloe").get(f"{API}/projects/vitrine/secrets").status_code == 404
    assert conn.execute("SELECT count(*) AS n FROM audit_log WHERE action = 'secret.policy'").fetchone()["n"] == 2


# --- Identifiant de connecteur : canal Teams ----------------------------------------------------------


def test_canal_renouvele_retour_puis_retrait(api, conn, worker_env):
    admin = api("admin")
    ch = _channel(admin, "teams", "Astreinte")
    assert admin.put(f"{API}/admin/notification-channels/{ch['id']}/secret", json={"value": HOOK}).status_code == 200
    view = admin.get(f"{API}/admin/secrets").json()
    item = next(i for i in view["items"] if i["title"] == "Astreinte")
    assert item["domain"] == "Microsoft Teams" and item["secret_label"] == "Adresse du webhook"
    assert item["state"]["status"] == "ok" and item["simulated"] is True and item["rotation"] is None
    assert item["verify"]["channel_id"] == ch["id"]
    assert HOOK not in json.dumps(view) and "secret://" not in json.dumps(view)
    assert api("david").get(f"{API}/admin/secrets").json()["can_edit"] is False
    assert api("alice").get(f"{API}/admin/secrets").status_code == 403

    body = {"connector_id": item["connector_id"], "secret_name": "webhook_url"}
    bad = admin.post(f"{API}/admin/secrets/rotations", json={**body, "value": "http://relais.example.invalid/x"})
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_secret"
    assert admin.post(f"{API}/admin/secrets/rotations", json={**body, "value": NEW_HOOK, "ref": "x"}
                      ).json()["code"] == "locked_field"
    assert api("david").post(f"{API}/admin/secrets/rotations", json={**body, "value": NEW_HOOK}).status_code == 403
    r = admin.post(f"{API}/admin/secrets/rotations", json={**body, "value": NEW_HOOK})
    assert r.status_code == 200, r.text
    rot = r.json()
    assert rot["status"] == "proposed" and rot["test_result"]["status"] == "deferred"
    assert NEW_HOOK not in json.dumps(rot)
    # Pendant le renouvellement, la saisie directe est refusée.
    direct = admin.put(f"{API}/admin/notification-channels/{ch['id']}/secret", json={"value": NEW_HOOK})
    assert direct.status_code == 409 and direct.json()["code"] == "rotation_in_progress"

    def connector():
        return conn.execute("SELECT c.secret_refs, e.host FROM connectors c JOIN approved_endpoints e "
                            "ON e.connector_id = c.id WHERE c.id = %s", (item["connector_id"],)).fetchone()

    old_ref = connector()["secret_refs"]["webhook_url"]
    cut = admin.post(f"{API}/admin/secrets/rotations/{rot['id']}/cutover")
    assert cut.status_code == 200 and cut.json()["status"] == "cutover", cut.text
    assert connector()["secret_refs"]["webhook_url"] == rot["candidate_ref"]
    assert connector()["host"] == "relais.example.invalid"
    assert next(i for i in admin.get(f"{API}/admin/secrets").json()["items"]
                if i["title"] == "Astreinte")["rotation"]["status"] == "cutover"

    # La vérification échoue : retour à l'ancienne valeur, la candidate est effacée.
    back = admin.post(f"{API}/admin/secrets/rotations/{rot['id']}/revert")
    assert back.status_code == 200 and back.json()["status"] == "reverted", back.text
    assert connector()["secret_refs"]["webhook_url"] == old_ref and connector()["host"] == "hooks.example.invalid"
    assert not secrets.exists(conn, rot["candidate_ref"])
    with pytest.raises(KeyError):
        secrets.reveal(conn, rot["candidate_ref"])
    assert admin.post(f"{API}/admin/secrets/rotations/{rot['id']}/revert").status_code == 409

    # Nouvel essai, bascule puis retrait : l'ancienne valeur est effacée, la trace reste.
    rot2 = admin.post(f"{API}/admin/secrets/rotations", json={**body, "value": NEW_HOOK}).json()
    assert admin.post(f"{API}/admin/secrets/rotations/{rot2['id']}/retire").status_code == 409
    assert admin.post(f"{API}/admin/secrets/rotations/{rot2['id']}/cutover").status_code == 200
    test = admin.post(f"{API}/admin/notification-channels/{ch['id']}/test")
    assert test.status_code == 200, test.text
    out = admin.post(f"{API}/admin/secrets/rotations/{rot2['id']}/retire")
    assert out.status_code == 200 and out.json()["status"] == "retired", out.text
    assert not secrets.exists(conn, old_ref)
    assert conn.execute("SELECT key_id FROM secrets WHERE ref = %s", (old_ref,)).fetchone()["key_id"] == "retired"
    assert conn.execute("SELECT 1 FROM secret_retirements WHERE ref = %s", (old_ref,)).fetchone()
    assert secrets.reveal(conn, rot2["candidate_ref"]) == NEW_HOOK.encode()
    actions = [r["action"] for r in conn.execute(
        "SELECT action FROM audit_log WHERE action LIKE 'connector.credential.%' ORDER BY id").fetchall()]
    assert actions == ["connector.credential.propose", "connector.credential.validate",
                       "connector.credential.cutover", "connector.credential.revert",
                       "connector.credential.propose", "connector.credential.validate",
                       "connector.credential.cutover", "connector.credential.retire"]
    assert NEW_HOOK not in json.dumps([dict(r) for r in conn.execute("SELECT targets FROM audit_log").fetchall()],
                                      default=str)


# --- Secret d'application : versions par environnement -----------------------------------------------


def test_secret_d_application_livre_par_demande_puis_retire(api, conn, demo, worker):
    alice = api("alice")
    _plant_host(conn, demo)
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    assert alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD",
                     json={"value": "valeur-d-origine"}).status_code == 200
    _preview, release = _release(alice)
    _approve(api, worker, release["change_id"])
    key = "app:portail:DB_PASSWORD"
    item = _item(alice.get(f"{API}/projects/vitrine/secrets").json(), key)
    assert item["current"] == "valeur d'origine" and item["state"]["status"] == "ok"
    assert [(p["label"], p["status"]) for p in item["places"]] == [("dev", "à jour")]

    body = {"kind": "app", "owner": "portail", "name": "DB_PASSWORD"}
    # L'auditeur lit sans renouveler ; hors périmètre, le projet n'existe pas.
    assert api("david").get(f"{API}/projects/vitrine/secrets").json()["can_edit"] is False
    assert api("david").post(f"{API}/projects/vitrine/secrets/rotate",
                             json={**body, "value": "x", "reason": "x"}).status_code == 403
    assert api("chloe").post(f"{API}/projects/vitrine/secrets/rotate",
                             json={**body, "value": "x", "reason": "x"}).status_code == 404
    assert alice.post(f"{API}/projects/vitrine/secrets/rotate",
                      json={**body, "value": "nouvelle", "reason": "Échéance", "environment": "dev"}
                      ).json()["code"] == "locked_field"
    r = alice.post(f"{API}/projects/vitrine/secrets/rotate",
                   json={**body, "value": "nouvelle-valeur", "reason": "Échéance trimestrielle"})
    assert r.status_code == 200, r.text
    item = r.json()
    assert item["current"] == "version 1" and item["stale"] == 1
    assert item["places"][0]["status"] == "ancienne valeur en service"
    assert item["places"][0]["in_service"] == "valeur d'origine"
    assert item["old_versions"] == [{"version": "initial", "label": "valeur d'origine", "created_at": None,
                                     "retirable": False}]
    # Ce qui tourne n'a pas changé ; l'ancienne valeur est encore lisible par le worker.
    legacy = "secret://projects/vitrine/apps/portail/db_password"
    assert secrets.reveal(conn, legacy) == b"valeur-d-origine"
    refused = alice.post(f"{API}/projects/vitrine/secrets/retire", json={**body, "version": "initial"})
    assert refused.status_code == 409 and refused.json()["code"] == "in_use"

    out = alice.post(f"{API}/projects/vitrine/secrets/roll-out", json={**body, "reason": "Livrer le nouveau secret"})
    assert out.status_code == 200, out.text
    out = out.json()
    assert len(out["opened"]) == 1 and out["blocked"] == []
    assert out["item"]["places"][0]["status"] == "livraison en attente d'approbation"
    change_id = out["opened"][0]["change"]["id"]
    pending = conn.execute("SELECT * FROM app_releases WHERE change_id = %s", (change_id,)).fetchone()
    version_id = conn.execute("SELECT id FROM project_secret_versions").fetchone()["id"]
    assert pending["secret_versions"] == {"DB_PASSWORD": str(version_id)}
    # La version emportée entre dans l'empreinte approuvée.
    assert pending["rendered"]["secret_versions"] == {"DB_PASSWORD": str(version_id)}
    running = conn.execute("SELECT rendered_digest FROM app_releases WHERE change_id = %s",
                           (release["change_id"],)).fetchone()
    assert pending["rendered_digest"] != running["rendered_digest"]
    again = alice.post(f"{API}/projects/vitrine/secrets/roll-out", json={**body, "reason": "Encore"}).json()
    assert again["opened"] == [] and again["skipped"][0]["change"]["id"] == change_id

    _approve(api, worker, change_id)
    item = _item(alice.get(f"{API}/projects/vitrine/secrets").json(), key)
    assert item["places"][0]["status"] == "à jour" and item["stale"] == 0
    assert item["old_versions"][0]["retirable"] is True
    done = alice.post(f"{API}/projects/vitrine/secrets/retire", json={**body, "version": "initial"})
    assert done.status_code == 200 and done.json()["old_versions"] == [], done.text
    assert not secrets.exists(conn, legacy)
    with pytest.raises(KeyError):
        secrets.reveal(conn, legacy)
    # Remplacer depuis la fiche crée aussi une version : jamais d'écrasement de ce qui tourne.
    assert alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD",
                     json={"value": "troisieme"}).json()["replaced"] is True
    assert conn.execute("SELECT count(*) AS n FROM project_secret_versions").fetchone()["n"] == 2
    item = _item(alice.get(f"{API}/projects/vitrine/secrets").json(), key)
    assert item["current"] == "version 2" and item["places"][0]["status"] == "ancienne valeur en service"
    assert "valeur" not in json.dumps(alice.get(f"{API}/projects/vitrine/secrets").json()).replace(
        "ancienne valeur", "").replace("valeur d'origine", "")


def test_identifiant_de_compte_de_service(api, conn, demo, worker):
    host = _plant_host(conn, demo, template="ubuntu-web")
    alice = api("alice")
    assert _publish_access(alice, DECL, 0).status_code == 200
    assert alice.put(f"{API}/projects/vitrine/linux-access/credentials/sauvegarde",
                     json={"value": "jeton-1"}).status_code == 200
    _preview, applied = _apply(alice)
    _approve_access(api, worker, applied["change_id"])
    key = "service_account:sauvegarde:credential"
    item = _item(alice.get(f"{API}/projects/vitrine/secrets").json(), key)
    assert item["places"][0]["host_deployment_id"] == str(host) and item["places"][0]["status"] == "à jour"
    body = {"kind": "service_account", "owner": "sauvegarde", "name": "credential"}
    assert alice.post(f"{API}/projects/vitrine/secrets/rotate",
                      json={**body, "value": "jeton-2", "reason": "Départ d'un prestataire"}).status_code == 200
    out = alice.post(f"{API}/projects/vitrine/secrets/roll-out", json={**body, "reason": "Nouveau jeton"}).json()
    assert len(out["opened"]) == 1, out
    row = conn.execute("SELECT * FROM access_applies WHERE change_id = %s",
                       (out["opened"][0]["change"]["id"],)).fetchone()
    assert set(row["secret_versions"]) == {"sauvegarde"} and row["rendered"]["credential_versions"]


# --- Rappels -----------------------------------------------------------------------------------------


def test_rappels_sous_le_role_du_worker(api, conn, demo, worker, worker_env):
    alice, admin = api("alice"), api("admin")
    _plant_host(conn, demo)
    _fiche(alice)
    assert _publish(alice, APP, 0).status_code == 200
    alice.put(f"{API}/projects/vitrine/apps/portail/secrets/DB_PASSWORD", json={"value": "ancien"})
    ch = _channel(admin, "teams", "Sécurité")
    admin.put(f"{API}/admin/notification-channels/{ch['id']}/secret", json={"value": HOOK})
    assert alice.post(f"{API}/projects/vitrine/notifications/routes",
                      json={"channel": ch["slug"], "categories": ["secrets"]}).status_code == 200
    conn.execute("UPDATE secrets SET created_at = now() - interval '100 days'")
    _from_now(conn)
    with _as_worker(conn):
        out = rotation.sweep(conn)
        assert out["notified"] >= 2
        assert rotation.sweep(conn)["notified"] == out["notified"]  # dédoublonné : aucune ligne de plus
    notes = conn.execute("SELECT n.href, n.kind, u.email FROM notifications n JOIN users u ON u.id = n.user_id "
                         "WHERE n.kind = 'secret_rotation'").fetchall()
    by_user = {(n["email"].split("@")[0], n["href"]) for n in notes}
    assert ("alice", "/projets/vitrine/secrets") in by_user and ("admin", "/admin/secrets") in by_user
    assert conn.execute("SELECT count(*) AS n FROM notifications WHERE kind = 'secret_rotation'"
                        ).fetchone()["n"] == len(notes)
    # Opératrice, référent et administrateur ; jamais l'identité de service de la CI ni le projet voisin.
    assert {n["email"].split("@")[0] for n in notes} == {"alice", "bruno", "admin"}
    with _as_worker(conn):
        send.fan_out(conn)
    d = conn.execute("SELECT category, payload FROM channel_deliveries").fetchone()
    assert d["category"] == "secrets" and d["payload"]["title"].startswith("Secret à renouveler")
    assert d["payload"]["href"] == "/projets/vitrine/secrets"
    assert "ancien" not in json.dumps([dict(r) for r in conn.execute("SELECT payload FROM channel_deliveries")],
                                      default=str)


# --- Accompagnement -----------------------------------------------------------------------------------


def test_suite_1_8_0_et_accompagnement(api):
    raw = yaml.safe_load((ROOT / "catalog/prompts/accompagnement-etapes/1.8.0/suite.yaml").read_text())
    ids = {s["id"] for s in suites.check(raw, strict=False)["body"]["steps"]}
    assert {"secrets/choisir", "secrets/bascule", "secrets_projet/livraison", "secrets_projet/retrait"} <= ids
    r = api("alice").post(f"{API}/coach/assist", json={"wizard": "secrets_projet", "step": "livraison",
                                                        "project": "vitrine", "observed": ["stale_in_service"],
                                                        "values": {}})
    assert r.status_code == 200, r.text
    text = json.dumps(r.json())
    assert "demande ordinaire" in text and "Pourquoi ce renouvellement" in text
    assert api("admin").post(f"{API}/coach/assist", json={"wizard": "secrets", "step": "bascule"}
                             ).status_code == 200
