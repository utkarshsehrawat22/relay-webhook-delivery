# Relay architecture

```mermaid
flowchart LR
    Client[Sending application] -->|REST API + idempotency key| API[FastAPI]
    API -->|persist event| DB[(PostgreSQL)]
    Worker[Python delivery worker] -->|claim due rows with SKIP LOCKED| DB
    Worker -->|signed HTTP POST; retries| Receiver[Webhook destination]
    Worker -->|attempt result and status| DB
    Dashboard[Browser dashboard] -->|protected REST API| API
```

The API persists events before acknowledging them. Workers claim due rows in short database transactions, then perform network requests outside the transaction. Delivery is at least once, so receivers should deduplicate on the stable Relay event ID. A processing lease makes abandoned work claimable again after a worker crash.

The bundled receiver is a local learning/demo service. It intentionally returns HTTP 503 once for `demo.fail_once`, then accepts the retry. It is not an external customer system.
