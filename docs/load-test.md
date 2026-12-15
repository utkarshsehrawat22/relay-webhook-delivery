# Local load test

Measured on 2026-12-13 with the Compose stack on the developer's local machine. Host CPU/RAM were not recorded, so treat these as a reproducible local baseline, not a capacity claim.

## Workload

- 25 events submitted by 8 concurrent client threads
- One Relay worker
- Bundled PostgreSQL and HTTP receiver containers
- Each event used a unique idempotency key and a small JSON payload

## Result

| Measure | Result |
|---|---:|
| Event submission throughput | 179.36 events/sec |
| API request latency, median | 36.47 ms |
| API request latency, p95 | 64.29 ms |
| End-to-end time until all events completed | 1.36 sec |
| Delivered | 25 / 25 |
| Failed | 0 |

Reproduce with `RELAY_LOAD_COUNT=25 python3 scripts/load_test.py` while the stack is running. Results vary with host load and Docker resources. The worker processes deliveries serially; this small run demonstrates the harness, not maximum capacity.
