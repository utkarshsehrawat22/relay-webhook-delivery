"""Small repeatable local workload; reports measured API and delivery latency."""
import concurrent.futures
import json
import os
import statistics
import time
import urllib.request
import uuid

base = os.getenv("RELAY_URL", "http://localhost:8000")
api_key = os.getenv("RELAY_API_KEY", "local-dev-key-change-me")
count = int(os.getenv("RELAY_LOAD_COUNT", "25"))


def call(path, method="GET", data=None, extra=None):
    headers = {"X-Relay-Api-Key": api_key, "Content-Type": "application/json", **(extra or {})}
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(base + path, data=body, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.load(response)


dest = next((d for d in call("/v1/destinations") if d["url"] == "http://receiver:9000/hooks"), None)
if not dest:
    dest = call("/v1/destinations", "POST", {"name": "Load test receiver", "url": "http://receiver:9000/hooks"})

def submit(i):
    start = time.perf_counter()
    result = call("/v1/events", "POST", {"destination_id": dest["id"], "event_type": "load.test", "payload": {"index": i}}, {"Idempotency-Key": f"load-{uuid.uuid4()}"})
    return result["id"], (time.perf_counter() - start) * 1000

started = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    submitted = list(pool.map(submit, range(count)))
submit_seconds = time.perf_counter() - started
ids = [item[0] for item in submitted]
latencies = sorted(item[1] for item in submitted)
deadline = time.monotonic() + 90
while time.monotonic() < deadline:
    states = [call(f"/v1/events/{event_id}")["status"] for event_id in ids]
    if all(state in {"delivered", "failed"} for state in states):
        break
    time.sleep(1)
end_to_end_ms = (time.perf_counter() - started) * 1000
p95 = latencies[min(len(latencies) - 1, int(len(latencies) * .95))]
print(json.dumps({"events": count, "workers": 1, "api_submission_events_per_second": round(count / submit_seconds, 2), "api_latency_ms_median": round(statistics.median(latencies), 2), "api_latency_ms_p95": round(p95, 2), "end_to_end_seconds": round(end_to_end_ms / 1000, 2), "delivered": states.count("delivered"), "failed": states.count("failed")}, indent=2))
