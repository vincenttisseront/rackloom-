"""ADR-0019 : collecte d'inventaire vCenter automatique et périodique.

Niveau de preuve : testé localement contre le faux vCenter HTTPS (127.0.0.1). Aucun vCenter réel.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from uuid import UUID

from rackloom.inventory import schedule
from support.vcenter_http import vcenter_https_server

API = "/api/v1"


def _configure(admin, srv, **extra):
    saved = admin.put(
        f"{API}/admin/vcenter",
        json={
            "url": srv["url"],
            "username": srv["username"],
            "password": srv["password"],
            "ca_pem": srv["ca_pem"],
            **extra,
        },
    )
    assert saved.status_code == 200, saved.text
    return saved.json()


def _planned(conn):
    return conn.execute(
        "SELECT * FROM jobs WHERE kind = 'inventory_refresh' AND state = 'queued' AND payload->>'scheduled' = 'true'"
    ).fetchall()


def test_collecte_automatique_planifiee_par_defaut_et_recalee(api, conn, demo, tmp_path: Path, worker):
    admin = api("admin")
    with vcenter_https_server(tmp_path) as srv:
        body = _configure(admin, srv)
        assert body["schedule"]["interval_minutes"] == schedule.DEFAULT_MINUTES
        assert body["schedule"]["next_run_at"] is not None
        planned = _planned(conn)
        assert len(planned) == 1 and planned[0]["class"] == "read"
        # La collecte planifiée n'est pas encore due : rien ne part.
        assert worker.drain(kinds=["inventory_refresh"]) == []

        # Une collecte manuelle part tout de suite, sans être absorbée par la collecte planifiée.
        manual = admin.post(f"{API}/admin/vcenter/collect").json()["collection"]
        assert manual["id"] != str(planned[0]["id"]) and manual["scheduled"] is False
        assert worker.drain(kinds=["inventory_refresh"]) == ["inventory_refresh"]
        done = conn.execute("SELECT * FROM jobs WHERE id = %s", (UUID(manual["id"]),)).fetchone()
        assert done["state"] == "succeeded", done["result"]

        # La suivante est recalée une heure après la fin de la collecte manuelle.
        after = _planned(conn)
        assert len(after) == 1 and after[0]["id"] == planned[0]["id"]
        expected = done["finished_at"] + timedelta(minutes=schedule.DEFAULT_MINUTES)
        assert abs((after[0]["run_after"] - expected).total_seconds()) <= 60

        # Arrivée à échéance, elle s'exécute seule et la suivante est planifiée.
        conn.execute("UPDATE jobs SET run_after = now() - interval '1 second' WHERE id = %s", (after[0]["id"],))
        conn.commit()
        assert worker.drain(kinds=["inventory_refresh"]) == ["inventory_refresh"]
        ran = conn.execute("SELECT * FROM jobs WHERE id = %s", (after[0]["id"],)).fetchone()
        assert ran["state"] == "succeeded" and ran["result"]["scheduled"] is True
        nxt = _planned(conn)
        assert len(nxt) == 1 and nxt[0]["id"] != ran["id"]

    view = admin.get(f"{API}/admin/vcenter").json()
    assert view["collection"]["id"] == str(ran["id"]) and view["collection"]["scheduled"] is True
    assert view["schedule"]["next_run_at"] is not None


def test_intervalle_reglable_et_collecte_manuelle_seule(api, conn, demo, tmp_path: Path, worker):
    admin = api("admin")
    with vcenter_https_server(tmp_path) as srv:
        _configure(admin, srv)
        bad = admin.put(
            f"{API}/admin/vcenter", json={"url": srv["url"], "username": srv["username"], "collect_interval_minutes": 7}
        )
        assert bad.status_code == 422 and bad.json()["field"] == "/collect_interval_minutes"
        flag = admin.put(
            f"{API}/admin/vcenter",
            json={"url": srv["url"], "username": srv["username"], "collect_interval_minutes": True},
        )
        assert flag.status_code == 422

        body = _configure(admin, srv, collect_interval_minutes=240)
        assert body["schedule"]["interval_minutes"] == 240
        assert len(_planned(conn)) == 1

        # 0 = manuelle : la collecte planifiée est annulée.
        body = _configure(admin, srv, collect_interval_minutes=0)
        assert body["schedule"] == {**body["schedule"], "interval_minutes": 0, "next_run_at": None}
        assert _planned(conn) == []
        # Réenregistrer sans le champ conserve le réglage.
        kept = admin.put(f"{API}/admin/vcenter", json={"url": srv["url"], "username": srv["username"]}).json()
        assert kept["schedule"]["interval_minutes"] == 0
        audit = conn.execute(
            "SELECT targets FROM audit_log WHERE action = 'connector.update' ORDER BY at DESC LIMIT 1"
        ).fetchone()
        assert audit["targets"]["collect_interval_minutes"] == 0


def test_echec_garde_la_planification_et_disjoncteur_ouvert_la_suspend(api, conn, demo, tmp_path: Path, worker):
    admin = api("admin")
    with vcenter_https_server(tmp_path) as srv:
        assert (
            admin.put(
                f"{API}/admin/vcenter",
                json={"url": srv["url"], "username": srv["username"], "password": "faux", "ca_pem": srv["ca_pem"]},
            ).status_code
            == 200
        )
        planned = _planned(conn)[0]
        conn.execute("UPDATE jobs SET run_after = now() - interval '1 second' WHERE id = %s", (planned["id"],))
        conn.commit()
        worker.drain(kinds=["inventory_refresh"])
        failed = conn.execute("SELECT * FROM jobs WHERE id = %s", (planned["id"],)).fetchone()
        assert failed["state"] == "failed" and failed["result"]["error"] == "unauthorized"
        assert len(_planned(conn)) == 1  # l'échec n'arrête pas la collecte automatique

    conn.execute(
        "UPDATE connectors SET circuit_state = 'open', circuit_opened_at = now(), circuit_opened_reason = 'essai' "
        "WHERE slug = 'vcenter'"
    )
    assert schedule.ensure(conn) is None
    assert _planned(conn) == []
    conn.execute(
        "UPDATE connectors SET circuit_state = 'closed', circuit_opened_at = NULL, circuit_opened_reason = NULL "
        "WHERE slug = 'vcenter'"
    )
    assert schedule.ensure(conn) is not None


def test_anciens_instantanes_purges_sauf_les_derniers(api, conn, demo, tmp_path: Path, worker):
    admin = api("admin")
    with vcenter_https_server(tmp_path) as srv:
        _configure(admin, srv, collect_interval_minutes=0)
        for _ in range(schedule.KEEP_SNAPSHOTS + 2):
            admin.post(f"{API}/admin/vcenter/collect")
            assert worker.drain(kinds=["inventory_refresh"]) == ["inventory_refresh"]
    row = conn.execute("SELECT id FROM connectors WHERE slug = 'vcenter'").fetchone()
    snaps = conn.execute(
        "SELECT count(*) AS n FROM inventory_snapshots WHERE connector_id = %s AND status = 'ok'", (row["id"],)
    ).fetchone()
    assert snaps["n"] == schedule.KEEP_SNAPSHOTS + 2  # la provenance des révisions reste
    with_items = conn.execute(
        "SELECT count(DISTINCT snapshot_id) AS n FROM inventory_items WHERE connector_id = %s", (row["id"],)
    ).fetchone()
    assert with_items["n"] == schedule.KEEP_SNAPSHOTS
    view = admin.get(f"{API}/admin/vcenter").json()
    assert view["inventory"]["item_count"] == 7 and view["inventory"]["counts"]["vm"] == 1


def test_sans_vcenter_rien_n_est_planifie(conn, demo):
    assert schedule.ensure(conn) is None
    assert _planned(conn) == []


@contextmanager
def _as_worker_role(db_url: str) -> Iterator[None]:
    """Le worker de l'appliance se connecte en `rackloom_worker` : rejouer la collecte avec ses droits réels
    (l'API et le worker de test partagent le même pool, d'où la bascule autour du seul worker)."""
    from rackloom import db as dbmod
    from rackloom.config import get_settings

    base, name = db_url.rsplit("/", 1)
    scheme, rest = base.split("://", 1)
    rest = rest.split("@", 1)[-1]
    previous = os.environ["RACKLOOM_DATABASE_URL"]
    os.environ["RACKLOOM_DATABASE_URL"] = f"{scheme}://rackloom_worker@{rest}/{name}"
    get_settings.cache_clear()
    dbmod.close_pool()
    try:
        yield
    finally:
        os.environ["RACKLOOM_DATABASE_URL"] = previous
        get_settings.cache_clear()
        dbmod.close_pool()


def test_collecte_reelle_aboutit_sous_le_role_du_worker(api, conn, demo, db_url, tmp_path: Path, worker):
    """Régression 0.5.0 → 0.21.1 : la purge `schedule.prune` exigeait DELETE sur inventory_items, refusé au rôle
    du worker ; toute collecte réelle échouait une seconde après sa mise en file, sans motif affiché."""
    admin = api("admin")
    with vcenter_https_server(tmp_path) as srv:
        _configure(admin, srv)
        ids = []
        for _ in range(schedule.KEEP_SNAPSHOTS + 1):
            job = admin.post(f"{API}/admin/vcenter/collect").json()["collection"]
            with _as_worker_role(db_url):
                assert worker.drain(kinds=["inventory_refresh"]) == ["inventory_refresh"]
            ids.append(UUID(job["id"]))
    conn.commit()
    for job_id in ids:
        done = conn.execute("SELECT state, result FROM jobs WHERE id = %s", (job_id,)).fetchone()
        assert done["state"] == "succeeded", done["result"]
    kept = conn.execute(
        "SELECT count(DISTINCT i.snapshot_id) AS n FROM inventory_items i JOIN connectors c ON c.id = i.connector_id "
        "WHERE c.kind = 'vsphere' AND c.mode <> 'simulated'"
    ).fetchone()["n"]
    assert kept == schedule.KEEP_SNAPSHOTS


def test_echec_inattendu_affiche_son_motif(api, conn, demo, tmp_path: Path, worker, monkeypatch):
    """Une erreur hors des codes vCenter (ici un droit SQL manquant) porte un motif lisible sur l'écran."""
    import psycopg

    def refuse(*_a, **_k):
        raise psycopg.errors.InsufficientPrivilege("permission denied for table inventory_items")

    admin = api("admin")
    with vcenter_https_server(tmp_path) as srv:
        _configure(admin, srv)
        monkeypatch.setattr(schedule, "prune", refuse)
        admin.post(f"{API}/admin/vcenter/collect")
        assert worker.drain(kinds=["inventory_refresh"]) == ["inventory_refresh"]
    view = admin.get(f"{API}/admin/vcenter").json()["collection"]
    assert view["state"] == "failed" and view["code"] == "InsufficientPrivilege"
    assert "droit manquant pour le rôle PostgreSQL du worker" in view["message"]
    assert "inventory_items" in view["message"]
