import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import DeliveryAttempt, Destination, Event
from app.worker import claim_event, deliver

client = TestClient(app)
HEADERS = {"X-Relay-Api-Key": settings.api_key}


def make_destination():
    response = client.post("/v1/destinations", headers=HEADERS, json={"name": "test-" + str(uuid.uuid4()), "url": "https://example.com/hooks"})
    assert response.status_code == 201
    return response.json()


def test_event_submission_is_idempotent_and_rejects_changed_payload():
    dest = make_destination()
    headers = {**HEADERS, "Idempotency-Key": str(uuid.uuid4())}
    body = {"destination_id": dest["id"], "event_type": "test.created", "payload": {"value": 1}}
    first = client.post("/v1/events", headers=headers, json=body)
    duplicate = client.post("/v1/events", headers=headers, json=body)
    changed = client.post("/v1/events", headers=headers, json={**body, "payload": {"value": 2}})
    assert first.status_code == 202
    assert duplicate.status_code == 202
    assert first.json()["id"] == duplicate.json()["id"]
    assert changed.status_code == 409


def test_failed_event_can_be_replayed_and_history_is_kept():
    dest = make_destination()
    headers = {**HEADERS, "Idempotency-Key": str(uuid.uuid4())}
    created = client.post("/v1/events", headers=headers, json={"destination_id": dest["id"], "event_type": "test.failed", "payload": {}})
    assert created.status_code == 202
    event_id = uuid.UUID(created.json()["id"])
    with SessionLocal() as db:
        event = db.get(Event, event_id)
        event.status = "failed"
        event.attempts = 5
        db.commit()
    replay = client.post(f"/v1/events/{event_id}/replay", headers=HEADERS)
    assert replay.status_code == 200
    assert replay.json()["status"] == "pending"
    assert replay.json()["attempts"] == 0
    assert replay.json()["replay_count"] == 1
    assert client.post(f"/v1/events/{event_id}/replay", headers=HEADERS).status_code == 409


def test_worker_claim_is_exclusive_and_expired_lease_is_recoverable():
    dest = make_destination()
    response = client.post("/v1/events", headers={**HEADERS, "Idempotency-Key": str(uuid.uuid4())}, json={"destination_id": dest["id"], "event_type": "test.claim", "payload": {}})
    event_id = uuid.UUID(response.json()["id"])
    with SessionLocal() as db:
        for event in db.query(Event).filter(Event.id != event_id, Event.status == "pending").all():
            event.next_attempt_at = datetime.now(timezone.utc) + timedelta(days=1)
        db.commit()
    first_claim = claim_event()
    assert first_claim == event_id
    assert claim_event() is None
    with SessionLocal() as db:
        event = db.get(Event, event_id)
        event.claimed_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    assert claim_event() == event_id


def test_retry_limit_marks_event_failed(monkeypatch):
    from app import worker

    dest = make_destination()
    response = client.post("/v1/events", headers={**HEADERS, "Idempotency-Key": str(uuid.uuid4())}, json={"destination_id": dest["id"], "event_type": "test.exhausted", "payload": {}})
    event_id = uuid.UUID(response.json()["id"])
    class FakeResponse:
        status_code = 503
        text = "temporary failure"
    monkeypatch.setattr(worker, "validate_public_destination", lambda _url: None)
    monkeypatch.setattr(worker.httpx, "post", lambda *args, **kwargs: FakeResponse())
    with SessionLocal() as db:
        event = db.get(Event, event_id)
        event.status = "processing"
        event.attempts = 4
        db.commit()
    deliver(event_id)
    with SessionLocal() as db:
        event = db.get(Event, event_id)
        attempt = db.query(DeliveryAttempt).filter(DeliveryAttempt.event_id == event_id).one()
        assert event.status == "failed"
        assert event.attempts == 5
        assert attempt.status_code == 503
