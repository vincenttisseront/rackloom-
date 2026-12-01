"""Connecteur Ipnoria : contrat de l'adaptateur, client HTTPS, idempotence, résultat incertain.

Niveau de preuve : testé localement contre un faux serveur HTTPS qui reproduit le contrat de l'API
d'intégration d'Ipnoria. Ipnoria réel : non vérifié.
"""

from __future__ import annotations

import socket
from pathlib import Path

import pytest

from rackloom.connectors import MATRIX, contract, ipnoria
from rackloom.connectors.ipnoria import Alias, InvalidRequest, IpnoriaClient, RegistrationRequest
from rackloom.errors import ApiError
from support.ipnoria_http import ipnoria_https_server

REQ = RegistrationRequest(
    hostname="web01",
    zone="lab.example.test",
    ip="192.0.2.10",
    aliases=(Alias("www"), Alias("api.apps.example.test", 120)),
    ttl=300,
    comment="déploiement de test",
)


def client(srv: dict[str, object], **kw: object) -> IpnoriaClient:
    return IpnoriaClient(
        base_url=str(srv["url"]),
        token=str(srv["token"]),
        ca_pem=str(srv["ca_pem"]),
        timeout=3.0,
        **kw,  # type: ignore[arg-type]
    )


# --- contrat de l'adaptateur -------------------------------------------------------------


def test_descripteur_passe_la_suite() -> None:
    issues = contract.validate_descriptor(ipnoria.DESCRIPTOR)
    assert not issues, issues
    caps = ipnoria.DESCRIPTOR.capabilities
    assert caps["execute"].available and caps["execute"].mode == "real"
    assert caps["cancel"].available is False  # pas d'annulation promise
    assert caps["inventory"].available is False  # Rackloom ne copie pas l'inventaire d'Ipnoria
    assert ipnoria.DESCRIPTOR.network.allow_user_supplied_url is False
    assert ipnoria.DESCRIPTOR.network.require_hostname_verify is True


def test_instance_refuse_secret_et_hors_perimetre() -> None:
    assert not contract.validate_adapter_instance(ipnoria.IpnoriaAdapter())


def test_matrice_affiche_ecriture_reelle_et_non_verifiee() -> None:
    assert MATRIX["ipnoria"]["execute"]["available"] is True
    assert MATRIX["ipnoria"]["cancel"]["available"] is False


def test_configuration_https_seulement_sans_secret() -> None:
    adapter = ipnoria.IpnoriaAdapter()
    assert adapter.validate_config({"url": "https://ipnoria.example.test:8443/"}) == {
        "url": "https://ipnoria.example.test:8443"
    }
    for bad in (
        {"url": "http://ipnoria.example.test"},
        {"url": "https://u:p@ipnoria.example.test"},
        {"url": "https://x/api"},
    ):
        with pytest.raises(ApiError) as exc:
            adapter.validate_config(bad)
        assert exc.value.code == "invalid_config"
    with pytest.raises(ApiError) as exc:
        adapter.validate_config({"url": "https://ipnoria.example.test", "token": "ddi_x"})
    assert exc.value.code == "secret_in_config"
    with pytest.raises(ApiError):
        adapter.validate_config({"url": "https://ipnoria.example.test", "verify_tls": False})  # aucun champ inconnu


# --- demande : validation pure, rien ne part si elle est invalide ------------------------


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"hostname": "web 01"}, "invalid_hostname"),
        ({"hostname": "web01.lab"}, "invalid_hostname"),
        ({"zone": "pas_une_zone"}, "invalid_zone"),
        ({"ip": "192.0.2.999"}, "invalid_ip"),
        ({"aliases": (Alias("*.lab.example.test"),)}, "invalid_alias"),
        ({"aliases": (Alias("a"), Alias("A"))}, "alias_duplicate"),
        ({"aliases": (Alias("web01"),)}, "alias_is_host"),
        ({"aliases": tuple(Alias(f"a{i}") for i in range(33))}, "too_many_aliases"),
        ({"ttl": -1}, "invalid_ttl"),
        ({"comment": "x" * 201}, "invalid_comment"),
    ],
)
def test_demande_invalide_n_est_jamais_envoyee(tmp_path: Path, change: dict[str, object], code: str) -> None:
    bad = _with(REQ, change)
    with ipnoria_https_server(tmp_path) as srv:
        with pytest.raises(InvalidRequest) as exc:
            client(srv).register("rackloom.chg1.web01", bad)
        assert exc.value.code == code
        assert srv["fake"].log == []


def _with(req: RegistrationRequest, change: dict[str, object]) -> RegistrationRequest:
    data = {f: getattr(req, f) for f in ("hostname", "zone", "ip", "aliases", "ttl", "comment")}
    data.update(change)
    return RegistrationRequest(**data)  # type: ignore[arg-type]


