"""Send a real HTTP event through Relay and verify the receiver got it."""
import json
import os
import time
import urllib.error
import urllib.request
import uuid

API = os.getenv("RELAY_URL", "http://localhost:8000")
KEY = os.getenv("RELAY_API_KEY", "local-dev-key-change-me")


def request(url, method="GET", data=None, extra_headers=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json", "X-Relay-Api-Key": KEY, **(extra_headers or {})}
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=5) as response:
        return json.load(response)


destinations = request(f"{API}/v1/destinations")
destination = next((d for d in destinations if d["url"] == "http://receiver:9000/hooks"), None)
if not destination:
    destination = request(f"{API}/v1/destinations", "POST", {"name": "Local demo receiver", "url": "http://receiver:9000/hooks"})
key = f"resume-demo-{uuid.uuid4()}"
event = request(f"{API}/v1/events", "POST", {"destination_id": destination["id"], "event_type": "demo.fail_once", "payload": {"message": "Relay retry demonstration", "created_by": "scripts/demo.py"}}, {"Idempotency-Key": key})
for _ in range(20):
    time.sleep(1)
    event = request(f"{API}/v1/events/{event['id']}")
    if event["status"] in {"delivered", "failed"}:
        break
received = request("http://localhost:9000/received")
print(f"Event {event['id']}: status={event['status']}, attempts={event['attempts']}")
print(f"Receiver has accepted this event: {any(item['id'] == event['id'] for item in received)}")
