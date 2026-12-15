import secrets
import uuid
from pathlib import Path
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.models import Destination, Event
from app.schemas import DestinationCreate, DestinationOut, EventCreate, EventOut

app = FastAPI(title="Relay", description="Reliable webhook delivery API", version="0.1.0")
api_key_header = APIKeyHeader(name="X-Relay-Api-Key", auto_error=False)


def require_api_key(key: str | None = Depends(api_key_header)):
    if not key or not secrets.compare_digest(key, settings.api_key):
        raise HTTPException(401, "Provide a valid X-Relay-Api-Key")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).with_name("dashboard.html"))


@app.post("/v1/destinations", response_model=DestinationOut, status_code=201)
def create_destination(body: DestinationCreate, _=Depends(require_api_key)):
    destination = Destination(name=body.name, url=str(body.url), secret=secrets.token_hex(32))
    with SessionLocal() as db:
        db.add(destination)
        db.commit()
        db.refresh(destination)
        return destination


@app.get("/v1/destinations", response_model=list[DestinationOut])
def list_destinations(_=Depends(require_api_key)):
    with SessionLocal() as db:
        return list(db.scalars(select(Destination).order_by(Destination.created_at.desc())))


@app.post("/v1/events", response_model=EventOut, status_code=202)
def create_event(body: EventCreate, _=Depends(require_api_key), idempotency_key: str = Header(min_length=1, max_length=255, alias="Idempotency-Key")):
    with SessionLocal() as db:
        dest = db.get(Destination, body.destination_id)
        if not dest or not dest.active:
            raise HTTPException(404, "Active destination not found")
        prior = db.scalar(select(Event).where(Event.destination_id == dest.id, Event.idempotency_key == idempotency_key))
        if prior:
            if prior.event_type != body.event_type or prior.payload != body.payload:
                raise HTTPException(409, "Idempotency-Key was already used with different event data")
            _ = prior.delivery_attempts
            return prior
        event = Event(destination_id=dest.id, event_type=body.event_type, payload=body.payload, idempotency_key=idempotency_key)
        db.add(event)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Concurrent submission used this Idempotency-Key")
        db.refresh(event)
        _ = event.delivery_attempts
        return event


@app.get("/v1/events", response_model=list[EventOut])
def list_events(limit: int = Query(default=50, ge=1, le=100), _=Depends(require_api_key)):
    with SessionLocal() as db:
        query = select(Event).options(selectinload(Event.delivery_attempts)).order_by(Event.created_at.desc()).limit(limit)
        return list(db.scalars(query))


@app.get("/v1/metrics")
def metrics(_=Depends(require_api_key)):
    with SessionLocal() as db:
        rows = db.execute(select(Event.status, func.count()).group_by(Event.status)).all()
        counts = {"pending": 0, "processing": 0, "delivered": 0, "failed": 0}
        counts.update({status: count for status, count in rows})
        counts["total_events"] = sum(counts.values())
        counts["destinations"] = db.scalar(select(func.count()).select_from(Destination))
        return counts


@app.get("/v1/events/{event_id}", response_model=EventOut)
def get_event(event_id: uuid.UUID, _=Depends(require_api_key)):
    with SessionLocal() as db:
        event = db.scalar(select(Event).options(selectinload(Event.delivery_attempts)).where(Event.id == event_id))
        if not event:
            raise HTTPException(404, "Event not found")
        return event


@app.post("/v1/events/{event_id}/replay", response_model=EventOut)
def replay_event(event_id: uuid.UUID, _=Depends(require_api_key)):
    with SessionLocal() as db:
        event = db.scalar(select(Event).options(selectinload(Event.delivery_attempts)).where(Event.id == event_id).with_for_update())
        if not event:
            raise HTTPException(404, "Event not found")
        if event.status != "failed":
            raise HTTPException(409, "Only failed events can be replayed")
        event.status = "pending"
        event.attempts = 0
        event.replay_count += 1
        event.last_error = None
        event.next_attempt_at = datetime.now(timezone.utc)
        event.claimed_at = None
        db.commit()
        db.refresh(event)
        _ = event.delivery_attempts
        return event
