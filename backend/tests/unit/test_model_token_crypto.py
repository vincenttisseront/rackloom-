"""ADR-0015 : chiffrement du jeton d'accès de l'Ollama externe (sans base)."""

from __future__ import annotations

from uuid import uuid4

import pytest

from rackloom import model_token, security
from rackloom.config import get_settings


@pytest.fixture
def keys(tmp_path, monkeypatch):
    security.generate_keys(tmp_path)
    monkeypatch.setenv("RACKLOOM_KEYS_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_aller_retour_et_lie_au_connecteur(keys):
    cid = uuid4()
    blob = model_token.encrypt(cid, "tok-lab-0123")
    assert blob.startswith(b"RLM1") and b"tok-lab-0123" not in blob
    assert model_token.decrypt(cid, blob) == "tok-lab-0123"
    # Recopié sur un autre connecteur, le chiffré ne s'ouvre pas.
    with pytest.raises(Exception):  # noqa: B017, PT011
        model_token.decrypt(uuid4(), blob)


def test_cle_distincte_et_creee_par_keys_init(keys):
    assert (keys / "model-token.key").stat().st_mode & 0o777 == 0o600
    assert security.load_key(keys, "model-token") != security.load_key(keys, "oidc-client")


def test_en_tete():
    assert model_token.auth_headers(None) == {}
    assert model_token.auth_headers("abc") == {"Authorization": "Bearer abc"}
