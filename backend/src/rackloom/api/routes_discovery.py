"""Administration › Découverte des conteneurs (ADR-0024).

Administrateur de plateforme seulement. Toute écriture (autorité de découverte, machines, confirmation des clés
d'hôte, fréquence) demande une réauthentification fraîche et est auditée. Les lectures et le test sont des jobs
du worker : l'API ne se connecte jamais à une machine.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import Response

from .. import discovery, sshca
from ..discovery import accounts as vault
from ..discovery import scripts
from ..errors import ApiError
from ..identity import reauth
from ..identity.authz import require_admin
from .deps import csrf_guard, unit_of_work
from .routes_integrations import _only

router = APIRouter(tags=["administration"], dependencies=[Depends(csrf_guard)])


def _uuid(value: Any, field: str) -> UUID:
    try:
        return UUID(str(value))
    except (TypeError, ValueError):
        raise ApiError(422, "invalid_id", "identifiant attendu", field=field) from None


@router.get("/admin/discovery")
def get_discovery(request: Request) -> dict[str, Any]:
    with unit_of_work(request) as u:
        require_admin(u.p)
        return discovery.view(u.conn)


@router.post("/admin/discovery/ca")
def create_ca(request: Request) -> dict[str, Any]:
    """Crée l'autorité de découverte (une fois). Sa clé privée reste scellée ; seule la clé publique est montrée."""
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="créer l'autorité de découverte")
        sshca.ensure_discovery_ca(u.conn)
        if vault.default_id(u.conn) is None:
            vault.set_default(u.conn, u.p.user_id, vault.certificate_account(u.conn)["id"], u.request_id)
        discovery.ensure_schedule(u.conn)
        return discovery.view(u.conn)


@router.get("/admin/discovery/setup-script")
def setup_script(request: Request) -> Response:
    """Script d'installation du compte de découverte, à lancer en root sur chaque machine Linux."""
    with unit_of_work(request) as u:
        require_admin(u.p)
        ca = sshca.discovery_ca(u.conn)
        if ca is None:
            raise ApiError(409, "ca_missing", "créez d'abord l'autorité de découverte")
        text = scripts.setup_script(ca["public_key"])
    return Response(
        text,
        media_type="text/x-shellscript; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="rackloom-discover-setup.sh"',
            "Cache-Control": "no-store",
        },
    )


@router.put("/admin/discovery/settings")
def put_settings(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"interval_minutes", "include_vcenter_linux"})
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="régler la découverte")
        discovery.set_settings(u.conn, u.p.user_id, body, u.request_id)
        discovery.approve_endpoints(u.conn, prune=True)
        discovery.ensure_schedule(u.conn)
        return discovery.view(u.conn)


@router.post("/admin/discovery/targets")
def add_target(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"address", "name"})
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="ajouter une machine à la découverte")
        discovery.add_manual(u.conn, u.p.user_id, body.get("address"), body.get("name"), u.request_id)
        discovery.ensure_schedule(u.conn)
        return discovery.view(u.conn)


@router.get("/admin/discovery/targets/{target_id}")
def get_target(target_id: str, request: Request) -> dict[str, Any]:
    tid = _uuid(target_id, "/target_id")
    with unit_of_work(request) as u:
        require_admin(u.p)
        target = discovery.get_target(u.conn, tid)
        return {
            "target": discovery.target_view(u.conn, target),
            "workloads": [discovery.workload_view(w) for w in discovery.workloads(u.conn, tid)],
        }


@router.patch("/admin/discovery/targets/{target_id}")
def patch_target(target_id: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"enabled"})
    tid = _uuid(target_id, "/target_id")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="modifier une machine de la découverte")
        discovery.set_enabled(u.conn, u.p.user_id, tid, body.get("enabled"), u.request_id)
        discovery.ensure_schedule(u.conn)
        return discovery.view(u.conn)


@router.delete("/admin/discovery/targets/{target_id}")
def delete_target(target_id: str, request: Request) -> dict[str, Any]:
    tid = _uuid(target_id, "/target_id")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="retirer une machine de la découverte")
        discovery.remove(u.conn, u.p.user_id, tid, u.request_id)
        discovery.ensure_schedule(u.conn)
        return discovery.view(u.conn)


