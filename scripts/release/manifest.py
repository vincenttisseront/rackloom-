#!/usr/bin/env python3
"""Manifeste de release d'appliance (ADR-0012) : construction et vérification.

La vérification réutilise le code de l'appliance (rackloom_update.py) : la CI
refuse une release que l'appliance refuserait.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "iso/payload/usr/local/lib/rackloom"))
import rackloom_update as ru  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build(args: argparse.Namespace) -> int:
    directory = Path(args.dir)
    prefix = f"rackloom-{args.version}-"
    files = sorted(p for p in directory.iterdir()
                   if p.name.startswith(prefix) and ru.FILE_NAME_RE.match(p.name))
    manifest = {
        "format": ru.FORMAT,
        "version": args.version,
        "min_from_version": args.min_from,
        "commit": args.commit,
        "created_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "postgres_image": args.postgres_image,
        "files": [{"name": p.name, "size": p.stat().st_size, "sha256": sha256(p)} for p in files],
    }
    raw = json.dumps(manifest, indent=1, sort_keys=True).encode() + b"\n"
    ru.parse_manifest(raw)
    Path(args.out).write_bytes(raw)
    return 0


def verify(args: argparse.Namespace) -> int:
    raw = Path(args.manifest).read_bytes()
    key_id = ru.verify_signature(raw, Path(args.sig).read_bytes(), Path(args.keys))
    manifest = ru.parse_manifest(raw)
    for f in manifest["files"]:
        p = Path(args.dir) / f["name"]
        if p.stat().st_size != f["size"] or sha256(p) != f["sha256"]:
            raise SystemExit(f"empreinte incorrecte : {f['name']}")
    print(f"manifeste {manifest['version']} vérifié (clé {key_id}, {len(manifest['files'])} fichiers)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    for opt in ("--version", "--min-from", "--commit", "--postgres-image", "--dir", "--out"):
        b.add_argument(opt, required=True)
    v = sub.add_parser("verify")
    for opt in ("--manifest", "--sig", "--keys", "--dir"):
        v.add_argument(opt, required=True)
    args = parser.parse_args()
    return build(args) if args.cmd == "build" else verify(args)


if __name__ == "__main__":
    sys.exit(main())
