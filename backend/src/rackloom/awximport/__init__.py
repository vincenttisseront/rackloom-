"""Import de rôles AWX au catalogue (ADR-0022, vague 5, DP15 voie A).

Voie A : les rôles utiles d'AWX deviennent des composants versionnés du catalogue, et AWX ne configure
plus les machines gérées par Rackloom (un seul chemin d'écriture, invariant 22). Rackloom ne se connecte
pas à AWX : l'auteur colle les fichiers du rôle (ou prend un export de démonstration SIMULÉ). L'analyse
est déterministe ; le dossier rendu (composant, contrat de rôle, rôle enveloppé, rapport) se télécharge
pour entrer au catalogue par le dépôt, après revue. Rien n'est publié ici (invariants 5 et 6).
"""

from __future__ import annotations

import gzip
import io
import tarfile
from typing import Any

from .. import audit
from ..canonical import digest
from ..db import Conn, Jsonb
from ..errors import ApiError
from ..identity.authz import Principal, require_admin, require_author
from ..ids import uuid7
from . import analyzers
from . import render as renderer
from .demo import DEMOS, demo_list

SOURCES = {
    "pasted": "Fichiers du rôle collés",
    "demo": "Export AWX de démonstration",
    "awx": "Lecture directe dans AWX",
}
AWX_UNAVAILABLE = (
    "La lecture directe dans AWX supposerait un connecteur (voie B), qui exige un nouvel ADR : non disponible. "
    "Exportez le rôle du projet AWX (dépôt Git du projet) et collez ses fichiers."
)
BODY_KEYS = {"source", "demo", "files", "choices"}


def _bad(field: str, message: str, code: str = "invalid_import") -> ApiError:
    return ApiError(422, code, message, field=field)


