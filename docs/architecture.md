# Architecture

This is the real-time distributed pipeline built on top of the original hackathon
project (see the [README](../README.md#what-i-built-vs-the-hackathon-team) for which
parts are which). It replaces the original "upload a clip, wait, read a report" flow
with a live camera → detection → dashboard pipeline, one stage per service, connected
by Redis Streams so each stage can fail, restart, or scale independently.

```mermaid
flowchart LR
    subgraph Cameras["Cameras"]
        CAM1["Camera 1"]
        CAM2["Camera 2"]
        CAMN["Camera N"]
    end

    CAM1 & CAM2 & CAMN --> ING["ingest-cpp
    C++17 / OpenCV
    (bounded ring buffer,
    drops oldest frame under load)"]
    ING -- "XADD" --> FRAMES[("Redis Stream
    frames")]
    FRAMES -- "XREADGROUP
    consumer group: yolo-workers" --> IW1["inference-worker
    Python / YOLO11
    (replica 1..N)"]
    IW1 -- "XADD" --> DET[("Redis Stream
    detections")]
    IW1 -- "put snapshot" --> S3[("MinIO / S3")]
    DET -- "XREADGROUP
    consumer group: events-service" --> EVT["events-service
    Java 25 / Spring Boot
    (idempotent insert, XACK last)"]
    EVT -- "INSERT ... ON CONFLICT
    DO NOTHING" --> PG[("PostgreSQL")]
    EVT -- "presigned GET URL" --> S3
    EVT -- "REST: /api/events
    /api/cameras /api/stats
    (keyset pagination)" --> DASH["dashboard
    React 19 + Vite + TS"]
    EVT -- "STOMP /topic/alerts
    over WebSocket" --> DASH
```

## Stage by stage

1. **Cameras → `ingest-cpp`.** A multi-threaded C++17 service, one capture thread per
   camera, reading with OpenCV's `VideoCapture`. Each camera's frames sit in a bounded,
   thread-safe [ring buffer](../ingest-cpp/include/ingest/ring_buffer.hpp) between the
   capture thread and the publisher thread; if the publisher falls behind, the buffer
   drops the *oldest* frame rather than blocking capture or growing without bound — a
   stale frame is worth less than a fresh one, and a stalled capture thread desyncs
   `VideoCapture`'s own internal buffering. See
   [stream_contract.md](stream_contract.md) for the exact wire format.

2. **`ingest-cpp` → Redis Stream `frames`.** `XADD frames MAXLEN ~ <N> ...` — approximate
   trimming so Redis trims in cheap batches instead of scanning precisely on every
   write. This decouples ingest from inference completely: either side can restart
   without the other noticing, and the stream itself is the durable handoff point.

3. **`frames` → `inference-worker` (consumer group `yolo-workers`).** One or more Python
   replicas run real YOLO11 inference per frame. Each worker acks a frame only after
   every detection from it has been published to `detections` *and* its snapshot
   uploaded to MinIO/S3 — ack-after-publish, not ack-after-read, so a worker that dies
   mid-frame leaves that frame unacked and another worker (or an `XAUTOCLAIM` recovery
   sweep) reprocesses it. This is **at-least-once delivery**: a crash can cause a
   duplicate detection, never a silently lost frame. Scale this stage horizontally with
   `docker compose up --scale inference-worker=N`; Redis consumer groups hand each
   worker a disjoint slice of the stream automatically.

4. **`inference-worker` → Redis Stream `detections` + MinIO/S3.** One message per
   detected object, plus one JPEG snapshot per detection.

5. **`detections` → `events-service` (consumer group `events-service`).** A Java/Spring
   Boot service reads the same way: `XREADGROUP`, process, `XACK` last. Because the
   upstream contract is at-least-once, this stage has to be able to see the same
   `event_id` twice and do the right thing — it does, via an idempotent
   `INSERT ... ON CONFLICT (id) DO NOTHING`
   ([`EventRepository`](../events-service/src/main/java/com/drishtiguard/events/repository/EventRepository.java)):
   a redelivered detection is a no-op insert, and the dashboard is only notified on a
   genuinely new row.

6. **`events-service` → PostgreSQL + dashboard.** Writes go to Postgres (events +
   cameras, with indexes on `(camera_id, captured_at DESC)` and
   `(type, captured_at DESC)` to match the app's actual filter+sort queries and avoid an
   in-memory sort). Reads are exposed two ways:
   - **REST**, `GET /api/events` with **keyset pagination** (`?cursor=<opaque token>`
     encoding the last row's `(captured_at, id)`) instead of `OFFSET`, so page 500 is as
     fast as page 1 and a feed that's still being written to doesn't skip or repeat rows
     between pages.
   - **WebSocket**, STOMP over `/topic/alerts`, pushed the moment a new event is saved —
     this is what the dashboard's Live Alerts page subscribes to.

7. **`events-service` → dashboard, snapshots.** Snapshot URLs handed to the browser are
   presigned against a browser-reachable MinIO endpoint, not the Docker-internal one the
   service itself uses for real S3 calls — the browser can't resolve Compose's internal
   service-name DNS.

## Why these particular choices

See the README's [Design decisions](../README.md#design-decisions) section — this doc
is "what the pipeline looks like," that section is "why it looks like this."

## Measured behavior

[docs/benchmarks.md](benchmarks.md) has the real numbers: ingest-cpp vs the original
Python frame-reader, end-to-end pipeline latency under load, and the query API's
throughput/latency under 20 concurrent users. All of it came from actually running the
stack, not an estimate.
