"""A local, observable webhook receiver used by the Compose demo."""
import hashlib
import hmac
import json
import threading
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Relay Demo Receiver")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:8000"], allow_methods=["GET", "POST"], allow_headers=["*"])
events = []
failed_once = set()
lock = threading.Lock()


class Hook(BaseModel):
    id: str
    type: str
    data: dict


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/hooks")
def receive(body: Hook, x_relay_signature: str | None = Header(default=None)):
    if not x_relay_signature or not x_relay_signature.startswith("sha256="):
        raise HTTPException(401, "Missing Relay signature")
    with lock:
        if body.type == "demo.fail_once" and body.id not in failed_once:
            failed_once.add(body.id)
            raise HTTPException(503, "Intentional demo failure on first attempt")
        events.append({"id": body.id, "type": body.type, "data": body.data, "received_at": datetime.now(timezone.utc).isoformat()})
    return {"accepted": True, "event_id": body.id}


@app.get("/received")
def received():
    with lock:
        return list(reversed(events[-100:]))
