"""Droits des rôles de connexion PostgreSQL de l'API et du worker.

Les autres tests se connectent en propriétaire ; ceux-ci rejouent les requêtes sous
`SET ROLE` pour vérifier les GRANT de la migration. Niveau de preuve : testé localement.
"""

from __future__ import annotations

import psycopg
import pytest

ALLOWED = {
    "rackloom_api": [
        "SELECT version_num FROM alembic_version",
        "SELECT id, ref, key_id FROM secrets",
        "SELECT id_hash FROM sessions",
        "SELECT count(*) FROM audit_log",
        "SELECT id, reason FROM environment_freezes",
        "UPDATE environment_freezes SET lifted_at = lifted_at WHERE false",
        "SELECT timezone FROM environment_calendars",
        "SELECT id FROM change_windows",
        "SELECT id, reason FROM calendar_freezes",
        "SELECT id, reviewed FROM catalog_source_pins",
        "SELECT environment_kind FROM template_promotions",
        "SELECT slug FROM ipam_pools",
        "SELECT state FROM ipam_reservations",
        "SELECT status FROM drift_scans",
        "SELECT kind FROM drift_findings",
        "SELECT rule_id FROM policy_exceptions",
        "SELECT role FROM temporary_grants",
        "SELECT reason FROM emergency_interventions",
        "SELECT user_id FROM emergency_allowlist",
        "SELECT max_concurrent FROM execution_quotas",
        "SELECT status FROM compatibility_matrix",
        "SELECT proof_kind FROM backup_proofs",
        "SELECT label FROM scim_tokens",
        "SELECT operation FROM scim_sync_events",
        "SELECT title FROM access_review_campaigns",
        "SELECT kind FROM access_review_items",
        "SELECT status FROM connector_credential_rotations",
        "SELECT slug FROM audit_export_destinations",
        "SELECT dedupe_key FROM audit_export_deliveries",
        "SELECT last_audit_id FROM audit_export_cursors",
        "SELECT alert_status FROM tls_certificate_records",
        "SELECT access_level FROM service_access_mappings",
        "SELECT state FROM service_access_requests",
        "SELECT idp_assignment_id FROM service_access_assignments",
        "SELECT fail_next FROM idp_fake_state",
        "SELECT composition_member FROM hosts",
        "SELECT node_count FROM dependency_graph_builds",
        "SELECT kind FROM dependency_nodes",
        "SELECT provenance FROM dependency_edges",
        "SELECT expires_on FROM deployment_leases",
        "SELECT new_expires_on FROM deployment_lease_renewals",
        "SELECT status FROM image_builds",
        "SELECT outcome FROM image_build_tests",
        "SELECT environment_kind FROM image_build_promotions",
        "SELECT state FROM vm_adoptions",
        "SELECT status FROM adoption_observations",
        "SELECT state_id FROM terraform_resource_claims",
        "SELECT fingerprint FROM ssh_cas",
        "SELECT serial FROM ssh_certificate_issues",
        "SELECT slug FROM execution_zones",
        "SELECT status FROM site_runners",
        "SELECT key_id FROM offline_bundle_trust_keys",
        "SELECT status FROM offline_bundles",
        "SELECT kind FROM offline_bundle_items",
        "SELECT outcome FROM offline_bundle_imports",
        "SELECT status FROM restore_exercises",
        "SELECT amount_minor FROM pricing_rates",
        "SELECT slug FROM probe_segments",
        "SELECT target_pct FROM availability_objectives",
        "SELECT probe_health FROM probe_results",
        "SELECT state FROM patch_campaigns",
        "SELECT wave_index FROM patch_campaign_hosts",
        "SELECT content_digest FROM software_advisory_imports",
        "SELECT advisory_id FROM software_advisories",
        "SELECT end_of_support FROM software_eol_products",
        "SELECT content_digest FROM software_inventory_exports",
        "SELECT digest FROM diagnostic_packs",
        "SELECT slug FROM compliance_profiles",
        "SELECT status FROM compliance_scans",
        "SELECT rule_id FROM compliance_findings",
        "SELECT slug FROM itsm_adapters",
        "SELECT external_key FROM itsm_tickets",
        "SELECT dedupe_key FROM itsm_deliveries",
        "SELECT outcome FROM itsm_inbound_events",
        "SELECT href FROM notifications",
        "SELECT status FROM telemetry_agents",
        "SELECT max_payload_bytes FROM telemetry_project_limits",
        "SELECT bytes_accepted FROM telemetry_usage_windows",
        "SELECT kind FROM telemetry_samples",
        "SELECT status FROM adapter_packages",
        "SELECT content_digest FROM adapter_trust_digests",
    ],
    "rackloom_worker": [
        "SELECT version_num FROM alembic_version",
        # ADR-0019 : purge des éléments des anciens instantanés en fin de collecte (`schedule.prune`).
        "DELETE FROM inventory_items WHERE false",
        "SELECT ciphertext FROM secrets",
        "SELECT id, user_id, revoked_at FROM sessions",
        "SELECT count(*) FROM audit_log",
        "SELECT id, reason FROM environment_freezes",
        "SELECT timezone FROM environment_calendars",
        "SELECT id FROM change_windows",
        "SELECT id, reason FROM calendar_freezes",
        "SELECT id, reviewed FROM catalog_source_pins",
        "SELECT environment_kind FROM template_promotions",
        "SELECT slug FROM ipam_pools",
        "SELECT state FROM ipam_reservations",
        "SELECT status FROM drift_scans",
        "SELECT kind FROM drift_findings",
        "SELECT rule_id FROM policy_exceptions",
        "SELECT role FROM temporary_grants",
        "SELECT reason FROM emergency_interventions",
        "SELECT user_id FROM emergency_allowlist",
        "SELECT max_concurrent FROM execution_quotas",
        "SELECT status FROM compatibility_matrix",
        "SELECT proof_kind FROM backup_proofs",
        "SELECT label FROM scim_tokens",
        "SELECT operation FROM scim_sync_events",
        "SELECT title FROM access_review_campaigns",
        "SELECT kind FROM access_review_items",
        "SELECT status FROM connector_credential_rotations",
        "SELECT slug FROM audit_export_destinations",
        "SELECT dedupe_key FROM audit_export_deliveries",
        "SELECT last_audit_id FROM audit_export_cursors",
        "SELECT alert_status FROM tls_certificate_records",
        "SELECT access_level FROM service_access_mappings",
        "SELECT state FROM service_access_requests",
        "SELECT idp_assignment_id FROM service_access_assignments",
        "SELECT fail_next FROM idp_fake_state",
        "SELECT composition_member FROM hosts",
        "SELECT node_count FROM dependency_graph_builds",
        "SELECT kind FROM dependency_nodes",
        "SELECT provenance FROM dependency_edges",
        "SELECT expires_on FROM deployment_leases",
        "SELECT new_expires_on FROM deployment_lease_renewals",
        "SELECT status FROM image_builds",
        "SELECT outcome FROM image_build_tests",
        "SELECT environment_kind FROM image_build_promotions",
        "SELECT state FROM vm_adoptions",
        "SELECT status FROM adoption_observations",
        "SELECT state_id FROM terraform_resource_claims",
        "SELECT fingerprint FROM ssh_cas",
        "SELECT serial FROM ssh_certificate_issues",
        "SELECT slug FROM execution_zones",
        "SELECT status FROM site_runners",
        "SELECT key_id FROM offline_bundle_trust_keys",
        "SELECT status FROM offline_bundles",
        "SELECT kind FROM offline_bundle_items",
        "SELECT outcome FROM offline_bundle_imports",
        "SELECT status FROM restore_exercises",
        "SELECT amount_minor FROM pricing_rates",
        "SELECT slug FROM probe_segments",
        "SELECT target_pct FROM availability_objectives",
        "SELECT probe_health FROM probe_results",
        "SELECT state FROM patch_campaigns",
        "SELECT wave_index FROM patch_campaign_hosts",
        "SELECT content_digest FROM software_advisory_imports",
        "SELECT advisory_id FROM software_advisories",
        "SELECT end_of_support FROM software_eol_products",
        "SELECT content_digest FROM software_inventory_exports",
        "SELECT digest FROM diagnostic_packs",
        "SELECT slug FROM compliance_profiles",
        "SELECT status FROM compliance_scans",
        "SELECT rule_id FROM compliance_findings",
        "SELECT slug FROM itsm_adapters",
        "SELECT external_key FROM itsm_tickets",
        "SELECT dedupe_key FROM itsm_deliveries",
        "SELECT outcome FROM itsm_inbound_events",
        "SELECT href FROM notifications",
        "SELECT status FROM telemetry_agents",
        "SELECT max_payload_bytes FROM telemetry_project_limits",
        "SELECT bytes_accepted FROM telemetry_usage_windows",
        "SELECT kind FROM telemetry_samples",
        "SELECT status FROM adapter_packages",
        "SELECT content_digest FROM adapter_trust_digests",
    ],
}

