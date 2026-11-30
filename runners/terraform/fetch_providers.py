"""Construit le miroir local des providers Terraform depuis releases.hashicorp.com.

Lit le fichier de verrou du module (.terraform.lock.hcl), télécharge pour chaque
provider l'archive linux_amd64 de la version verrouillée et n'accepte que celle
dont le SHA-256 figure dans les empreintes « zh: » du verrou. Disposition
« packed » attendue par filesystem_mirror :
  <miroir>/registry.terraform.io/hashicorp/<nom>/terraform-provider-<nom>_<version>_linux_amd64.zip

Pas de dépendance à registry.terraform.io (souvent filtré par les proxys
d'entreprise) : seul releases.hashicorp.com est contacté.

Usage : python3 fetch_providers.py LOCKFILE MIROIR
"""

from __future__ import annotations

import hashlib
import re
import sys
import time
import urllib.request
from pathlib import Path

PLATFORM = "linux_amd64"
BLOCK = re.compile(r'provider\s+"registry\.terraform\.io/hashicorp/([a-z0-9-]+)"\s*\{(.*?)\n\}', re.DOTALL)
VERSION = re.compile(r'^\s*version\s*=\s*"([0-9][0-9A-Za-z.+-]*)"', re.MULTILINE)
ZH = re.compile(r'"zh:([0-9a-f]{64})"')


def download(url: str) -> bytes:
    for attempt in range(1, 5):
        try:
            with urllib.request.urlopen(url, timeout=120) as resp:  # noqa: S310 (https fixe)
                return resp.read()
        except OSError as exc:
            print(f"  essai {attempt} : {url} : {exc}", file=sys.stderr)
            time.sleep(5 * attempt)
    raise SystemExit(f"téléchargement impossible : {url}")


def main() -> int:
    lock = Path(sys.argv[1]).read_text(encoding="utf-8").replace("\r\n", "\n")
    mirror = Path(sys.argv[2])
    blocks = BLOCK.findall(lock)
    if not blocks:
        raise SystemExit("aucun provider hashicorp dans le fichier de verrou")
    for name, body in blocks:
        version_match = VERSION.search(body)
        if not version_match:
            raise SystemExit(f"{name} : version absente du verrou")
        version = version_match.group(1)
        allowed = set(ZH.findall(body))
        archive = f"terraform-provider-{name}_{version}_{PLATFORM}.zip"
        url = f"https://releases.hashicorp.com/terraform-provider-{name}/{version}/{archive}"
        data = download(url)
        digest = hashlib.sha256(data).hexdigest()
        if digest not in allowed:
            raise SystemExit(f"{name} {version} : SHA-256 {digest} absent du verrou")
        dest = mirror / "registry.terraform.io" / "hashicorp" / name
        dest.mkdir(parents=True, exist_ok=True)
        (dest / archive).write_bytes(data)
        print(f"{name} {version} : {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
