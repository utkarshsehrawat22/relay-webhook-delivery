# Relay

Relay is a webhook delivery service built with **Python, FastAPI, PostgreSQL, and Docker**. It accepts events from applications, delivers them to configured endpoints, retries temporary failures, and records the outcome of every attempt.

<img width="1469" height="799" alt="Screenshot 2026-12-15 at 4 42 53 PM" src="https://github.com/user-attachments/assets/5c3f3844-8bae-48b5-8407-14a8cfa95647" />
<img width="1470" height="613" alt="Screenshot 2026-12-15 at 4 43 09 PM" src="https://github.com/user-attachments/assets/9aa6cd72-2153-4a66-97d9-d29d3793587f" />


## Why Relay?

Applications often need to notify other services when something happens—for example, when an order is paid. Sending that notification reliably involves handling timeouts, receiver errors, duplicate submissions, retries, and delivery history.

Relay centralizes that work. The sending application submits an event once; Relay stores it, delivers it asynchronously, retries failures, and makes the result inspectable.

## Features

- REST API for destinations, event submission, event status, and replay
- PostgreSQL persistence with Alembic migrations
- Separate Python worker for asynchronous delivery
- Atomic event claiming so concurrent workers can process separate events
- Idempotency keys to prevent duplicate event creation
- HMAC-signed webhook requests
- Bounded retries with exponential backoff
- Delivery attempt history, response details, and duration
- Dashboard for sending and inspecting events
- Docker Compose demo receiver that intentionally fails once to demonstrate retries
- Integration checks and a repeatable local load-test script

## Run locally

Requirements: Docker Desktop and Python 3.

From the project directory, start the services:

```sh
docker compose up --build -d
```

Open the dashboard at [http://localhost:8000](http://localhost:8000). The local demo API key is:

```text
local-dev-key-change-me
```

The interactive API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs).

To run the guided delivery demo:

```sh
python3 scripts/demo.py
```

The demo submits an event to the bundled receiver. The receiver returns a temporary error on the first attempt; Relay retries, records both attempts, and the receiver accepts the retry. View the delivery history and receiver inbox in the dashboard.

To stop the services:

```sh
docker compose down
```

To also delete the local PostgreSQL data:

```sh
docker compose down -v
```

This permanently removes local destinations, events, and attempt history.

## Event flow

1. Register a destination URL with Relay.
2. Submit an event with a destination ID, event type, JSON payload, API key, and idempotency key.
3. Relay stores the event in PostgreSQL and returns its event ID.
4. A worker claims the due event and sends a signed HTTP request to the destination.
5. Relay records the response and marks the event delivered, or schedules another attempt.
6. Inspect status and attempt history in the dashboard or through the API. Failed events can be replayed.

The bundled Compose receiver uses `http://receiver:9000/hooks`. Other destinations must use public HTTPS addresses; Relay rejects non-public destinations to reduce the risk of server-side request forgery.

## API overview

Protected endpoints require the `X-Relay-Api-Key` header. Event submission also requires an `Idempotency-Key` header.

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/v1/destinations` | Register a webhook destination |
| `GET` | `/v1/destinations` | List destinations |
| `POST` | `/v1/events` | Submit an event |
| `GET` | `/v1/events?limit=50` | List recent events |
| `GET` | `/v1/events/{id}` | Inspect event status and attempts |
| `POST` | `/v1/events/{id}/replay` | Replay a failed event |
| `GET` | `/v1/metrics` | Read event and destination counts |
| `GET` | `/health` | Check API health |

### Example: register a destination

```sh
curl -X POST http://localhost:8000/v1/destinations \
  -H 'Content-Type: application/json' \
  -H 'X-Relay-Api-Key: local-dev-key-change-me' \
  -d '{"name":"Local receiver","url":"http://receiver:9000/hooks"}'
```

Copy the `id` from the response and use it as `destination_id` when submitting an event.

### Example: submit an event

```sh
curl -X POST http://localhost:8000/v1/events \
  -H 'Content-Type: application/json' \
  -H 'X-Relay-Api-Key: local-dev-key-change-me' \
  -H 'Idempotency-Key: order-123-paid' \
  -d '{"destination_id":"DESTINATION_UUID","event_type":"order.paid","payload":{"order_id":"123"}}'
```

## Delivery guarantees and design choices

Relay provides **at-least-once delivery**. If the receiver accepts a request but Relay crashes before recording success, Relay may send that event again. Receivers should use the stable `X-Relay-Event-Id` header to detect duplicates.

The idempotency key prevents a sender retry from creating a second Relay event. Reusing a key for the same destination with different event data returns a conflict.

Workers claim events using PostgreSQL row locks, then make the HTTP request outside the database transaction. A processing lease allows another worker to reclaim work if the original worker disappears. Retries use bounded exponential backoff and stop at the configured attempt limit.

See [docs/architecture.md](docs/architecture.md) for the architecture diagram and additional design notes.

## Checks

The integration checks use the configured PostgreSQL database. They create test destinations and events, so run them against a disposable local database. Stop the worker during the checks to prevent it from processing test events concurrently:

```sh
docker compose stop worker
docker compose run --rm api python -m pytest -q
docker compose start worker
```

## Local load measurement

With the Compose services running, run:

```sh
RELAY_LOAD_COUNT=25 python3 scripts/load_test.py
```

The script submits events concurrently and reports API submission latency, enqueue throughput, end-to-end completion time, and delivery outcomes. A sample local run and its limitations are documented in [docs/load-test.md](docs/load-test.md). Results depend on the host and Docker resources and should not be treated as production capacity claims.

## Project scope

Relay is a portfolio project intended to demonstrate backend engineering concepts. The shared API key is a local demo credential, and the bundled receiver is for local demonstration. The project is **not configured as a production service**.