def test_corps_normalise_et_strict() -> None:
    body = _with(REQ, {"hostname": " WEB01 ", "zone": "LAB.example.test."}).body(confirm=True)
    assert body == {
        "hostname": "web01",
        "zone": "lab.example.test",
        "ip": "192.0.2.10",
        "aliases": [{"name": "www"}, {"name": "api.apps.example.test", "ttl": 120}],
        "confirm": True,
        "ttl": 300,
        "comment": "déploiement de test",
    }


def test_reference_stable_et_valide() -> None:
    assert ipnoria.external_ref("0191-abc", "Web01") == "rackloom.0191-abc.web01"
    assert ipnoria.external_ref("0191-abc", "web01") == ipnoria.external_ref("0191-abc", "WEB01")
    with pytest.raises(InvalidRequest):
        ipnoria.external_ref("../x", "web01")
    with pytest.raises(InvalidRequest):
        IpnoriaClient._reg_path("a/b")


# --- client contre le faux serveur HTTPS ---------------------------------------------------


def test_enregistrement_complet_puis_rejeu_identique(tmp_path: Path) -> None:
    ref = "rackloom.chg1.web01"
    with ipnoria_https_server(tmp_path) as srv:
        first = client(srv).register(ref, REQ)
        assert first.status == "registered" and first.wrote and not first.replayed
        assert first.http_status == 201 and first.dns_state == "pending_deploy"  # confirmé n'est pas résolu
        reg = first.registration or {}
        assert reg["host"]["fqdn"] == "web01.lab.example.test"
        assert [r["type"] for r in reg["records"]] == ["A", "CNAME", "CNAME"]
        again = client(srv).register(ref, REQ)
        assert again.status == "registered" and again.replayed and again.http_status == 200
        assert len(srv["fake"].refs) == 1
        assert srv["fake"].log[0]["auth"] == f"Bearer {srv['token']}"
        assert srv["fake"].log[0]["body"]["confirm"] is True


def test_reserver_puis_confirmer_puis_alias(tmp_path: Path) -> None:
    ref = "rackloom.chg2.db01"
    req = _with(REQ, {"hostname": "db01", "ip": "192.0.2.11", "aliases": (Alias("sql"),)})
    with ipnoria_https_server(tmp_path) as srv:
        c = client(srv)
        res = c.register(ref, req, confirm=False)
        assert res.status == "reserved" and res.dns_state == "not_published"
        assert c.confirm(ref).status == "registered"
        more = c.add_aliases(ref, (Alias("cache"),))
        assert (
            more.status == "registered"
            and more.extra == {}
            and "cache.lab.example.test" in {a["fqdn"] for a in (more.registration or {})["aliases"]}
        )


def test_conflits_et_refus_sont_distincts_et_n_ecrivent_rien(tmp_path: Path) -> None:
    with ipnoria_https_server(tmp_path) as srv:
        fake = srv["fake"]
        fake.taken_names.add("web01.lab.example.test")
        taken = client(srv).register("rackloom.chg3.web01", REQ)
        assert (taken.status, taken.code, taken.http_status) == ("conflict", "name_taken", 409)
        assert taken.problems and taken.problems[0]["field"] == "hostname" and not taken.wrote
        assert client(srv).register("rackloom.chg3.web02", _with(REQ, {"hostname": "web02"})).status == "registered"
        other = client(srv).register("rackloom.chg3.web02", _with(REQ, {"hostname": "web03", "ip": "192.0.2.77"}))
        assert (other.status, other.code) == ("conflict", "ref_conflict")  # autre demande, même référence
        zone = client(srv).register(
            "rackloom.chg3.web04", _with(REQ, {"hostname": "web04", "zone": "hors.example.test"})
        )
        assert (zone.status, zone.code, zone.http_status) == ("rejected", "zone_not_allowed", 403)
        assert len(fake.refs) == 1


def test_jeton_refuse_limite_de_debit_et_reseau(tmp_path: Path) -> None:
    with ipnoria_https_server(tmp_path, rate_limit=1) as srv:
        bad = IpnoriaClient(base_url=str(srv["url"]), token="ddi_" + "Z" * 28, ca_pem=str(srv["ca_pem"]))
        denied = bad.capabilities()
        assert (denied.status, denied.http_status) == ("unauthorized", 401)
        assert "Z" * 28 not in repr(denied) and "Z" * 28 not in repr(bad)
        limited = client(srv).register("rackloom.chg4.web01", REQ)
        assert (limited.status, limited.code, limited.retry_after) == ("rejected", "rate_limited", 7)
        assert not limited.wrote and not srv["fake"].refs
    with socket.socket() as s:  # port fermé : rien n'est parti
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    dead = IpnoriaClient(base_url=f"https://localhost:{port}", token="ddi_" + "A" * 28)
    assert dead.register("rackloom.chg4.web01", REQ).status == "unreachable"
    assert dead.get("rackloom.chg4.web01").status == "unreachable"