DENIED = {
    "rackloom_api": [
        "SELECT ciphertext FROM secrets",
        "UPDATE audit_log SET action = action",
        "DELETE FROM audit_log",
        "DELETE FROM secrets",
        "UPDATE alembic_version SET version_num = version_num",
        "DELETE FROM environment_freezes",
        "DELETE FROM change_windows",
        "DELETE FROM calendar_freezes",
    ],
    "rackloom_worker": [
        "SELECT id_hash FROM sessions",
        "SELECT csrf_hash FROM sessions",
        "SELECT * FROM login_attempts",
        "SELECT * FROM bootstrap_tokens",
        "SELECT * FROM idempotency_keys",
        "UPDATE audit_log SET action = action",
        "DELETE FROM audit_log",
        # Les lignes d'instantané (provenance) restent : seule la purge des éléments est permise.
        "DELETE FROM inventory_snapshots",
        "UPDATE alembic_version SET version_num = version_num",
        # Le worker lit le gel (R080) et le calendrier (R090) sans pouvoir les modifier.
        "INSERT INTO environment_freezes (id) VALUES (gen_random_uuid())",
        "UPDATE environment_freezes SET lifted_at = now()",
        "INSERT INTO change_windows (id) VALUES (gen_random_uuid())",
        "INSERT INTO calendar_freezes (id) VALUES (gen_random_uuid())",
        # F26 : le worker lit les exercices ; seule l'API (ou la CLI via migrator/owner) écrit.
        "INSERT INTO restore_exercises (id) VALUES (gen_random_uuid())",
        "UPDATE restore_exercises SET status = 'failed'",
        # F22 : le worker lit les dossiers ; seule l'API génère / télécharge.
        "INSERT INTO diagnostic_packs (id) VALUES (gen_random_uuid())",
    ],
}


