"""Comprehensive backend tests covering Auth, RBAC, AES-GCM, Hashing, Custody, Audit Chain, Reports, and Validation."""

import hashlib
import json
from pathlib import Path

from models.audit import AuditLog
from models.evidence import EvidenceItem
from services.crypto_storage import decrypt_evidence_in_memory


def _login(client, username: str, password: str = "DemoPass#2026") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_sample_case(
    client, headers: dict[str, str], case_number: str = "CASE-TEST-001"
) -> dict:
    resp = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "case_number": case_number,
            "title": "Synthetic Phishing Incident",
            "description": "Controlled lab scenario for EvidenceChain verification.",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _register_sample_evidence(
    client,
    headers: dict[str, str],
    case_id: str,
    filename: str = "sample_log.txt",
    content: bytes = b"2026-12-14T10:00:00Z INFO Synthetic forensic log entry\n",
) -> dict:
    resp = client.post(
        "/api/v1/evidence",
        headers=headers,
        data={
            "case_id": case_id,
            "description": "Extracted synthetic server log",
            "source_device": "Lab-VM-01",
            "acquisition_method": "Logical Copy",
            "acquisition_location": "Namal InfoSec Lab",
        },
        files={"file": (filename, content, "text/plain")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_auth_register_login_and_lockout(isolated_env):
    client = isolated_env["client"]

    # Public registration creates least-privilege AUDITOR and stores Argon2 hash (not plaintext)
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "username": "new_auditor",
            "email": "new_auditor@example.com",
            "full_name": "New Auditor",
            "password": "StrongPassword!2026",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["role"] == "AUDITOR"
    assert "password_hash" not in reg.json()

    # Unauthenticated access returns 401
    assert client.get("/api/v1/cases").status_code == 401

    # Repeated failed logins trigger lockout (MAX_FAILED_LOGINS=3 in fixture)
    for _ in range(2):
        bad = client.post(
            "/api/v1/auth/login", json={"username": "new_auditor", "password": "WrongPassword"}
        )
        assert bad.status_code == 401
    locked = client.post(
        "/api/v1/auth/login", json={"username": "new_auditor", "password": "WrongPassword"}
    )
    assert locked.status_code == 429

    # Even correct password is blocked while locked
    blocked = client.post(
        "/api/v1/auth/login", json={"username": "new_auditor", "password": "StrongPassword!2026"}
    )
    assert blocked.status_code == 429


def test_rbac_permissions_and_denied_audit_logging(isolated_env):
    client = isolated_env["client"]
    db = isolated_env["db"]

    investigator_h = _login(client, "investigator_demo")
    auditor_h = _login(client, "auditor_demo")
    analyst_h = _login(client, "analyst_demo")

    # Auditor cannot create cases (403)
    denied_case = client.post(
        "/api/v1/cases",
        headers=auditor_h,
        json={"case_number": "CASE-DENIED", "title": "Should Fail"},
    )
    assert denied_case.status_code == 403

    # Investigator creates case & registers evidence
    case = _create_sample_case(client, investigator_h)
    ev = _register_sample_evidence(client, investigator_h, case["id"])

    # Auditor cannot transfer custody or download raw working copy (403)
    custodian_id = str(isolated_env["users"]["EVIDENCE_CUSTODIAN"].id)
    assert (
        client.post(
            f"/api/v1/evidence/{ev['id']}/transfer",
            headers=auditor_h,
            json={"to_user_id": custodian_id, "reason": "Unauthorized transfer"},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/evidence/{ev['id']}/download", headers=auditor_h).status_code == 403

    # Analyst cannot transfer custody (403), but CAN log examination (201)
    assert (
        client.post(
            f"/api/v1/evidence/{ev['id']}/transfer",
            headers=analyst_h,
            json={"to_user_id": custodian_id, "reason": "Analyst transfer"},
        ).status_code
        == 403
    )
    exam = client.post(
        f"/api/v1/evidence/{ev['id']}/examine",
        headers=analyst_h,
        json={
            "tool_name": "StringsInspector",
            "tool_version": "1.2",
            "findings": "Clean synthetic log.",
        },
    )
    assert exam.status_code == 201

    # Auditor CAN view and verify integrity
    assert client.get(f"/api/v1/evidence/{ev['id']}", headers=auditor_h).status_code == 200
    assert client.post(f"/api/v1/evidence/{ev['id']}/verify", headers=auditor_h).status_code == 200

    # Denied attempts were logged in audit_log
    denied_logs = db.query(AuditLog).filter(AuditLog.action == "ACCESS_DENIED").all()
    assert len(denied_logs) >= 4


def test_registration_hashing_and_aes_gcm_round_trip(isolated_env):
    client = isolated_env["client"]
    db = isolated_env["db"]
    storage_dir: Path = isolated_env["storage_dir"]

    custodian_h = _login(client, "custodian_demo")
    case = _create_sample_case(client, custodian_h)

    payload_bytes = b"SYNTHETIC_BINARY_EVIDENCE_PAYLOAD_SECRET_TEXT_1234567890"
    expected_sha256 = hashlib.sha256(payload_bytes).hexdigest()
    expected_sha512 = hashlib.sha512(payload_bytes).hexdigest()

    ev = _register_sample_evidence(
        client, custodian_h, case["id"], "secret_artifact.bin", payload_bytes
    )
    assert ev["sha256_hash"] == expected_sha256
    assert ev["sha512_hash"] == expected_sha512
    assert ev["encryption_algorithm"] == "AES-256-GCM"

    # Stored file on disk MUST NOT contain plaintext
    row = db.query(EvidenceItem).filter(EvidenceItem.evidence_code == ev["evidence_code"]).one()
    enc_path = storage_dir / row.encrypted_file_path
    assert enc_path.exists()
    ciphertext_on_disk = enc_path.read_bytes()
    assert b"SYNTHETIC_BINARY_EVIDENCE_PAYLOAD" not in ciphertext_on_disk

    # In-memory decryption round trip recovers exact bytes
    recovered = decrypt_evidence_in_memory(
        encrypted_file_path=row.encrypted_file_path,
        nonce_hex=row.encryption_nonce,
        evidence_id=str(row.id),
    )
    assert recovered == payload_bytes

    # Working copy download matches exact bytes
    dl = client.get(f"/api/v1/evidence/{ev['id']}/download", headers=custodian_h)
    assert dl.status_code == 200
    assert dl.content == payload_bytes


def test_tampered_ciphertext_rejected_and_candidate_mismatch_detected(isolated_env):
    client = isolated_env["client"]
    admin_h = _login(client, "admin_demo")
    custodian_h = _login(client, "custodian_demo")
    auditor_h = _login(client, "auditor_demo")

    case = _create_sample_case(client, custodian_h)
    original = b"Original evidence content for integrity check."
    ev = _register_sample_evidence(client, custodian_h, case["id"], "doc.txt", original)

    # Candidate copy matching original -> MATCH
    cand_ok = client.post(
        f"/api/v1/evidence/{ev['id']}/verify-copy",
        headers=auditor_h,
        files={"file": ("copy.txt", original, "text/plain")},
    )
    assert cand_ok.status_code == 200
    assert cand_ok.json()["status"] == "MATCH"
    assert cand_ok.json()["match"] is True

    # Candidate copy modified by 1 byte -> MISMATCH
    altered = b"Original evidence content for integrity check!"
    cand_bad = client.post(
        f"/api/v1/evidence/{ev['id']}/verify-copy",
        headers=auditor_h,
        files={"file": ("altered.txt", altered, "text/plain")},
    )
    assert cand_bad.status_code == 200
    assert cand_bad.json()["status"] == "MISMATCH"
    assert cand_bad.json()["match"] is False
    assert cand_bad.json()["expected_sha256"] != cand_bad.json()["computed_sha256"]

    # Corrupt stored encrypted file via DEMO ONLY endpoint -> GCM_AUTH_FAILED & download blocked (409)
    corrupt = client.post(f"/api/v1/demo/corrupt-evidence/{ev['id']}", headers=admin_h)
    assert corrupt.status_code == 200
    assert corrupt.json()["demo_only"] is True

    verify_corrupt = client.post(f"/api/v1/evidence/{ev['id']}/verify", headers=auditor_h)
    assert verify_corrupt.status_code == 200
    assert verify_corrupt.json()["status"] == "GCM_AUTH_FAILED"
    assert verify_corrupt.json()["gcm_authenticated"] is False
    assert verify_corrupt.json()["match"] is False

    dl_corrupt = client.get(f"/api/v1/evidence/{ev['id']}/download", headers=custodian_h)
    assert dl_corrupt.status_code == 409


def test_custody_event_chronological_ordering(isolated_env):
    client = isolated_env["client"]
    custodian_h = _login(client, "custodian_demo")
    analyst_h = _login(client, "analyst_demo")
    analyst_id = str(isolated_env["users"]["ANALYST"].id)

    case = _create_sample_case(client, custodian_h)
    ev = _register_sample_evidence(client, custodian_h, case["id"])

    # Transfer to analyst
    tr = client.post(
        f"/api/v1/evidence/{ev['id']}/transfer",
        headers=custodian_h,
        json={"to_user_id": analyst_id, "reason": "Lab malware triage"},
    )
    assert tr.status_code == 201

    # Access & Examine
    acc = client.post(
        f"/api/v1/evidence/{ev['id']}/access",
        headers=analyst_h,
        json={"event_type": "ACCESSED", "reason": "Opened working copy in sandbox"},
    )
    assert acc.status_code == 201

    ex = client.post(
        f"/api/v1/evidence/{ev['id']}/examine",
        headers=analyst_h,
        json={"tool_name": "CyberChef", "findings": "Decoded base64 IOC string"},
    )
    assert ex.status_code == 201

    ver = client.post(f"/api/v1/evidence/{ev['id']}/verify", headers=analyst_h)
    assert ver.status_code == 200

    timeline = client.get(f"/api/v1/evidence/{ev['id']}/custody", headers=custodian_h)
    assert timeline.status_code == 200
    events = timeline.json()
    assert [e["sequence_number"] for e in events] == [1, 2, 3, 4, 5]
    assert [e["event_type"] for e in events] == [
        "ACQUIRED",
        "TRANSFERRED",
        "ACCESSED",
        "EXAMINED",
        "VERIFIED",
    ]


def test_audit_hash_chain_valid_and_detects_exact_tampered_index(isolated_env):
    client = isolated_env["client"]
    admin_h = _login(client, "admin_demo")
    investigator_h = _login(client, "investigator_demo")

    case = _create_sample_case(client, investigator_h)
    _register_sample_evidence(client, investigator_h, case["id"])

    # Chain should be completely VALID initially
    valid_res = client.get("/api/v1/audit/verify", headers=admin_h)
    assert valid_res.status_code == 200
    valid_body = valid_res.json()
    assert valid_body["valid"] is True
    assert valid_body["status"] == "VALID"
    assert valid_body["total_entries"] >= 3
    assert valid_body["first_broken_index"] is None

    # DEMO ONLY: tamper specifically with sequence_index = 2
    tamper_res = client.post(
        "/api/v1/demo/tamper-audit",
        headers=admin_h,
        json={"sequence_index": 2, "tamper_note": "Altered for CSC-252 demo"},
    )
    assert tamper_res.status_code == 200
    assert tamper_res.json()["tampered_sequence_index"] == 2

    # Verify audit chain MUST report BROKEN at exact index 2
    broken_res = client.get("/api/v1/audit/verify", headers=admin_h)
    assert broken_res.status_code == 200
    broken_body = broken_res.json()
    assert broken_body["valid"] is False
    assert broken_body["status"] == "BROKEN"
    assert broken_body["first_broken_index"] == 2
    assert "SHA-256 hash mismatch" in broken_body["failure_reason"]


def test_report_generation_pdf_and_json(isolated_env):
    client = isolated_env["client"]
    investigator_h = _login(client, "investigator_demo")
    auditor_h = _login(client, "auditor_demo")

    case = _create_sample_case(client, investigator_h)
    ev = _register_sample_evidence(client, investigator_h, case["id"])

    json_resp = client.get(f"/api/v1/reports/evidence/{ev['id']}?format=JSON", headers=auditor_h)
    assert json_resp.status_code == 200
    report_obj = json.loads(json_resp.text)
    assert len(report_obj["report_sha256"]) == 64
    assert report_obj["integrity_verification"]["status"] == "MATCH"
    assert report_obj["audit_chain_verification"]["status"] == "VALID"
    assert len(report_obj["custody_timeline"]) >= 1

    pdf_resp = client.get(f"/api/v1/reports/evidence/{ev['id']}?format=PDF", headers=auditor_h)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")

    case_pdf = client.get(f"/api/v1/reports/case/{case['id']}?format=PDF", headers=auditor_h)
    assert case_pdf.status_code == 200
    assert case_pdf.content.startswith(b"%PDF")


def test_input_validation_rejects_bad_uploads_and_traversal(isolated_env):
    client = isolated_env["client"]
    investigator_h = _login(client, "investigator_demo")
    case = _create_sample_case(client, investigator_h)

    # Disallowed extension (.exe)
    bad_ext = client.post(
        "/api/v1/evidence",
        headers=investigator_h,
        data={
            "case_id": case["id"],
            "description": "Disallowed executable test",
            "source_device": "Lab-VM",
            "acquisition_method": "Copy",
            "acquisition_location": "Lab",
        },
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Empty file rejected
    empty_file = client.post(
        "/api/v1/evidence",
        headers=investigator_h,
        data={
            "case_id": case["id"],
            "description": "Empty file test",
            "source_device": "Lab-VM",
            "acquisition_method": "Copy",
            "acquisition_location": "Lab",
        },
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_file.status_code == 400

    # Path traversal filename is sanitized safely (not written outside storage_dir)
    traversal = client.post(
        "/api/v1/evidence",
        headers=investigator_h,
        data={
            "case_id": case["id"],
            "description": "Path traversal filename sanitization check",
            "source_device": "Lab-VM",
            "acquisition_method": "Copy",
            "acquisition_location": "Lab",
        },
        files={"file": ("../../etc/passwd.txt", b"harmless text", "text/plain")},
    )
    assert traversal.status_code == 201
    assert traversal.json()["original_filename"] == "passwd.txt"


def test_immutability_and_no_overwrite_endpoints_exist(isolated_env):
    client = isolated_env["client"]
    admin_h = _login(client, "admin_demo")
    case = _create_sample_case(client, admin_h)
    ev = _register_sample_evidence(client, admin_h, case["id"])

    # No PUT/PATCH/DELETE endpoints exist for audit_log, custody_events, or evidence content
    assert client.delete("/api/v1/audit", headers=admin_h).status_code in (404, 405)
    assert client.put(f"/api/v1/evidence/{ev['id']}", headers=admin_h, json={}).status_code in (
        404,
        405,
    )
    assert client.delete(f"/api/v1/evidence/{ev['id']}", headers=admin_h).status_code in (404, 405)
    assert client.delete(f"/api/v1/evidence/{ev['id']}/custody", headers=admin_h).status_code in (
        404,
        405,
    )


def test_auth_sliding_window_rate_limiting(isolated_env):
    from core.rate_limit import auth_rate_limiter

    client = isolated_env["client"]
    auth_rate_limiter.reset()
    # Trigger 30 requests (the configured per-minute window), 31st must return 429
    for _ in range(30):
        resp = client.post(
            "/api/v1/auth/login", json={"username": "nonexistent_user", "password": "bad"}
        )
        assert resp.status_code == 401
    limited = client.post(
        "/api/v1/auth/login", json={"username": "nonexistent_user", "password": "bad"}
    )
    assert limited.status_code == 429
    auth_rate_limiter.reset()


def test_pending_and_candidate_results_do_not_change_stored_status(isolated_env):
    client = isolated_env["client"]
    auth = _login(client, "investigator_demo")
    case = _create_sample_case(client, auth)
    ev = _register_sample_evidence(client, auth, case["id"])
    url = "/api/v1/evidence/" + ev["id"]
    assert ev["last_verified_at"] is None
    assert ev["last_verification_status"] is None
    stats = client.get("/api/v1/dashboard/stats", headers=auth).json()
    assert stats["integrity_summary"]["UNVERIFIED"] == 1
    assert len(stats["activity"]) == 30
    assert stats["activity"][-1]["evidence"] == 1
    r = client.post(url + "/verify-copy", headers=auth, files={"file": ("change.txt", b"Changed")})
    assert r.json()["status"] == "MISMATCH"
    assert client.get(url, headers=auth).json()["last_verified_at"] is None
    assert client.post(url + "/verify", headers=auth).json()["match"]
    stats = client.get("/api/v1/dashboard/stats", headers=auth).json()
    assert stats["integrity_summary"]["MATCH"] == 1
    assert stats["counts"]["checks"] == 2
    assert stats["activity"][-1]["events"] == 3
    events = client.get("/api/v1/dashboard/custody", headers=auth).json()
    assert [row["sequence_number"] for row in events] == [3, 2, 1]
    assert events[0]["evidence_id"] == ev["id"]
    last = client.get("/api/v1/audit/verify", headers=auth).json()["blocks"][-1]
    entry = client.get("/api/v1/audit/entries/" + last["id"], headers=auth)
    assert entry.json()["entry_hash"] == last["entry_hash"]


def test_lab_controls_and_report_text(isolated_env, monkeypatch):
    from core.config import get_settings

    client = isolated_env["client"]
    auth = _login(client, "admin_demo")
    monkeypatch.setenv("ALLOW_SELF_REGISTRATION", "false")
    monkeypatch.setenv("ALLOW_DEMO_TAMPER", "false")
    get_settings.cache_clear()
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "username": "sample",
                "full_name": "Sample User",
                "email": "sample@example.test",
                "password": "SampleForTests",
            },
        ).status_code
        == 403
    )
    assert client.post("/api/v1/demo/tamper-audit", headers=auth, json={}).status_code == 403
    case = _create_sample_case(client, auth)
    ev = _register_sample_evidence(client, auth, case["id"])
    url = "/api/v1/evidence/" + ev["id"]
    result = client.post(
        url + "/transfer",
        headers=auth,
        json={"to_user_id": ev["current_custodian_id"], "reason": "Unchanged custodian"},
    )
    assert result.status_code == 409
    findings = "<sample> A & B </sample> " * 150
    assert (
        client.post(
            url + "/examine", headers=auth, json={"tool_name": "Lab & viewer", "findings": findings}
        ).status_code
        == 201
    )
    pdf = client.get("/api/v1/reports/evidence/" + ev["id"] + "?format=PDF", headers=auth)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_manage_users_and_revoke_old_sessions(isolated_env):
    c = isolated_env["client"]
    admin = _login(c, "admin_demo")
    viewer = _login(c, "auditor_demo")
    base = "/api/v1/users"
    profile = dict(
        username="lab.new",
        role="ANALYST",
        full_name="Lab Assistant",
        email="new@example.test",
        password="Temporary#Lab123",
    )
    assert c.post(base, headers=viewer, json=profile).status_code == 403
    created = c.post(base, headers=admin, json=profile)
    assert created.status_code == 201
    path = base + "/" + created.json()["id"]
    assert c.post(base, headers=admin, json=profile).status_code == 409
    assert "email" not in c.get(base + "/directory", headers=viewer).json()[0]
    assert c.patch(path, headers=viewer, json={"role": "ADMIN"}).status_code == 403
    me = "/api/v1/auth/me"
    active = _login(c, profile["username"], profile["password"])
    assert c.patch(path, headers=admin, json={"role": "INVESTIGATOR"}).status_code == 200
    assert c.get(me, headers=active).status_code == 401
    active = _login(c, profile["username"], profile["password"])
    assert c.get(me, headers=active).json()["role"] == "INVESTIGATOR"
    for enabled in [False, True]:
        assert c.patch(path, headers=admin, json={"is_active": enabled}).status_code == 200
        assert c.get(me, headers=active).status_code == 401
        if not enabled:
            assert c.post("/api/v1/auth/login", json=profile).status_code == 403
    active = _login(c, profile["username"], profile["password"])
    assert (
        c.patch(path, headers=admin, json={"new_password": "ReplacementPass!"}).status_code == 200
    )
    assert c.get(me, headers=active).status_code == 401
    active = _login(c, profile["username"], "ReplacementPass!")
    rotate = "/api/v1/auth/change-password"
    update = {"current_password": "NotThePassword", "new_password": "PersonalPassword!"}
    assert c.post(rotate, headers=active, json=update).status_code == 400
    update["current_password"] = "ReplacementPass!"
    assert c.post(rotate, headers=active, json=update).status_code == 200
    assert c.get(me, headers=active).status_code == 401
    _login(c, profile["username"], update["new_password"])
    log = c.get("/api/v1/audit", headers=admin).text
    for secret in [profile["password"], *update.values()]:
        assert secret not in log
    assert c.get("/api/v1/audit/verify", headers=admin).json()["valid"]
    own = base + "/" + c.get(me, headers=admin).json()["id"]
    for change in [{"role": "ANALYST"}, {"is_active": False}, {"new_password": "InvalidRequest!"}]:
        assert c.patch(own, headers=admin, json=change).status_code == 400


def test_case_edit_archive_reopen_and_retention(isolated_env):
    c = isolated_env["client"]
    admin = _login(c, "admin_demo")
    viewer = _login(c, "auditor_demo")
    case = _create_sample_case(c, admin)
    record = _register_sample_evidence(c, admin, case["id"])
    path = "/api/v1/cases/" + case["id"]
    change = {"title": "Updated title", "description": "Updated scope"}
    assert c.patch(path, headers=viewer, json=change).status_code == 403
    assert c.patch(path, headers=admin, json={**change, "case_number": "NEW"}).status_code == 422
    assert (
        c.patch(
            path,
            headers=admin,
            json={**change, "lead_investigator_id": str(isolated_env["users"]["AUDITOR"].id)},
        ).status_code
        == 422
    )
    updated = c.patch(path, headers=admin, json=change).json()
    assert updated["title"] == change["title"] and updated["case_number"] == case["case_number"]
    for state in ["CLOSED", "ARCHIVED", "OPEN"]:
        r = c.patch(path + "/status", headers=admin, json={"status": state})
        assert r.json()["status"] == state
        if state != "OPEN":
            assert (
                c.post(
                    "/api/v1/evidence",
                    headers=admin,
                    data={
                        "case_id": case["id"],
                        "description": "Synthetic training sample",
                        "source_device": "WS-07",
                        "acquisition_method": "Lab export",
                        "acquisition_location": "Vault",
                    },
                    files={"file": ("example.txt", b"test")},
                ).status_code
                == 409
            )
            assert c.get(path, headers=viewer).json()["evidence_count"] == 1
            assert (
                c.get("/api/v1/evidence/" + record["id"], headers=viewer).json()["sha256_hash"]
                == record["sha256_hash"]
            )
    _register_sample_evidence(c, admin, case["id"], "second.txt", b"another file")
    assert c.get(path, headers=admin).json()["evidence_count"] == 2
    assert c.delete(path, headers=admin).status_code == 405
    assert c.get("/api/v1/audit/verify", headers=admin).json()["valid"]
