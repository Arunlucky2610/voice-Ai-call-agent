import hashlib
import hmac
import json

from app.core.config import settings


def test_health_and_auth_protection(client, auth_headers):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    unauth = client.get("/api/customers")
    assert unauth.status_code == 401

    me = client.get("/api/auth/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["email"] == settings.DEFAULT_ADMIN_EMAIL


def test_customer_crud_and_phone_validation(client, auth_headers):
    # Invalid phone rejected
    bad = client.post(
        "/api/customers",
        headers=auth_headers,
        json={"first_name": "Ravi", "mobile_number": "12345"},
    )
    assert bad.status_code == 422

    # Valid 10-digit Indian number normalized to +91
    created = client.post(
        "/api/customers",
        headers=auth_headers,
        json={
            "first_name": "Karthik",
            "mobile_number": "9876543210",
            "email": "karthik@example.com",
            "notes": "Prefers Telugu",
        },
    )
    assert created.status_code == 201, created.text
    cust = created.json()
    assert cust["mobile_number"] == "+919876543210"
    assert cust["masked_mobile_number"].endswith("3210")

    # Duplicate mobile rejected
    dup = client.post(
        "/api/customers",
        headers=auth_headers,
        json={"first_name": "Karthik Dup", "mobile_number": "+91 98765 43210"},
    )
    assert dup.status_code == 409

    # List & search
    listed = client.get("/api/customers?search=Karthik&page=1&page_size=10", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    # Update customer
    updated = client.put(
        f"/api/customers/{cust['id']}",
        headers=auth_headers,
        json={"first_name": "Karthikeya", "notes": "Updated note"},
    )
    assert updated.status_code == 200
    assert updated.json()["first_name"] == "Karthikeya"

    # Delete customer
    deleted = client.delete(f"/api/customers/{cust['id']}", headers=auth_headers)
    assert deleted.status_code == 204

    missing = client.get(f"/api/customers/{cust['id']}", headers=auth_headers)
    assert missing.status_code == 404


def test_call_initiation_eligibility_and_duplicate_prevention(client, auth_headers):
    # Create DND customer -> blocked
    dnd_cust = client.post(
        "/api/customers",
        headers=auth_headers,
        json={
            "first_name": "DND User",
            "mobile_number": "9876500001",
            "call_consent_given": True,
            "dnd_status": True,
        },
    ).json()
    dnd_call = client.post(f"/api/calls/{dnd_cust['id']}/initiate", headers=auth_headers)
    assert dnd_call.status_code == 400
    assert "DND" in dnd_call.json()["detail"]

    # Create No-Consent customer -> blocked
    no_consent = client.post(
        "/api/customers",
        headers=auth_headers,
        json={
            "first_name": "NoConsent",
            "mobile_number": "9876500002",
            "call_consent_given": False,
            "dnd_status": False,
        },
    ).json()
    nc_call = client.post(f"/api/calls/{no_consent['id']}/initiate", headers=auth_headers)
    assert nc_call.status_code == 400

    # Create Eligible customer -> initiate mock call
    eligible = client.post(
        "/api/customers",
        headers=auth_headers,
        json={
            "first_name": "Srinivas",
            "mobile_number": "9876500003",
            "call_consent_given": True,
            "dnd_status": False,
        },
    ).json()
    call_resp = client.post(
        f"/api/calls/{eligible['id']}/initiate",
        headers=auth_headers,
        json={"mode": "mock", "mock_scenario": "completed_bilingual"},
    )
    assert call_resp.status_code == 201, call_resp.text
    call_data = call_resp.json()
    assert call_data["is_mock"] is True
    assert call_data["status"] == "Initiating"
    assert call_data["provider_call_id"].startswith("mock_call_")

    # Duplicate active call prevented
    dup_call = client.post(f"/api/calls/{eligible['id']}/initiate", headers=auth_headers)
    assert dup_call.status_code == 409

    # Step mock lifecycle and complete
    step1 = client.post(
        f"/api/calls/{call_data['id']}/mock-progress",
        headers=auth_headers,
        json={"auto_complete": False},
    )
    assert step1.status_code == 200
    assert step1.json()["status"] == "Ringing"

    completed = client.post(
        f"/api/calls/{call_data['id']}/mock-progress",
        headers=auth_headers,
        json={"scenario": "completed_bilingual", "auto_complete": True},
    )
    assert completed.status_code == 200
    comp_data = completed.json()
    assert comp_data["status"] == "Completed"
    assert comp_data["duration_seconds"] > 0
    assert "నమస్కారం" in comp_data["transcript"]
    assert comp_data["ai_summary"]

    # Cooldown window also prevents immediate duplicate call
    cooldown_call = client.post(f"/api/calls/{eligible['id']}/initiate", headers=auth_headers)
    assert cooldown_call.status_code == 409


def test_call_cancel_and_telephony_webhooks_and_dashboard(client, auth_headers):
    cust = client.post(
        "/api/customers",
        headers=auth_headers,
        json={"first_name": "Ananya", "mobile_number": "9876500004"},
    ).json()

    # Initiate & cancel a mock call
    c1 = client.post(f"/api/calls/{cust['id']}/initiate", headers=auth_headers).json()
    cancelled = client.post(f"/api/calls/{c1['id']}/cancel", headers=auth_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "Cancelled"

    # Cancelled call does not block a fresh call (only non-cancelled calls trigger cooldown)
    c2 = client.post(f"/api/calls/{cust['id']}/initiate", headers=auth_headers).json()

    # Simulate Exotel-style StatusCallback webhook (form-urlencoded)
    wh = client.post(
        "/api/webhooks/telephony",
        data={
            "CallSid": c2["provider_call_id"],
            "Status": "completed",
            "Duration": "37",
            "RecordingUrl": "https://example.com/recordings/test.mp3",
        },
    )
    assert wh.status_code == 200
    assert wh.json()["status"] == "processed"
    assert wh.json()["call_status"] == "Completed"

    # Duplicate telephony webhook should be idempotently ignored
    wh_dup = client.post(
        "/api/webhooks/telephony",
        data={
            "CallSid": c2["provider_call_id"],
            "Status": "completed",
            "Duration": "37",
        },
    )
    assert wh_dup.status_code == 200
    assert wh_dup.json()["status"] == "duplicate_ignored"

    # Out-of-order non-terminal webhook should not regress Completed call
    wh_late = client.post(
        "/api/webhooks/telephony",
        data={
            "CallSid": c2["provider_call_id"],
            "Status": "ringing",
        },
    )
    assert wh_late.status_code == 200
    assert wh_late.json()["status"] == "ignored_out_of_order"

    # Simulate Lyzr post-call webhook with HMAC signature check
    old_secret = settings.LYZR_WEBHOOK_SECRET
    settings.LYZR_WEBHOOK_SECRET = "test-lyzr-secret"
    try:
        payload_bytes = json.dumps(
            {
                "call_id": c2["id"],
                "transcript": "AI Assistant: Hello Ananya\nAnanya: Hi, all good!",
                "summary": "Customer confirmed everything is fine.",
                "outcome": "Resolved",
            }
        ).encode("utf-8")
        sig = hmac.new(b"test-lyzr-secret", payload_bytes, hashlib.sha256).hexdigest()

        bad_wh = client.post(
            "/api/webhooks/lyzr",
            content=payload_bytes,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": "sha256=invalid"},
        )
        assert bad_wh.status_code == 401

        ok_wh = client.post(
            "/api/webhooks/lyzr",
            content=payload_bytes,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": f"sha256={sig}"},
        )
        assert ok_wh.status_code == 200
    finally:
        settings.LYZR_WEBHOOK_SECRET = old_secret

    # Verify call detail updated
    detail = client.get(f"/api/calls/{c2['id']}", headers=auth_headers).json()
    assert detail["status"] == "Completed"
    assert detail["duration_seconds"] == 37
    assert detail["recording_url"] == "https://example.com/recordings/test.mp3"
    assert detail["ai_summary"] == "Customer confirmed everything is fine."

    # Verify real Dashboard stats reflect DB state
    stats = client.get("/api/dashboard/stats", headers=auth_headers).json()
    assert stats["total_customers"] == 1
    assert stats["total_calls"] == 2
    assert stats["successful_calls"] == 1
    assert stats["total_duration_seconds"] == 37