def _run_as(conn: psycopg.Connection, role: str, query: str) -> None:
    with conn.transaction(force_rollback=True):
        conn.execute(f"SET LOCAL ROLE {role}")
        conn.execute(query)


@pytest.mark.parametrize(("role", "query"), [(r, q) for r, qs in ALLOWED.items() for q in qs])
def test_role_allowed(conn: psycopg.Connection, role: str, query: str) -> None:
    _run_as(conn, role, query)


@pytest.mark.parametrize(("role", "query"), [(r, q) for r, qs in DENIED.items() for q in qs])
def test_role_denied(conn: psycopg.Connection, role: str, query: str) -> None:
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        _run_as(conn, role, query)


def test_api_scelle_et_remplace_un_secret_sans_le_relire(conn: psycopg.Connection, tmp_path, monkeypatch) -> None:
    """Saisie d'un secret de connecteur par l'API (route admin) : création puis remplacement."""
    from rackloom import secrets, security
    from rackloom.config import get_settings

    security.generate_keys(tmp_path)
    monkeypatch.setenv("RACKLOOM_KEYS_DIR", str(tmp_path))
    get_settings.cache_clear()
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE rackloom_api")
        secrets.put(conn, "secret://connectors/test/password", b"premier")
        secrets.put(conn, "secret://connectors/test/password", b"second")
        assert secrets.exists(conn, "secret://connectors/test/password")
    get_settings.cache_clear()


def test_tables_verrouillees_par_le_code_accessibles_au_role_api(conn: psycopg.Connection) -> None:
    """SELECT … FOR UPDATE et LOCK TABLE exigent le droit UPDATE : sans lui, la requête échoue en production
    (les autres tests se connectent en propriétaire et ne le voient pas)."""
    import re
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src" / "rackloom"
    pattern = re.compile(r"FROM ([a-z_]+) [^\"\n]*FOR UPDATE|LOCK TABLE ([a-z_]+)")
    tables = {m.group(1) or m.group(2) for path in src.rglob("*.py") for m in pattern.finditer(path.read_text())}
    assert "changes" in tables
    missing = [
        t
        for t in sorted(tables)
        if not conn.execute("SELECT has_table_privilege('rackloom_api', %s, 'UPDATE') AS ok", (t,)).fetchone()["ok"]
    ]
    assert missing == []
