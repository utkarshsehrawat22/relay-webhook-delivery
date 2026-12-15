import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class DestinationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: HttpUrl


class DestinationOut(BaseModel):
    id: uuid.UUID
    name: str
    url: str
    active: bool
    secret: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class EventCreate(BaseModel):
    destination_id: uuid.UUID
    event_type: str = Field(min_length=1, max_length=160)
    payload: dict


class AttemptOut(BaseModel):
    attempt_number: int
    run_number: int
    status_code: int | None
    response_body: str | None
    error: str | None
    duration_ms: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class EventOut(BaseModel):
    id: uuid.UUID
    destination_id: uuid.UUID
    event_type: str
    payload: dict
    status: str
    attempts: int
    replay_count: int
    next_attempt_at: datetime
    created_at: datetime
    last_error: str | None
    delivery_attempts: list[AttemptOut]
    model_config = ConfigDict(from_attributes=True)