def test_tls_toujours_verifie(tmp_path: Path) -> None:
    with ipnoria_https_server(tmp_path) as srv:
        no_ca = IpnoriaClient(base_url=str(srv["url"]), token=str(srv["token"]), timeout=3.0)
        out = no_ca.register("rackloom.chg5.web01", REQ)
        assert (out.status, out.code) == ("tls_untrusted", "tls_untrusted")
        assert srv["fake"].log == []  # la requête, et donc le jeton, n'est jamais partie
        with pytest.raises(TypeError):
            IpnoriaClient(base_url=str(srv["url"]), token=str(srv["token"]), verify=False)  # type: ignore[call-arg]


# --- résultat incertain : jamais un succès, jamais un échec, relire avant tout -------------


def test_reponse_perdue_apres_ecriture_est_incertaine_puis_reconciliee(tmp_path: Path) -> None:
    ref = "rackloom.chg6.web01"
    with ipnoria_https_server(tmp_path) as srv:
        fake = srv["fake"]
        fake.fail_mode = "drop_after_store"
        out = client(srv).register(ref, REQ)
        assert out.status == "uncertain" and not out.wrote and out.code == "no_response"
        assert ref in fake.refs  # l'écriture a bien eu lieu : c'est pourquoi on ne conclut pas à un échec
        fake.fail_mode = None
        read = client(srv).get(ref)
        assert read.status == "registered" and ipnoria.mismatch(REQ, read.registration or {}) is None


def test_requete_perdue_avant_ecriture_la_relecture_dit_rien_cree(tmp_path: Path) -> None:
    ref = "rackloom.chg7.web01"
    with ipnoria_https_server(tmp_path) as srv:
        fake = srv["fake"]
        fake.fail_mode = "drop_before_store"
        assert client(srv).register(ref, REQ).status == "uncertain"
        fake.fail_mode = None
        read = client(srv).get(ref)
        assert (read.status, read.code, read.http_status) == ("rejected", "not_found", 404)


@pytest.mark.parametrize("mode", ["http500_after_store", "bad_json"])
def test_5xx_et_corps_illisible_sont_incertains(tmp_path: Path, mode: str) -> None:
    with ipnoria_https_server(tmp_path) as srv:
        srv["fake"].fail_mode = mode
        out = client(srv).register("rackloom.chg8.web01", REQ)
        assert out.status == "uncertain" and not out.wrote


def test_reponse_qui_decrit_autre_chose_n_est_pas_un_succes(tmp_path: Path) -> None:
    with ipnoria_https_server(tmp_path) as srv:
        srv["fake"].fail_mode = "wrong_ip"
        out = client(srv).register("rackloom.chg9.web01", REQ)
        assert (out.status, out.code) == ("uncertain", "response_mismatch") and "adresse" in out.message


def test_liberation_seulement_avant_confirmation(tmp_path: Path) -> None:
    with ipnoria_https_server(tmp_path) as srv:
        c = client(srv)
        c.register("rackloom.chg10.a", _with(REQ, {"hostname": "a01", "ip": "192.0.2.21"}), confirm=False)
        assert c.release("rackloom.chg10.a").status == "released"
        c.register("rackloom.chg10.b", _with(REQ, {"hostname": "b01", "ip": "192.0.2.22"}))
        held = c.release("rackloom.chg10.b")
        assert (held.status, held.code) == (
            "conflict",
            "registration_confirmed",
        )  # un enregistrement servi ne se retire pas d'ici


def test_apercu_et_capacites_ne_ecrivent_rien(tmp_path: Path) -> None:
    with ipnoria_https_server(tmp_path) as srv:
        c = client(srv)
        caps = c.capabilities()
        assert caps.status == "ok" and caps.document and caps.document["apiVersion"] == 1
        plan = c.preview(REQ)
        assert plan.status == "ok" and plan.document and plan.document["written"] is False
        assert srv["fake"].refs == {}


def test_evenement_publiable_sans_jeton_ni_url(tmp_path: Path) -> None:
    with ipnoria_https_server(tmp_path) as srv:
        out = client(srv).register("rackloom.chg11.web01", REQ)
        event = out.as_event()
        text = repr(event)
        assert str(srv["token"]) not in text and str(srv["url"]) not in text and "127.0.0.1" not in text
        assert (
            event["status"] == "registered"
            and event["fqdn"] == "web01.lab.example.test"
            and event["dns_state"] == "pending_deploy"
        )


def test_jeton_mal_forme_refuse_avant_tout_en_tete() -> None:
    for token in ("", "ddi_court", "ddi_" + "A" * 28 + "\r\nX-Evil: 1", "pas-un-jeton " + "A" * 30):
        with pytest.raises(InvalidRequest):
            IpnoriaClient(base_url="https://ipnoria.example.test", token=token)
    with pytest.raises(Exception):  # noqa: B017,PT011 — http refusé par la validation de configuration
        IpnoriaClient(base_url="http://ipnoria.example.test", token="ddi_" + "A" * 28)
