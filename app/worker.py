import hashlib
import hmac
import ipaddress
import json
import socket
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx
from sqlalchemy import or_, select

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.models import DeliveryAttempt, Destination, Event

LEASE_SECONDS = 60


def validate_public_destination(url: str):
    parsed = urlparse(url)
    # Compose's bundled demo receiver is deliberately the only HTTP/private exception.
    if parsed.scheme == "http" and parsed.hostname == "receiver" and parsed.port == 9000:
        return
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Webhook destinations must use HTTPS")
    addresses = {item[4][0] for item in socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("Webhook destination resolves to a non-public address")


def claim_event():
    """Claim one due event transactionally; SKIP LOCKED allows multiple workers."""
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        event = db.scalar(
            select(Event)
            .where(
                or_(
                    (Event.status == "pending") & (Event.next_attempt_at <= now),
                    (Event.status == "processing") & (Event.claimed_at < now - timedelta(seconds=LEASE_SECONDS)),
                )
            )
            .order_by(Event.next_attempt_at, Event.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not event:
            return None
        if event.attempts >= settings.max_attempts:
            event.status = "failed"
            event.claimed_at = None
            db.commit()
            return None
        event.status = "processing"
        event.claimed_at = now
        db.commit()
        return event.id


def deliver(event_id):
    with SessionLocal() as db:
        event = db.get(Event, event_id)
        if not event or event.status != "processing":
            return
        destination = db.get(Destination, event.destination_id)
        if not destination or not destination.active:
            event.status = "failed"
            event.last_error = "Destination is missing or disabled"
            event.claimed_at = None
            db.commit()
            return
        event_type, payload, event_uuid = event.event_type, event.payload, str(event.id)
        secret, url, attempt_num = destination.secret, destination.url, event.attempts + 1
        run_num = event.replay_count + 1

    body = __import__("json").dumps({"id": event_uuid, "type": event_type, "data": payload}, separators=(",", ":"))
    signature = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    started = time.monotonic()
    code, response_text, error = None, None, None
    try:
        validate_public_destination(url)
        response = httpx.post(url, content=body, headers={"Content-Type": "application/json", "X-Relay-Event-Id": event_uuid, "X-Relay-Signature": f"sha256={signature}"}, timeout=settings.request_timeout_seconds, follow_redirects=False)
        code, response_text = response.status_code, response.text[:4000]
        if not 200 <= code < 300:
            error = f"Receiver returned HTTP {code}"
    except httpx.HTTPError as exc:
        error = f"{type(exc).__name__}: {str(exc)[:1000]}"
    elapsed = int((time.monotonic() - started) * 1000)

    with SessionLocal() as db:
        event = db.get(Event, event_id)
        if not event:
            return
        event.attempts = attempt_num
        event.claimed_at = None
        event.last_error = error
        db.add(DeliveryAttempt(event_id=event_id, attempt_number=attempt_num, run_number=run_num, status_code=code, response_body=response_text, error=error, duration_ms=elapsed))
        if error is None:
            event.status = "delivered"
        elif attempt_num >= settings.max_attempts:
            event.status = "failed"
        else:
            event.status = "pending"
            event.next_attempt_at = datetime.now(timezone.utc) + timedelta(seconds=min(2 ** (attempt_num - 1), 300))
        db.commit()
    print(json.dumps({"event": "delivery_attempt", "event_id": str(event_id), "run": run_num, "attempt": attempt_num, "status_code": code, "duration_ms": elapsed, "outcome": "delivered" if error is None else "retry_or_failed", "error": error}, separators=(",", ":")), flush=True)


def run():
    print("Relay worker started", flush=True)
    while True:
        event_id = claim_event()
        if event_id:
            deliver(event_id)
        else:
            time.sleep(settings.poll_interval_seconds)


if __name__ == "__main__":
    run()