def sources_view() -> dict[str, Any]:
    return {
        "sources": [
            {"id": "pasted", "label": SOURCES["pasted"], "available": True, "simulated": False},
            {"id": "demo", "label": SOURCES["demo"], "available": True, "simulated": True, "demos": demo_list()},
            {"id": "awx", "label": SOURCES["awx"], "available": False, "simulated": False, "reason": AWX_UNAVAILABLE},
        ],
        "limits": {"files": analyzers.MAX_FILES, "file_kib": analyzers.MAX_BYTES // 1024},
        "layout": ["tasks/", "handlers/", "defaults/", "vars/", "meta/", "templates/", "files/"],
    }


def _files(body: dict[str, Any]) -> tuple[str, str, list[dict[str, str]], bool]:
    extra = set(body) - BODY_KEYS
    if extra:
        key = sorted(extra)[0]
        raise _bad(f"/{key}", f"champ « {key} » refusé", "unknown_field")
    source = body.get("source")
    if source == "awx":
        raise ApiError(409, "awx_unavailable", AWX_UNAVAILABLE)
    if source == "demo":
        demo = DEMOS.get(str(body.get("demo")))
        if demo is None:
            raise _bad("/demo", "exemple inconnu")
        raw, label, simulated = demo["files"], f"{analyzers.DEMO_PREFIX} : {demo['title']}", True
        name = demo["label"]
    elif source == "pasted":
        raw, label, simulated, name = body.get("files"), SOURCES["pasted"], False, "role-importe"
    else:
        raise _bad("/source", "source attendue : pasted ou demo")
    try:
        files = analyzers.check_files(raw)
    except analyzers.FilesInvalid as exc:
        raise _bad(exc.field, exc.message, exc.code) from exc
    return label, name, files, simulated


def _analysis(files: list[dict[str, str]]) -> dict[str, Any]:
    try:
        return analyzers.analyze(files)
    except analyzers.FilesInvalid as exc:
        raise _bad(exc.field, exc.message, exc.code) from exc


def analyze(conn: Conn, principal: Principal, body: dict[str, Any]) -> dict[str, Any]:
    """Lecture seule : constats, modules, variables, effets et choix proposés. Rien n'est enregistré."""
    require_author(principal)
    label, name, files, simulated = _files(body)
    analysis = _analysis(files)
    return {
        "label": label,
        "simulated": simulated,
        "files": analyzers.file_rows(files),
        **analysis,
        "choices": renderer.default_choices(analysis, name),
    }


def _render(
    body: dict[str, Any],
) -> tuple[str, list[dict[str, str]], bool, dict[str, Any], dict[str, Any], dict[str, Any]]:
    label, _name, files, simulated = _files(body)
    analysis = _analysis(files)
    try:
        choices = renderer.validate_choices(body.get("choices"), analysis)
    except renderer.ChoicesInvalid as exc:
        raise _bad(exc.field, exc.message, exc.code) from exc
    result = renderer.render(files, analysis, choices, source_label=label)
    return label, files, simulated, analysis, choices, result


def preview(conn: Conn, principal: Principal, body: dict[str, Any]) -> dict[str, Any]:
    """Dossier rendu avec ses constats ; rien n'est enregistré."""
    require_author(principal)
    _label, _files_, _sim, _analysis_, choices, result = _render(body)
    _version_taken(conn, choices, result)
    return result


def _version_taken(conn: Conn, choices: dict[str, Any], result: dict[str, Any]) -> None:
    existing = conn.execute(
        "SELECT 1 FROM component_versions WHERE slug = %s AND version = %s", (choices["slug"], choices["version"])
    ).fetchone()
    if existing:
        result["blocked"].append(
            {
                "code": "version_exists",
                "message": f"le composant {choices['slug']} {choices['version']} existe déjà : une version est "
                "immuable, choisissez une nouvelle version",
            }
        )


def record(conn: Conn, principal: Principal, body: dict[str, Any]) -> dict[str, Any]:
    """Consigne l'import (empreintes, constats, choix, empreinte du dossier), jamais le contenu des fichiers."""
    require_author(principal)
    label, files, simulated, analysis, choices, result = _render(body)
    _version_taken(conn, choices, result)
    blocked = bool(result["blocked"])
    row = conn.execute(
        "INSERT INTO awx_imports (id, source, label, files, findings, choices, component, dossier_digest, blocked, "
        "simulated, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            uuid7(),
            body["source"],
            label[:200],
            Jsonb(analyzers.file_rows(files)),
            Jsonb(result["findings"]),
            Jsonb(choices),
            f"{choices['slug']}@{choices['version']}",
            result["digest"],
            blocked,
            simulated,
            principal.user_id,
        ),
    ).fetchone()
    assert row is not None
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="awx.import.record",
        outcome="blocked" if blocked else "ok",
        targets={"import": str(row["id"]), "component": row["component"], "digest": result["digest"]},
    )
    return {**view(conn, row), "dossier": result, "analysis_counts": analysis["counts"]}


def archive(conn: Conn, principal: Principal, body: dict[str, Any]) -> tuple[str, bytes]:
    """Dossier rendu en tar.gz reproductible ; refusé tant qu'un constat bloque."""
    require_author(principal)
    _label, _files_, _sim, _analysis_, choices, result = _render(body)
    _version_taken(conn, choices, result)
    if result["blocked"]:
        first = result["blocked"][0]
        raise ApiError(422, first["code"], first["message"], details={"blocked": result["blocked"]})
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for f in result["files"]:
            data = f["content"].encode("utf-8")
            info = tarfile.TarInfo(f["path"])
            info.size, info.mtime, info.mode = len(data), 0, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    gz = io.BytesIO()
    with gzip.GzipFile(fileobj=gz, mode="wb", mtime=0) as z:
        z.write(raw.getvalue())
    audit.record(
        conn,
        actor_type="user",
        actor_id=str(principal.user_id),
        action="awx.import.export",
        outcome="ok",
        targets={"component": f"{choices['slug']}@{choices['version']}", "digest": result["digest"]},
    )
    return f"{choices['slug']}-{choices['version']}-import-awx.tar.gz", gz.getvalue()


