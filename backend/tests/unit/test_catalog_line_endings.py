"""Empreintes d'arbres de fichiers aux fins de ligne près (mise à jour d'une appliance construite sous Windows)."""

from __future__ import annotations

from pathlib import Path

from rackloom.canonical import file_tree_digest, file_tree_digests, file_tree_matches


def _tree(root: Path, files: dict[str, bytes]) -> Path:
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root


LF = {"main.tf": b'resource "x" "y" {\n  a = 1\n}\n', "tasks/main.yml": b"- name: t\n  debug: {}\n"}


def _crlf(files: dict[str, bytes]) -> dict[str, bytes]:
    return {k: v.replace(b"\n", b"\r\n") for k, v in files.items()}


def test_crlf_copy_is_recognised_both_ways(tmp_path: Path) -> None:
    lf = _tree(tmp_path / "lf", LF)
    crlf = _tree(tmp_path / "crlf", _crlf(LF))
    assert file_tree_digest(lf) != file_tree_digest(crlf)
    assert file_tree_matches(lf, ("**/*",), file_tree_digest(crlf))
    assert file_tree_matches(crlf, ("**/*",), file_tree_digest(lf))
    assert file_tree_digests(lf) == file_tree_digests(crlf)


def test_any_other_change_is_refused(tmp_path: Path) -> None:
    stored = file_tree_digest(_tree(tmp_path / "old", _crlf(LF)))
    changed = dict(LF, **{"main.tf": LF["main.tf"].replace(b"1", b"2")})
    assert not file_tree_matches(_tree(tmp_path / "new", changed), ("**/*",), stored)
    extra = dict(LF, **{"extra.tf": b"\n"})
    assert not file_tree_matches(_tree(tmp_path / "extra", extra), ("**/*",), stored)
    renamed = {"other.tf" if k == "main.tf" else k: v for k, v in LF.items()}
    assert not file_tree_matches(_tree(tmp_path / "renamed", renamed), ("**/*",), stored)
    assert not file_tree_matches(tmp_path / "old", ("**/*",), None)


def test_binary_files_are_compared_exactly(tmp_path: Path) -> None:
    binary = b"\x00\x01\n\x02"
    stored = file_tree_digest(_tree(tmp_path / "a", {"files/blob": binary.replace(b"\n", b"\r\n")}))
    assert not file_tree_matches(_tree(tmp_path / "b", {"files/blob": binary}), ("**/*",), stored)