@router.post("/admin/discovery/keys/confirm")
def confirm_keys(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Confirme les clés d'hôte relevées (empreintes affichées) : elles deviennent les ancres de confiance."""
    _only(body, {"target_ids"})
    ids = body.get("target_ids")
    if not isinstance(ids, list) or not ids or len(ids) > discovery.MAX_TARGETS:
        raise ApiError(422, "invalid_targets", "liste de machines attendue", field="/target_ids")
    parsed = [_uuid(x, "/target_ids") for x in ids]
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="confirmer des clés d'hôte SSH")
        confirmed = discovery.confirm_keys(u.conn, u.p.user_id, parsed, u.request_id)
        if confirmed:
            # Lecture tout de suite des machines confirmées, sans attendre le prochain passage.
            if discovery.pending_job(u.conn) is None:
                discovery.request_run(u.conn, u.p.user_id, mode="cycle", request_id=u.request_id)
        view = discovery.view(u.conn)
        view["confirmed"] = confirmed
        return view


@router.post("/admin/discovery/run")
def run_now(request: Request) -> dict[str, Any]:
    """Passage complet maintenant : machines du vCenter, relevé des clés, lecture. Rien n'est modifié."""
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        discovery.request_run(u.conn, u.p.user_id, mode="cycle", request_id=u.request_id)
        return discovery.view(u.conn)


@router.post("/admin/discovery/test")
def test_target(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Test de connexion d'une machine : relais, clé d'hôte, certificat, script, Docker et Kubernetes."""
    _only(body, {"target_id"})
    tid = _uuid(body.get("target_id"), "/target_id")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        discovery.request_run(u.conn, u.p.user_id, mode="test", target_id=tid, request_id=u.request_id)
        return discovery.view(u.conn)


# ── Coffre des comptes de service SSH (ADR-0025) ────────────────────────────────────────────────────────────


def _kick(u: Any) -> None:
    """Dès qu'un compte sert, passage planifié et, s'il n'y en a pas en cours, une lecture tout de suite."""
    discovery.ensure_schedule(u.conn)
    if discovery.has_account(u.conn) and discovery.pending_job(u.conn) is None:
        has_work = u.conn.execute("SELECT 1 FROM discovery_targets WHERE enabled LIMIT 1").fetchone() or (
            discovery.settings(u.conn)["include_vcenter_linux"]
            and u.conn.execute("SELECT 1 FROM connectors WHERE kind = 'vsphere' AND mode = 'real' LIMIT 1").fetchone()
        )
        if has_work:
            discovery.request_run(u.conn, u.p.user_id, mode="cycle", request_id=u.request_id)


@router.post("/admin/discovery/accounts")
def create_account(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Ajoute un compte du coffre. Le secret (mot de passe ou clé privée) est scellé et n'est plus jamais renvoyé."""
    _only(body, {"name", "username", "auth", "elevation", "secret", "default"})
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="ajouter un compte de service SSH")
        vault.create(u.conn, u.p.user_id, body, u.request_id)
        body.clear()
        _kick(u)
        return discovery.view(u.conn)


@router.patch("/admin/discovery/accounts/{account_id}")
def patch_account(account_id: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    _only(body, {"name", "username", "elevation"})
    aid = _uuid(account_id, "/account_id")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="modifier un compte de service SSH")
        vault.update(u.conn, u.p.user_id, aid, body, u.request_id)
        return discovery.view(u.conn)


@router.delete("/admin/discovery/accounts/{account_id}")
def delete_account(account_id: str, request: Request) -> dict[str, Any]:
    aid = _uuid(account_id, "/account_id")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="supprimer un compte de service SSH")
        vault.delete(u.conn, u.p.user_id, aid, u.request_id)
        discovery.ensure_schedule(u.conn)
        return discovery.view(u.conn)


@router.put("/admin/discovery/default-account")
def put_default_account(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Compte par défaut de toutes les machines ; dès qu'il sert, la découverte démarre seule."""
    _only(body, {"account_id"})
    raw = body.get("account_id")
    aid = None if raw is None else _uuid(raw, "/account_id")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="choisir le compte SSH par défaut")
        vault.set_default(u.conn, u.p.user_id, aid, u.request_id)
        _kick(u)
        return discovery.view(u.conn)


@router.post("/admin/discovery/targets/account")
def assign_account(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Affecte un compte à certaines machines (account_id null : elles reprennent le compte par défaut)."""
    _only(body, {"target_ids", "account_id"})
    ids = body.get("target_ids")
    if not isinstance(ids, list) or not ids or len(ids) > discovery.MAX_TARGETS:
        raise ApiError(422, "invalid_targets", "liste de machines attendue", field="/target_ids")
    parsed = [_uuid(x, "/target_ids") for x in ids]
    raw = body.get("account_id")
    aid = None if raw is None else _uuid(raw, "/account_id")
    with unit_of_work(request, write=True) as u:
        require_admin(u.p)
        reauth.require_fresh(u.p, action="affecter un compte SSH à des machines")
        assigned = vault.assign(u.conn, u.p.user_id, parsed, aid, u.request_id)
        _kick(u)
        out = discovery.view(u.conn)
        out["assigned"] = assigned
        return out