def view(conn: Conn, row: dict[str, Any]) -> dict[str, Any]:
    author = conn.execute("SELECT display_name FROM users WHERE id = %s", (row["created_by"],)).fetchone()
    findings = row["findings"] or []
    return {
        "id": str(row["id"]),
        "source": row["source"],
        "label": row["label"],
        "files": row["files"],
        "component": row["component"],
        "digest": row["dossier_digest"],
        "blocked": row["blocked"],
        "simulated": row["simulated"],
        "counts": {s: sum(1 for f in findings if f["severity"] == s) for s in ("blocking", "warning", "info")},
        "author": (author or {}).get("display_name"),
        "created_at": row["created_at"].isoformat(timespec="seconds"),
    }


def history(conn: Conn, principal: Principal) -> list[dict[str, Any]]:
    if not principal.is_platform_admin:
        require_author(principal)
    rows = conn.execute("SELECT * FROM awx_imports ORDER BY created_at DESC LIMIT 50").fetchall()
    return [view(conn, r) for r in rows]


def perimeter(conn: Conn, principal: Principal) -> dict[str, Any]:
    """Machines gérées par Rackloom, à retirer des inventaires AWX (voie A : un seul chemin d'écriture)."""
    require_admin(principal)
    rows = conn.execute(
        "SELECT h.name, p.slug AS project, e.slug AS environment, h.deployment_state, h.enrolled_at "
        "FROM hosts h JOIN projects p ON p.id = h.project_id JOIN environments e ON e.id = h.environment_id "
        "ORDER BY p.slug, e.slug, h.name"
    ).fetchall()
    hosts = [
        {
            "name": r["name"],
            "project": r["project"],
            "environment": r["environment"],
            "state": r["deployment_state"],
            "enrolled": r["enrolled_at"] is not None,
        }
        for r in rows
    ]
    lines = [
        "# Machines gérées par Rackloom : à exclure des inventaires AWX (ADR-0022, voie A).",
        "# Dans AWX, ajoutez « !geres_par_rackloom » à la limite des modèles de job concernés.",
        "[geres_par_rackloom]",
        *[h["name"] for h in hosts],
    ]
    text = "\n".join(lines) + "\n"
    return {"hosts": hosts, "inventory": text, "digest": digest({"hosts": [h["name"] for h in hosts]})}


def schema_view() -> dict[str, Any]:
    return {
        "steps": [
            {
                "id": "source",
                "title": "Source",
                "help": [
                    "Rackloom ne se connecte pas à AWX (voie A) : collez les fichiers du rôle tels qu'ils sont dans le "
                    "dépôt du projet AWX.",
                    "Un export de démonstration est marqué « Simulé ».",
                ],
            },
            {
                "id": "fichiers",
                "title": "Fichiers",
                "help": [
                    "Chemins relatifs au rôle : tasks/main.yml est obligatoire ; defaults/, vars/, handlers/, "
                    "templates/, files/ et meta/ sont lus s'ils sont fournis.",
                    "Un chiffré Ansible Vault ou une clé privée est refusé : les secrets ne vivent pas dans un rôle.",
                ],
            },
            {
                "id": "analyse",
                "title": "Analyse",
                "help": [
                    "Chaque constat cite son fichier et sa ligne. Un constat bloquant se corrige dans la source du "
                    "rôle, puis on relit.",
                    "Les variables qu'AWX fournissait (inventaire, variables du job) doivent devenir des paramètres.",
                ],
            },
            {
                "id": "composant",
                "title": "Composant",
                "help": [
                    "Seules les variables choisies deviennent des paramètres, bornés, transmis par rackloom_params ; "
                    "les autres restent des valeurs fixes du rôle.",
                    "Le nom et la version du composant sont définitifs une fois publiés.",
                ],
            },
            {
                "id": "dossier",
                "title": "Dossier",
                "help": [
                    "Le dossier s'ajoute au catalogue par le dépôt (revue), puis « rackloom catalog load » le charge ; "
                    "publier reste un acte distinct.",
                    "Le rôle d'origine n'est pas réécrit : il devient tasks/awx-main.yml.",
                ],
            },
        ],
        "publication": {
            "available": False,
            "label": "Publication directe non disponible",
            "reason": "Le catalogue est un contenu versionné et relu : le dossier entre par le dépôt, puis un "
            "publicateur publie la version (invariants 5 et 6).",
        },
    }
