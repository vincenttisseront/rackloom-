"""JSON canonique (RFC 8785, sous-ensemble) et empreintes SHA-256.

Les documents canonisés ne contiennent que des chaînes, entiers, booléens, null,
listes et objets : les flottants sont refusés pour éviter toute ambiguïté de sérialisation.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def _check(value: Any, path: str = "") -> None:
    if isinstance(value, float):
        raise ValueError(f"flottant interdit dans un document canonique : {path or '/'}")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"clé non textuelle : {path}/{key!r}")
            _check(item, f"{path}/{key}")
    elif isinstance(value, list | tuple):
        for index, item in enumerate(value):
            _check(item, f"{path}/{index}")


def canonical_json(value: Any) -> bytes:
    _check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(value: Any) -> str:
    return sha256_hex(canonical_json(value))


def _tree_entries(root, patterns: tuple[str, ...]) -> list[tuple[str, bytes]]:
    from pathlib import Path

    root = Path(root)
    entries = []
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            if path.is_file() and ".terraform" not in path.parts and "__pycache__" not in path.parts:
                entries.append((path.relative_to(root).as_posix(), path.read_bytes()))
    entries.sort()
    return entries


def _digest_entries(entries: list[tuple[str, bytes]]) -> str:
    return digest([[name, sha256_hex(data)] for name, data in entries])


def file_tree_digest(root, patterns: tuple[str, ...] = ("**/*",)) -> str:
    """Empreinte d'un arbre de fichiers : chemins relatifs triés et SHA-256 de chaque contenu."""
    return _digest_entries(_tree_entries(root, patterns))


def _is_text(data: bytes) -> bool:
    # Même heuristique que Git (core.autocrlf) : pas d'octet nul dans les 8000 premiers octets.
    return b"\0" not in data[:8000]


def file_tree_digests(root, patterns: tuple[str, ...] = ("**/*",)) -> set[str]:
    """Empreintes reconnues pour un même arbre : octets exacts, puis fichiers texte en LF, puis en CRLF.

    Une version chargée depuis une copie de travail Windows (core.autocrlf) a été enregistrée
    avec l'empreinte CRLF ; le même contenu livré en LF doit être reconnu comme identique.
    Seules les fins de ligne des fichiers texte varient : tout autre octet modifié change
    les trois empreintes.
    """
    entries = _tree_entries(root, patterns)
    lf = [(n, d.replace(b"\r\n", b"\n") if _is_text(d) else d) for n, d in entries]
    crlf = [(n, d.replace(b"\n", b"\r\n") if _is_text(d) else d) for n, d in lf]
    return {_digest_entries(entries), _digest_entries(lf), _digest_entries(crlf)}


def file_tree_matches(root, patterns: tuple[str, ...], expected: str | None) -> bool:
    """Vrai si l'arbre a le contenu enregistré sous `expected`, aux fins de ligne près."""
    return expected is not None and expected in file_tree_digests(root, patterns)
