"""Tests de rackloom-update (ADR-0012), sans Docker ni root : hôte simulé.

    python3 -m unittest discover -s iso/tests
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "iso/payload/usr/local/lib/rackloom"))
import rackloom_update as ru  # noqa: E402


def gen_key(directory: Path, name: str) -> Path:
    priv = directory / f"{name}.private.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(priv)], check=True,
                   capture_output=True)
    return priv


def pub_of(priv: Path, dest: Path) -> None:
    subprocess.run(["openssl", "pkey", "-in", str(priv), "-pubout", "-out", str(dest)], check=True,
                   capture_output=True)


def sign(priv: Path, data: bytes) -> bytes:
    with tempfile.NamedTemporaryFile() as m:
        m.write(data)
        m.flush()
        return subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(priv), "-in", m.name],
                              check=True, capture_output=True).stdout


def payload_tar(version: str, extra: dict[str, bytes] | None = None) -> bytes:
    files = {
        "./opt/rackloom/compose/compose.yaml": f"# compose {version}\n".encode(),
        "./usr/local/sbin/rackloom-update": b"#!/bin/sh\n",
        "./VERSION": f"{version}\n".encode(),
    }
    files.update(extra or {})
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        # Comme « tar -C stage . » : entrées de dossiers parents incluses.
        for d in (".", "./opt", "./opt/rackloom", "./opt/rackloom/compose", "./usr", "./usr/local",
                  "./usr/local/sbin", "./usr/share", "./usr/share/rackloom"):
            info = tarfile.TarInfo(d)
            info.type = tarfile.DIRTYPE
            info.mode = 0o755
            tar.addfile(info)
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class FakeHost(ru.Host):
    def __init__(self, paths: ru.Paths) -> None:
        super().__init__(paths)
        self.calls: list[str] = []
        self.fail_on: str | None = None
        self.jobs = 0
        self.pg = paths.p("/var/lib/docker/volumes/rackloom_pgdata/_data")
        self.pg.mkdir(parents=True)
        (self.pg / "PG_VERSION").write_text("16\n")
        (self.pg / "schema").write_text("old\n")

    def _do(self, name: str) -> None:
        self.calls.append(name)
        if self.fail_on == name:
            raise ru.UpdateError(f"{name} simulé en échec")

    def docker_load(self, archive: Path) -> None:
        self._do("load")

    def active_jobs(self) -> int:
        self._do("jobs")
        return self.jobs

    def stop_stack(self) -> None:
        self._do("stop")

    def start_postgres(self) -> None:
        self._do("postgres")

    def migrate(self) -> None:
        self._do("migrate")
        (self.pg / "schema").write_text("new\n")

    def start_stack(self) -> None:
        self._do("start")

    def pgdata_dir(self) -> Path:
        return self.pg

    def snapshot_pgdata(self, dest: Path) -> None:
        self.calls.append("snapshot")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(dest, "w") as tar:
            tar.add(self.pg, arcname=".")

    def restore_pgdata(self, snapshot: Path) -> None:
        self.calls.append("restore")
        for child in self.pg.iterdir():
            child.unlink()
        with tarfile.open(snapshot) as tar:
            tar.extractall(self.pg, filter="data")

    def free_bytes(self, path: Path) -> int:
        return 10**13

    def prune_images(self, keep: set[str]) -> None:
        self.calls.append("prune")


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "root"
        self.paths = ru.Paths(self.root)
        self.keydir = Path(self.tmp.name) / "keys"
        self.keydir.mkdir()
        self.priv = gen_key(self.keydir, "test")
        self.paths.keys.mkdir(parents=True)
        pub_of(self.priv, self.paths.keys / "test.pem")
        self.paths.version_file.parent.mkdir(parents=True)
        self.paths.version_file.write_text("0.3.0\n")
        self.paths.env_file.write_text("RACKLOOM_PUBLIC_ORIGIN=https://x.test\nRACKLOOM_IMAGE_TAG=0.3.0\n")
        ru.prepare_dirs(self.paths, api_uid=os.getuid())
        cur = self.paths.release("0.3.0")
        cur.mkdir(parents=True)
        (cur / "rackloom-0.3.0-payload.tar.gz").write_bytes(payload_tar("0.3.0"))
        self.host = FakeHost(self.paths)
        self.up = ru.Updater(self.paths, self.host)

    def make_release(self, version: str, *, min_from: str = "0.3.0", payload: bytes | None = None,
                     signer: Path | None = None) -> dict[str, bytes]:
        files = {
            f"rackloom-{version}-images-backend.tar.gz": b"image backend " + version.encode(),
            f"rackloom-{version}-payload.tar.gz": payload if payload is not None else payload_tar(version),
        }
        manifest = {
            "format": ru.FORMAT, "version": version, "min_from_version": min_from, "commit": "abc",
            "files": [{"name": n, "size": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in files.items()],
        }
        raw = json.dumps(manifest).encode()
        files[f"rackloom-{version}.manifest.json"] = raw
        files[f"rackloom-{version}.manifest.sig"] = sign(signer or self.priv, raw)
        return files

    def stage(self, files: dict[str, bytes], version: str) -> None:
        d = self.paths.release(version)
        d.mkdir(parents=True, exist_ok=True)
        for n, data in files.items():
            (d / n).write_bytes(data)


class ManifestTests(Base):
    def test_signature_valide(self) -> None:
        files = self.make_release("0.4.0")
        self.stage(files, "0.4.0")
        m = ru.verified_release(self.paths, "0.4.0", require_files=True)
        self.assertEqual(m["_key_id"], "test")

    def test_signature_d_une_autre_cle_refusee(self) -> None:
        other = gen_key(self.keydir, "autre")
        self.stage(self.make_release("0.4.0", signer=other), "0.4.0")
        with self.assertRaisesRegex(ru.UpdateError, "signature"):
            ru.verified_release(self.paths, "0.4.0", require_files=False)

    def test_octet_altere_refuse(self) -> None:
        files = self.make_release("0.4.0")
        files["rackloom-0.4.0-images-backend.tar.gz"] = b"image backend 0.4.1"
        self.stage(files, "0.4.0")
        with self.assertRaisesRegex(ru.UpdateError, "altéré"):
            ru.verified_release(self.paths, "0.4.0", require_files=True)

    def test_nom_de_fichier_hors_schema_refuse(self) -> None:
        bad = {"format": ru.FORMAT, "version": "0.4.0", "min_from_version": "0.3.0",
               "files": [{"name": "../../etc/passwd", "size": 1, "sha256": "0" * 64}]}
        with self.assertRaisesRegex(ru.UpdateError, "nom de fichier"):
            ru.parse_manifest(json.dumps(bad).encode())


class PayloadPathTests(unittest.TestCase):
    def test_racines(self) -> None:
        ok = ru.payload_path_allowed
        self.assertTrue(ok("usr/local/sbin/rackloom-update", is_dir=False))
        self.assertTrue(ok("usr/local/sbin", is_dir=True))
        self.assertTrue(ok("usr", is_dir=True))
        self.assertFalse(ok("usr/local/sbin", is_dir=False))
        self.assertFalse(ok("usr/bin/python3", is_dir=False))
        self.assertFalse(ok("etc", is_dir=True))
        self.assertFalse(ok("usr/local/lib/python3", is_dir=True))


class JobsTests(unittest.TestCase):
    def test_compte_des_jobs_en_cours(self) -> None:
        out = ("a inventory_refresh   running    tentatives=1 \n"
               "b tf_plan             succeeded  tentatives=1 \n"
               "c tf_apply            leased     tentatives=2 \n")
        self.assertEqual(ru.count_active(out), 2)
        self.assertEqual(ru.count_active(""), 0)


class RequestTests(Base):
    def write(self, data: object, name: str = "r.json") -> Path:
        p = self.paths.requests / name
        p.write_text(json.dumps(data))
        return p

    def test_demande_valide(self) -> None:
        p = self.write({"request_id": "0" * 8 + "-0000-0000-0000-" + "0" * 12, "action": "apply",
                        "version": "0.4.0"})
        self.assertEqual(ru.read_request(p)["version"], "0.4.0")

    def test_champ_inconnu_refuse(self) -> None:
        p = self.write({"request_id": "0" * 36, "action": "check", "command": "rm -rf /"})
        with self.assertRaises(ru.UpdateError):
            ru.read_request(p)

    def test_version_chemin_refusee(self) -> None:
        p = self.write({"request_id": "0" * 36, "action": "apply", "version": "../../tmp"})
        with self.assertRaises(ru.UpdateError):
            ru.read_request(p)

    def test_lien_symbolique_refuse(self) -> None:
        target = Path(self.tmp.name) / "secret"
        target.write_text('{"request_id": "' + "0" * 36 + '", "action": "check"}')
        (self.paths.requests / "l.json").symlink_to(target)
        with self.assertRaises(ru.UpdateError):
            ru.read_request(self.paths.requests / "l.json")

    def test_demande_refusee_publiee_et_consommee(self) -> None:
        self.write({"request_id": "x", "action": "apply"})
        self.up.process_requests()
        state = self.up.read_state()
        self.assertEqual(state["operation"]["state"], "refused")
        self.assertEqual(list(self.paths.requests.iterdir()), [])


class ApplyTests(Base):
    def test_mise_a_jour_reussie(self) -> None:
        self.stage(self.make_release("0.4.0"), "0.4.0")
        self.assertTrue(self.up.execute("apply", "0.4.0", None))
        self.assertEqual(self.paths.version_file.read_text().strip(), "0.4.0")
        self.assertIn("RACKLOOM_IMAGE_TAG=0.4.0", self.paths.env_file.read_text())
        self.assertIn("RACKLOOM_PUBLIC_ORIGIN", self.paths.env_file.read_text())
        self.assertEqual((self.paths.compose_dir / "compose.yaml").read_text(), "# compose 0.4.0\n")
        self.assertEqual(self.host.calls[:4], ["jobs", "load", "stop", "snapshot"])
        state = self.up.read_state()
        self.assertEqual(state["operation"]["state"], "succeeded")
        self.assertEqual(state["rollback_version"], "0.3.0")

    def test_echec_de_migration_retour_automatique(self) -> None:
        self.stage(self.make_release("0.4.0"), "0.4.0")
        self.host.fail_on = "migrate"
        self.assertFalse(self.up.execute("apply", "0.4.0", None))
        self.assertEqual(self.paths.version_file.read_text().strip(), "0.3.0")
        self.assertIn("RACKLOOM_IMAGE_TAG=0.3.0", self.paths.env_file.read_text())
        self.assertEqual((self.host.pg / "schema").read_text(), "old\n")
        self.assertEqual((self.paths.compose_dir / "compose.yaml").read_text(), "# compose 0.3.0\n")
        self.assertEqual(self.up.read_state()["operation"]["state"], "rolled_back")

    def test_retour_arriere_lui_meme_en_echec(self) -> None:
        self.stage(self.make_release("0.4.0"), "0.4.0")
        self.host.fail_on = "start"
        self.assertFalse(self.up.execute("apply", "0.4.0", None))
        self.assertIn("restore", self.host.calls)
        state = self.up.read_state()
        self.assertEqual(state["operation"]["state"], "failed")
        self.assertIn("ADR-0004", state["operation"]["message"])
        self.assertEqual(state["broken"]["version"], "0.3.0")

    def test_jobs_en_cours_rien_ne_change(self) -> None:
        self.stage(self.make_release("0.4.0"), "0.4.0")
        self.host.jobs = 2
        self.assertFalse(self.up.execute("apply", "0.4.0", None))
        self.assertNotIn("stop", self.host.calls)
        self.assertEqual(self.paths.version_file.read_text().strip(), "0.3.0")

    def test_version_trop_ancienne_pour_la_release(self) -> None:
        self.stage(self.make_release("0.5.0", min_from="0.4.0"), "0.5.0")
        self.assertFalse(self.up.execute("apply", "0.5.0", None))
        self.assertIn("exige au moins 0.4.0", self.up.read_state()["operation"]["message"])
        self.assertEqual(self.host.calls, [])

    def test_retour_en_arriere_refuse_comme_mise_a_jour(self) -> None:
        self.stage(self.make_release("0.2.0", min_from="0.1.0"), "0.2.0")
        self.assertFalse(self.up.execute("apply", "0.2.0", None))

    def test_payload_hors_perimetre_refuse(self) -> None:
        evil = payload_tar("0.4.0", {"./etc/shadow": b"x"})
        self.stage(self.make_release("0.4.0", payload=evil), "0.4.0")
        self.assertFalse(self.up.execute("apply", "0.4.0", None))
        self.assertFalse((self.root / "etc/shadow").exists())
        self.assertEqual(self.paths.version_file.read_text().strip(), "0.3.0")

    def test_retour_arriere_manuel(self) -> None:
        self.stage(self.make_release("0.4.0"), "0.4.0")
        self.up.execute("apply", "0.4.0", None)
        self.assertTrue(self.up.execute("rollback", None, None))
        self.assertEqual(self.paths.version_file.read_text().strip(), "0.3.0")
        self.assertEqual((self.host.pg / "schema").read_text(), "old\n")
        self.assertIsNone(self.up.read_state()["rollback_version"])


class ImportTests(Base):
    def upload(self, members: dict[str, bytes]) -> None:
        with tarfile.open(self.paths.incoming / ru.UPLOAD_NAME, "w") as tar:
            for name, data in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))

    def test_import_hors_ligne(self) -> None:
        self.upload(self.make_release("0.4.0"))
        self.assertTrue(self.up.execute("import", None, None))
        self.assertEqual(self.up.read_state()["available"]["version"], "0.4.0")
        self.assertIn("0.4.0", self.up.read_state()["downloaded"])
        self.assertFalse((self.paths.incoming / ru.UPLOAD_NAME).exists())

    def test_import_chemin_refuse(self) -> None:
        files = self.make_release("0.4.0")
        files["../../evil"] = b"x"
        self.upload(files)
        self.assertFalse(self.up.execute("import", None, None))
        self.assertNotIn("0.4.0", self.up.local_versions())

    def test_import_non_signe_refuse(self) -> None:
        files = self.make_release("0.4.0")
        files["rackloom-0.4.0.manifest.sig"] = b"\0" * 64
        self.upload(files)
        self.assertFalse(self.up.execute("import", None, None))
        self.assertNotIn("0.4.0", self.up.local_versions())


if __name__ == "__main__":
    unittest.main()
