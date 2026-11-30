"""Mise à jour d'une appliance dont le catalogue a été chargé depuis une copie Windows (fins de ligne CRLF).

Reproduit l'échec 0.3.0 → 0.4.0 : `catalog load` refusait lab-vm@1.0.0 comme « modifié après chargement ».
Le même contenu en LF est reconnu sans réécrire la version enregistrée ; tout autre changement reste refusé.
"""

from __future__ import annotations

import secrets
import shutil
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row

from conftest import ROOT, _admin, _db_url
from rackloom import registry
from rackloom.canonical import file_tree_digest

TF = ("*.tf", ".terraform.lock.hcl")


def _crlf_copy(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    for path in dst.rglob("*"):
        data = path.read_bytes() if path.is_file() else b""
        if path.is_file() and b"\0" not in data[:8000]:
            path.write_bytes(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    return dst


@pytest.fixture
def empty_db(template_db: str) -> Iterator[str]:
    name = f"rackloom_up_{secrets.token_hex(4)}"
    with _admin() as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = _db_url(name)
    from rackloom import db as dbmod

    dbmod.migrate(url)
    yield url
    with _admin() as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


def _digests(conn: psycopg.Connection) -> dict[tuple[str, str, str], str]:
    rows = conn.execute("SELECT kind, slug, version, digest FROM catalog_artifacts").fetchall()
    return {(r["kind"], r["slug"], r["version"]): r["digest"] for r in rows}


def test_catalog_loaded_with_crlf_then_lf(empty_db: str, tmp_path: Path) -> None:
    old = _crlf_copy(ROOT / "catalog", tmp_path / "catalog-crlf")
    with psycopg.connect(empty_db, row_factory=dict_row) as conn:
        first = registry.load(conn, old)
        conn.commit()
        before = _digests(conn)
        assert first["artifacts"] == len(before) > 0
        assert before[("tf_module", "lab-vm", "1.0.0")] == file_tree_digest(old / "terraform/lab-vm/1.0.0", TF)
        assert before[("tf_module", "lab-vm", "1.0.0")] != file_tree_digest(ROOT / "catalog/terraform/lab-vm/1.0.0", TF)

        again = registry.load(conn, ROOT / "catalog")
        conn.commit()
        assert again == {"artifacts": 0, "components": 0, "templates": 0}
        assert _digests(conn) == before


def test_real_change_still_refused(empty_db: str, tmp_path: Path) -> None:
    old = _crlf_copy(ROOT / "catalog", tmp_path / "catalog-crlf")
    new = tmp_path / "catalog-new"
    shutil.copytree(ROOT / "catalog", new)
    main_tf = new / "terraform/lab-vm/1.0.0/main.tf"
    main_tf.write_text(main_tf.read_text(encoding="utf-8") + "\n# modifié\n", encoding="utf-8")
    with psycopg.connect(empty_db, row_factory=dict_row) as conn:
        registry.load(conn, old)
        conn.commit()
        with pytest.raises(registry.CatalogError, match="lab-vm@1.0.0 modifié après chargement"):
            registry.load(conn, new)


def test_preflight_accepts_lf_module_for_crlf_revision(tmp_path: Path) -> None:
    from rackloom.config import get_settings
    from rackloom.executions import preflight

    old = _crlf_copy(ROOT / "catalog", tmp_path / "catalog-crlf")
    stored = file_tree_digest(old / "terraform/lab-vm/1.0.0", TF)
    settings = get_settings().model_copy(update={"catalog_dir": ROOT / "catalog"})
    resolution = {"terraform": {"module": "lab-vm", "version": "1.0.0", "digest": stored}}
    checks = preflight.check_template(None, resolution, settings)  # type: ignore[arg-type]
    assert checks[0].ok, checks[0]
    resolution["terraform"]["digest"] = "0" * 64
    assert not preflight.check_template(None, resolution, settings)[0].ok  # type: ignore[arg-type]
