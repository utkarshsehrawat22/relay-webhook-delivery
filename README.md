# Relay

Relay is a PostgreSQL-backed webhook delivery service. Applications register destinations and submit events; a separate worker delivers events, records attempts, and retries temporary failures.

## Run locally

```sh
docker compose up --build
```

The API is at `http://localhost:8000`; interactive API docs are at `/docs`.
The dashboard is at `http://localhost:8000/`. The local development API key is `local-dev-key-change-me`; set `RELAY_API_KEY` in your environment before starting Compose to replace it. The dashboard stores the key in browser local storage.

For a guided end-to-end run, use `python3 scripts/demo.py`. It submits a demo event that the bundled receiver rejects once, then confirms delivery succeeds on retry. The receiver inbox is shown in the dashboard.

## First-version flow

1. Create a destination with `POST /v1/destinations` and a reachable receiver URL. The bundled Compose demo uses `http://receiver:9000/hooks`; other destinations must use public HTTPS. Include `X-Relay-Api-Key` on protected API calls.
2. Submit an event with `POST /v1/events`, using an `Idempotency-Key` header.
3. The API stores it as pending and returns its ID.
4. The worker atomically claims due events, signs and sends them, then records the attempt.
5. Temporary failures are retried with exponential backoff. Inspect status and attempts with `GET /v1/events/{id}`.

Delivery is at least once: if a receiver accepts a request just before Relay crashes, Relay may retry it. Receivers should deduplicate using the stable `X-Relay-Event-Id` header.

## API example

```sh
curl -X POST http://localhost:8000/v1/destinations \
  -H 'Content-Type: application/json' \
  -H 'X-Relay-Api-Key: local-dev-key-change-me' \
  -d '{"name":"Local receiver","url":"http://receiver:9000/hooks"}'
```

Use the returned destination `id` in `POST /v1/events`:

```sh
curl -X POST http://localhost:8000/v1/events \
  -H 'Content-Type: application/json' -H 'X-Relay-Api-Key: local-dev-key-change-me' -H 'Idempotency-Key: order-123-paid' \
  -d '{"destination_id":"DESTINATION_UUID","event_type":"order.paid","payload":{"order_id":"123"}}'
```

## Initial scope

This starter includes destination management, API-key protection, idempotent event submission, atomic multi-worker claiming, signed HTTP requests, attempt history, bounded exponential retries, URL checks that reject non-public addresses, schema migrations, and a small dashboard. Secret rotation, per-account keys, and configurable delivery policies are planned follow-ups.

Automated integration checks live in `tests/`. Run them with `docker compose stop worker`, `docker compose run --rm api python -m pytest -q`, then `docker compose start worker`; tests use the Compose PostgreSQL database. Failed events can be replayed from the dashboard or `POST /v1/events/{id}/replay`; each replay is tracked as a separate run. See `docs/architecture.md` for the system diagram and delivery guarantee.

`python3 scripts/load_test.py` submits a concurrent local workload and reports API latency, enqueue throughput, and end-to-end outcomes. Set `RELAY_LOAD_COUNT` to change the event count. Record the output with your machine and worker count; local measurements are not production capacity claims.
