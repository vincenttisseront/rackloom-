"""ADR-0019 : collecte d'inventaire vCenter automatique et périodique.

Niveau de preuve : testé localement contre le faux vCenter HTTPS (127.0.0.1). Aucun vCenter réel.
"""

from __future__ import annotations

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
