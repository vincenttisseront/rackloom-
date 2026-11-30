"""ADR-0012 : mise à jour de l'appliance, côté API.

L'API dépose des demandes à schéma fermé et lit l'état publié par l'hôte ; elle ne
parle ni au moteur de conteneurs ni à l'hôte. Hôte simulé par un dossier temporaire.
Niveau : testé localement.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

API = "/api/v1/admin/appliance-update"


@pytest.fixture
def update_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    base = tmp_path / "update"
    for d in ("requests", "incoming", "status"):
        (base / d).mkdir(parents=True)
    monkeypatch.setenv("RACKLOOM_UPDATE_DIR", str(base))
    from rackloom.config import get_settings

    get_settings.cache_clear()
    return base


def publish_state(base: Path, **state) -> None:
    (base / "status" / "state.json").write_text(json.dumps({"schema": 1, **state}))


def requests_of(base: Path) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((base / "requests").glob("*.json"))]


def test_sans_service_hote_non_disponible(api, monkeypatch):
    monkeypatch.delenv("RACKLOOM_UPDATE_DIR", raising=False)
    admin = api("admin")
    r = admin.get(API)
    assert r.status_code == 200
    assert r.json()["available_feature"] is False
    r = admin.post(f"{API}/requests", json={"action": "check"})
    assert r.status_code == 409
    assert r.json()["code"] == "update_unavailable"


def test_reserve_a_l_administrateur(api, update_dir):
    alice = api("alice")
    assert alice.get(API).status_code == 403
    assert alice.post(f"{API}/requests", json={"action": "check"}).status_code == 403
    assert requests_of(update_dir) == []


def test_csrf_exige(api, update_dir):
    admin = api("admin")
    admin.headers.pop("X-CSRF-Token")
    assert admin.post(f"{API}/requests", json={"action": "check"}).status_code == 403
    assert requests_of(update_dir) == []


def test_etat_publie_par_l_hote(api, update_dir):
    publish_state(
        update_dir,
        current_version="0.3.0",
        available={"version": "0.4.0", "min_from_version": "0.3.0", "newer": True, "compatible": True,
                   "notes": "<script>x</script>", "url": "https://evil.example/x"},
        downloaded=["0.4.0", "../../x"],
        operation={"state": "pwned", "log": ["a" * 900, 3]},
    )
    body = api("admin").get(API).json()
    assert body["current_version"] == "0.3.0"
    assert body["available"]["version"] == "0.4.0"
    assert body["available"]["url"] is None
    assert body["downloaded"] == ["0.4.0"]
    assert body["operation"]["state"] == "failed"
    assert body["operation"]["log"] == ["a" * 500]


def test_verifier_depose_une_demande_auditee(api, conn, update_dir):
    publish_state(update_dir, current_version="0.3.0")
    r = api("admin").post(f"{API}/requests", json={"action": "check"})
    assert r.status_code == 202, r.text
    (req,) = requests_of(update_dir)
    assert set(req) == {"request_id", "action", "requested_by", "audit_id"}
    assert req["action"] == "check"
    row = conn.execute("SELECT action FROM audit_log WHERE id = %s", (req["audit_id"],)).fetchone()
    assert row["action"] == "appliance.update.check"


def test_champs_hors_schema_refuses(api, update_dir):
    admin = api("admin")
    for body in (
        {"action": "apply", "version": "../../etc"},
        {"action": "apply", "version": "0.4.0", "url": "https://x"},
        {"action": "exec"},
        {"action": "check", "version": "0.4.0"},
        {"action": "download"},
    ):
        r = admin.post(f"{API}/requests", json=body)
        assert r.status_code == 422, (body, r.text)
    assert requests_of(update_dir) == []


def test_appliquer_exige_une_version_telechargee(api, update_dir):
    publish_state(update_dir, current_version="0.3.0", downloaded=[])
    r = api("admin").post(f"{API}/requests", json={"action": "apply", "version": "0.4.0"})
    assert r.status_code == 409
    assert r.json()["code"] == "update_not_downloaded"


def test_une_operation_a_la_fois(api, update_dir):
    publish_state(update_dir, current_version="0.3.0", operation={"state": "running"})
    r = api("admin").post(f"{API}/requests", json={"action": "check"})
    assert r.status_code == 409
    assert r.json()["code"] == "update_busy"


def test_appliquer_refuse_pendant_un_job(api, conn, update_dir):
    publish_state(update_dir, current_version="0.3.0", downloaded=["0.4.0"])
    conn.execute(
        "INSERT INTO jobs (id, kind, class, state, idempotency_key) "
        "VALUES (gen_random_uuid(), 'inventory_refresh', 'read', 'running', 'adr-0012-test')"
    )
    conn.commit()
    r = api("admin").post(f"{API}/requests", json={"action": "apply", "version": "0.4.0"})
    assert r.status_code == 409
    assert r.json()["code"] == "jobs_running"
    assert requests_of(update_dir) == []


def test_appliquer(api, update_dir):
    publish_state(update_dir, current_version="0.3.0", downloaded=["0.4.0"])
    r = api("admin").post(f"{API}/requests", json={"action": "apply", "version": "0.4.0"})
    assert r.status_code == 202, r.text
    (req,) = requests_of(update_dir)
    assert (req["action"], req["version"]) == ("apply", "0.4.0")


def test_retour_arriere_seulement_si_conserve(api, update_dir):
    publish_state(update_dir, current_version="0.4.0", rollback_version=None)
    assert api("admin").post(f"{API}/requests", json={"action": "rollback"}).status_code == 409
    publish_state(update_dir, current_version="0.4.0", rollback_version="0.3.0")
    assert api("admin").post(f"{API}/requests", json={"action": "rollback"}).status_code == 202


def test_televersement_hors_ligne(api, update_dir):
    publish_state(update_dir, current_version="0.3.0")
    r = api("admin").put(f"{API}/upload", content=b"archive" * 100,
                         headers={"Content-Type": "application/x-tar"})
    assert r.status_code == 202, r.text
    assert (update_dir / "incoming" / "upload.tar").read_bytes() == b"archive" * 100
    assert requests_of(update_dir)[0]["action"] == "import"
    assert [p.name for p in (update_dir / "incoming").iterdir()] == ["upload.tar"]
