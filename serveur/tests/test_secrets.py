from rackloom.secrets import hasher_secret, secret_acceptable, secret_correspond


def test_secret_jamais_egal_au_hash() -> None:
    secret = "SecretAdmin-12"
    empreinte = hasher_secret(secret)
    assert secret not in empreinte
    assert secret_correspond(empreinte, secret)
    assert not secret_correspond(empreinte, "autre-secret-long")


def test_secret_trop_court_refuse() -> None:
    assert not secret_acceptable("court")
    assert secret_acceptable("SecretAdmin-12")
