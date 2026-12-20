<div align="center">

<img src="dashboard/public/favicon.svg" width="84" alt="DrishtiGuard logo" />

# DrishtiGuard

**Smart Vision. Safer India.**

A distributed, real-time surveillance pipeline: cameras feed a C++ ingest service, which
streams frames through Redis to a fleet of Python YOLO workers, whose detections a Java
events service persists and pushes live to a React dashboard over WebSocket. It started
as a weapon/crowd/traffic/safety-detection hackathon project; this repo is that project
rebuilt, component by component, into the kind of pipeline that would actually run in
production.

![React](https://img.shields.io/badge/React-19-4b5d23?style=flat-square&logo=react&logoColor=white)
![Java](https://img.shields.io/badge/Java-25-6b8132?style=flat-square&logo=openjdk&logoColor=white)
![Spring Boot](https://img.shields.io/badge/Spring%20Boot-3.5-6b8132?style=flat-square&logo=springboot&logoColor=white)
![C++17](https://img.shields.io/badge/C%2B%2B-17-4b5d23?style=flat-square&logo=cplusplus&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10+-6b8132?style=flat-square&logo=python&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-Streams-6b8132?style=flat-square&logo=redis&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4b5d23?style=flat-square&logo=postgresql&logoColor=white)
![YOLO11](https://img.shields.io/badge/Ultralytics-YOLO11-6b8132?style=flat-square)

[![events-service](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/events-service.yml/badge.svg)](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/events-service.yml)
[![inference-worker](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/inference-worker.yml/badge.svg)](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/inference-worker.yml)
[![ingest-cpp](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/ingest-cpp.yml/badge.svg)](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/ingest-cpp.yml)
[![dashboard](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/dashboard.yml/badge.svg)](https://github.com/adisingh592/Drishti-gaurd/actions/workflows/dashboard.yml)

<img src="docs/screenshots/dashboard-light.png" alt="DrishtiGuard dashboard in light mode" width="920" />

<!-- Demo GIF: record `docker compose up --build`, a live alert arriving on the
     Live Alerts page, and the event detail view with its snapshot, then drop it
     here as docs/demo.gif -->
<!-- ![Demo](docs/demo.gif) -->

</div>

---

## Contents

- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Quick start](#quick-start)
- [Benchmarks](#benchmarks)
- [Design decisions](#design-decisions)
- [What I would do next](#what-i-would-do-next)
- [What I built vs. the hackathon team](#what-i-built-vs-the-hackathon-team)
- [Limitations](#limitations)
- [Repository layout](#repository-layout)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [AI models & training pipeline](#ai-models--training-pipeline)
- [Deployment](#deployment)
- [UI and theme](#ui-and-theme)
- [Troubleshooting](#troubleshooting)

---

## Architecture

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

Each arrow is a real, independently-restartable boundary — a service on either side of
a Redis Stream can crash, redeploy or scale without the other noticing. Stage-by-stage
detail (why ack-after-publish, how the ring buffer drops frames, how the dashboard
subscribes) is in [docs/architecture.md](docs/architecture.md); the exact wire format
of both streams is in [docs/stream_contract.md](docs/stream_contract.md).

The original hackathon app — upload a clip, run it through the multi-model detector,
read a report — still exists as the `upload-api` / `ai_models` path and is documented
under [AI models & training pipeline](#ai-models--training-pipeline). It runs alongside
the new live pipeline, not instead of it.

---

## Tech stack

| Component | Language / framework | Why this one |
|---|---|---|
| `ingest-cpp` | C++17, OpenCV, hiredis via redis-plus-plus, GoogleTest | Camera capture is CPU- and memory-bound, latency-sensitive work with many threads running continuously — exactly what C++ is for. It also forced a real backpressure decision (the ring buffer) that a GC'd language would have let me avoid thinking about. |
| `inference-worker` | Python, Ultralytics YOLO11, redis-py | The model ecosystem (YOLO, OpenCV, the whole training pipeline) is Python-first; rewriting the inference stage in another language would mean losing that ecosystem for little benefit, since CNN inference is accelerator/compute-bound work, not interpreter-speed-bound. In this project's measured runs (see [Benchmarks](#benchmarks)) it ran on CPU and was the pipeline's CPU bottleneck — a GPU is the next lever, not something already in use here. |
| `events-service` | Java 25, Spring Boot 3.5 (Data JPA, Data Redis, WebSocket, Validation, Actuator), PostgreSQL, Flyway | This is the stage with the most business logic — idempotent writes, keyset pagination, REST + WebSocket fan-out, schema migrations. A typed, statically-checked, batteries-included framework earns its weight here more than at the ingest or inference edges. |
| `dashboard` | React 19, Vite 6, TypeScript, Tailwind v4, `@stomp/stompjs` | STOMP-over-WebSocket client plus a REST client, in a UI with several independent live-updating views — React's component model and TypeScript's types across the API boundary keep that manageable. |
| Transport | Redis 7 Streams | See [Redis Streams vs Kafka](#redis-streams-vs-kafka) below. |
| Storage | PostgreSQL 16 (events, cameras), MinIO/S3 (JPEG snapshots) | Structured, queryable, relational event data belongs in Postgres; large immutable blobs belong in object storage, not the database. |

---

## Quick start

```bash
docker compose up --build
```

This starts every service on one Docker network with health-checked startup ordering:
`redis`, `minio`, `postgres` → `ingest-cpp` + `inference-worker` + `events-service` →
`upload-api` + `dashboard`. Model weights and `.env` config are bind-mounted from
`inference-worker/` on the host, so anything already set up locally (trained weights,
`.env`) is reused as-is. `ingest-cpp` reads from `benchmarks/sample_video.mp4` by default
(a committed test fixture) — point `ingest-cpp/config/cameras.example.json` at a real
RTSP/HTTP source to use actual cameras.

| URL | What |
|---|---|
| http://localhost:5173 | Dashboard (live alerts, event history, camera status, stats) |
| http://localhost:8081/api/events | events-service REST API |
| http://localhost:8081/actuator/health | events-service health |
| http://localhost:9001 | MinIO console (`minioadmin` / `minioadmin`) |
| http://localhost:8000/docs | Legacy upload-api Swagger docs |

Scale the inference stage independently of everything else, since consumption is
through a Redis consumer group:

```bash
docker compose up --build --scale inference-worker=3
```

Running each service natively (without Docker) is documented in its own README:
[`ingest-cpp/README.md`](ingest-cpp/README.md),
[`inference-worker/README.md`](inference-worker/README.md),
[`events-service/README.md`](events-service/README.md),
[`dashboard/README.md`](dashboard/README.md).

---

## Benchmarks

Full methodology and every number below are in [docs/benchmarks.md](docs/benchmarks.md)
— nothing here is estimated, all of it came from actually running the code. **All rows
below ran on one shared WSL2 VM (20 logical CPUs), every service on the same host,
CPU-only inference, one `inference-worker` replica**, unless a row says otherwise — see
[Limitations](#limitations) for what that hardware choice means for the numbers.

### Results

| Result | Hardware / conditions | Outcome |
|---|---|---|
| Ingest CPU usage, 1 stream | Python `frame-reader` vs `ingest-cpp`, same host, same video | 5.4% → 3.5% (**-35%**) |
| Ingest peak memory, 1 stream | Same as above | 175.2MB → 99.9MB (**-43%**) |
| Ingest achieved fps/stream (target 10) | Same as above | 9.30 → 9.85 |
| End-to-end pipeline latency, 1 simulated camera | **Single shared CPU-only host**, 1 `inference-worker` replica, real YOLO inference | p50 25.1s, p95 32.9s, 0 frames dropped |
| End-to-end pipeline latency, 16 simulated cameras | Same single-host, CPU-only, 1-replica conditions | p50 17.8s, p95 28.8s, 0 frames dropped |
| End-to-end pipeline latency, 16 simulated cameras (different hardware) | **4x NVIDIA RTX 3050, one per machine**, 4 `inference-worker` replicas, no frame sampling — *logs not saved, re-run planned* | p95 0.9-1.3s across runs |
| Query API throughput (`GET /api/events?limit=20`, unfiltered) | 20 concurrent VUs, k6, ~4,100 events in Postgres | 347,170 requests, 0.00% errors, 4,822 req/s, p95 5.28ms |
| Same query, at realistic scale | 20 concurrent VUs, k6, 104,257 events in Postgres | 12,825 requests, 0.00% errors, 177 req/s, p95 124.27ms |
| Filtered query, index impact | `EXPLAIN ANALYZE`, 104,257 events, `WHERE camera_id = 'cam1' ORDER BY captured_at DESC LIMIT 20` | 9.109ms (no index) → 0.090ms (with index), **~101x faster** |
| Frame loss on worker crash | 60 frames published, 3 real `stream.main` workers, worker-1 hard-killed mid-stream, single run | 60/60 delivered, 0 lost |

The gap between the ingest-stage CPU/memory numbers and the single-host pipeline
latency is deliberate, not a typo: `ingest-cpp` itself is fast and cheap, but that
pipeline run's latency is dominated by one CPU-bound `inference-worker` instance
already near-saturated by a single real camera running continuously throughout
testing — camera count barely moves the number, because the bottleneck isn't ingest or
camera count, it's inference throughput on CPU. **That 28.8s number and the 0.9-1.3s GPU
number are two different hardware configurations, not conflicting measurements of the
same thing** — see [Multi-machine GPU run](docs/benchmarks.md#multi-machine-gpu-run) in
`docs/benchmarks.md` for the full hardware/methodology writeup and why the GPU run's
raw logs weren't kept. The unfiltered-query regression (4,822 → 177 req/s) is a genuine
finding, not a measurement error: neither existing Postgres index helps a query with no
filter, so it falls back to a full table scan once the table is large — see
`docs/benchmarks.md` for the full `EXPLAIN ANALYZE` breakdown.

---

## Design decisions

### Redis Streams vs Kafka

Redis Streams, not Kafka. The real reason is scope-appropriate complexity: Kafka's
value — partition-level ordering guarantees, log compaction, multi-datacenter
replication, a separate broker cluster to operate — pays off at a scale and
organizational size this project doesn't have. Redis Streams gives the two primitives
this pipeline actually needs (an append-only log, and consumer groups for competing
consumers with per-message ack/retry) without adding a second piece of infrastructure
next to the Redis instance already needed for other things. The trade I'm accepting:
Kafka scales to far more partitions/throughput and has a richer ecosystem (Kafka
Connect, Streams API, schema registry) — the right call if this needed multiple
independent consumer applications reading the same topic at very different rates, which
it doesn't yet.

### Consumer groups and at-least-once delivery

Both stream-consuming services (`inference-worker` on `frames`, `events-service` on
`detections`) use a Redis consumer group and ack only after the message's side effects
are fully durable elsewhere — `inference-worker` acks a frame only once its detections
are published *and* its snapshot is uploaded; `events-service` acks a detection only
after it's been inserted into Postgres. Acking last, not first, is what makes this
at-least-once rather than at-most-once: a crash between "did the work" and "acked"
means the work gets redone by another consumer (via `XAUTOCLAIM`), not lost. The
cost is possible duplicate delivery, which is why the next decision exists.

### Idempotent writes

Because delivery is at-least-once, `events-service` has to tolerate seeing the same
`event_id` twice. `EventRepository.insertIfAbsent` is a single
`INSERT ... ON CONFLICT (id) DO NOTHING`, so a redelivered detection is a no-op insert
instead of a duplicate row or a race-prone "check then insert." The dashboard is only
notified over WebSocket when the insert actually added a row, so a redelivery is
invisible to the UI too.

### Keyset pagination

`GET /api/events` paginates with an opaque cursor encoding `(captured_at, id)` of the
last row seen, not `OFFSET`/`LIMIT`. `OFFSET 10000` makes Postgres walk and discard
10,000 rows every time, and rows inserted between two page requests shift everything
after them — you can skip or repeat rows on a feed that's still being written to.
Keyset pagination reads `WHERE (captured_at, id) < (?, ?) ORDER BY captured_at DESC, id
DESC LIMIT ?`, which is a constant-cost index seek at any page depth and is stable under
concurrent inserts, which matters here because events never stop arriving.

### Index choices

Two indexes, `(camera_id, captured_at DESC)` and `(type, captured_at DESC)`, chosen to
match the two real filtered-list queries the API actually runs (filter by camera / by
detection type, newest first) with the sort direction matching `DESC` exactly, so
Postgres can walk the index in order instead of sorting the result set.

### Dropping frames for backpressure

`ingest-cpp`'s ring buffer drops the *oldest* buffered frame when a camera's capture
thread outpaces its publisher thread, instead of blocking capture or growing the queue
unbounded. A several-seconds-stale surveillance frame is worth less than a fresh one for
this use case, and blocking the capture thread would desync `cv::VideoCapture`'s own
internal buffering — better to lose an old frame than jam the pipe. This is a
backpressure policy the ingest stage enforces at the edge; it's a different mechanism
from the at-least-once guarantee further downstream, which protects frames that *did*
make it into Redis.

### Java for the events service, C++ for ingest

Covered in [Tech stack](#tech-stack) above — in short, Java/Spring where the logic is
(idempotency, pagination, REST/WebSocket surface, schema migrations), C++ where the
constraint is (continuous, many-threaded, latency-sensitive camera I/O).

---

## What I would do next

- **Kafka**, if this needed to scale past one Redis instance's throughput ceiling or
  support multiple independent consumer applications reading the same event stream at
  different rates — not needed yet, but the consumer-group abstraction used today would
  translate directly.
- **Kubernetes**, to replace Compose's single-host `--scale` with real scheduling,
  rolling deploys, and per-service resource limits/autoscaling — Compose was the right
  choice for "one command, one host," not for production placement decisions.
- **Model batching on GPU**, since the benchmark above shows the real bottleneck is one
  CPU-bound inference worker already saturated by a single camera — batching frames
  across cameras onto a GPU, rather than adding more CPU replicas, is the next lever on
  pipeline latency.
- **Auth**, on both the REST API and the WebSocket topic — there is currently none, which
  is fine for a local/demo stack but not for anything internet-facing.

---

## What I built vs. the hackathon team

This project started at **Changethon, IIT Roorkee 2026** as a team hackathon build: the
multi-model YOLO detection stack (`ai_models/`), the Phase 1 training pipeline (`ml/`),
and the original "upload a clip → analyze → read a report" dashboard and FastAPI
backend. That work is real and is still in this repo, documented under
[AI models & training pipeline](#ai-models--training-pipeline) below.

**Everything in the live pipeline described in this README — the entire
[Architecture](#architecture) section — I designed and built myself**, independently of
the hackathon, as a from-scratch rewrite: the C++ ingest service and its ring buffer,
the Redis Streams contract between producer and consumers, the Java/Spring Boot events
service (idempotent writes, keyset pagination, REST + WebSocket), the new dashboard
pages that consume them (live alerts, event history, event detail, camera status,
stats), the Docker Compose stack wiring all of it together with health checks, the CI
workflows for all four services, and the k6 load tests behind every number in
[Benchmarks](#benchmarks).

---

## Limitations

Said plainly, so nothing above is read as more conclusive than it is:

- **The worker-crash resilience result is a single run.** 60 frames, one kill, 0 lost —
  a real result, but one run. It demonstrates the recovery mechanism works, not that it
  always will under every timing and load condition; it hasn't been repeated across
  multiple runs or at higher camera counts.
- **Detection accuracy (mAP50 = 0.364) was trained and measured by my hackathon
  teammates**, not by me, as part of the original Phase 1 pipeline — see
  [What I built vs. the hackathon team](#what-i-built-vs-the-hackathon-team). I didn't
  retrain or revalidate Model A.
- **The Docker Compose stack has not been tested on a fresh machine** — every run in
  this README and in `docs/benchmarks.md` happened on the same development machine,
  which already had model weights, images and volumes in place. A true clean-clone
  `docker compose up --build` on different hardware may surface issues this testing
  wouldn't catch.
- **All load-tested workers ran on a local network.** The CPU baseline ran on one
  shared host; the GPU run used separate machines, but still on the same local network
  — none of this measures real cross-region or cloud network latency, which a
  genuinely distributed deployment would add.
- **Multi-machine GPU result (0.9-1.3s p95) was measured on college lab hardware
  without saved raw logs.** The number is real — observed directly during the run —
  but there's no committed log to re-derive it from, unlike every other number in this
  README. A re-run with `benchmarks/gpu_run.sh`, which saves full raw output and
  machine info, is planned; see
  [Multi-machine GPU run](docs/benchmarks.md#multi-machine-gpu-run) for details.

---

## Repository layout

```
Drishti-gaurd/
├── ingest-cpp/                  # C++17 camera-ingest service → Redis Stream "frames"
│   ├── include/ingest/          # ring_buffer.hpp, camera_capture.hpp, video_source.hpp, ...
│   ├── src/ · tests/            # GoogleTest suite
│   └── config/cameras.example.json
├── inference-worker/            # FastAPI analysis API (legacy) + Redis Streams consumer
│   ├── stream/                  # config.py · messages.py · storage.py (MinIO/S3) · consumer.py · main.py
│   ├── app/                     # legacy upload/analyze/files API, pipeline, risk scoring
│   ├── ai_models/                # multi-model layer (hackathon-era)    → ai_models/README.md
│   └── ml/                       # Phase 1 training pipeline (hackathon-era) → ml/README.md
├── events-service/              # Java 25 / Spring Boot — consumes "detections", REST + WebSocket
│   └── src/main/java/com/drishtiguard/events/
│       ├── consumer/            # DetectionStreamListener (XREADGROUP → upsert → broadcast → XACK)
│       ├── api/                 # EventController, CameraController, StatsController
│       ├── service/              # EventService, PageCursor (keyset pagination)
│       └── repository/          # idempotent SQL (ON CONFLICT ... DO NOTHING)
├── dashboard/                   # React 19 + Vite 6 + Tailwind v4
│   └── src/app/pages/pipeline/  # LiveAlertsPage · EventHistoryPage · EventDetailPage · CameraStatusPage · PipelineStatsPage
├── benchmarks/                  # compare_readers.py, sample_video.mp4 (committed test fixture)
├── loadtest/                    # k6 scripts: query-api.js, run_pipeline_sweep.sh
├── docs/                        # architecture.md, benchmarks.md, deploy.md, stream_contract.md, screenshots/
├── docker-compose.yml            # redis, minio, postgres, ingest-cpp, inference-worker, events-service, upload-api, dashboard
└── .github/workflows/            # one CI workflow per service
```

Each top-level component has its own README with setup details. Generated content is
never committed: dependencies, datasets, model weights, training runs, uploads and
`.env` files.

---

## Configuration

### `inference-worker/.env`

| Variable | Default | Description |
|---|---|---|
| `HOST` / `PORT` | `0.0.0.0` / `8000` | API bind address |
| `CORS_ORIGINS` | `http://localhost:5173,…` | Allowed frontend origins |
| `DATA_DIR` | `./data` | Uploads, screenshots, JSON store |
| `MAX_UPLOAD_MB` | `10240` | Upload size limit |
| `MONGODB_URL` | *(empty)* | Leave empty to use `data/db_store.json` |
| `YOLO_MODEL` | `yolo11n.pt` | Base detector |
| `CUSTOM_MODEL_PATH` | `../ml/models/phase1/best.pt` | Trained Phase 1 weights |
| `WEAPON_WORLD_MODEL` | `yolov8s-worldv2.pt` | YOLO-World weapon scanner |
| `ENABLE_WEAPON_SCAN` | `true` | Keep on for handgun/rifle accuracy |
| `WEAPON_CONFIDENCE_THRESHOLD` | `0.22` | Weapon scan threshold |
| `CONFIDENCE_THRESHOLD` | `0.45` | General detection threshold |
| `DEVICE` / `USE_GPU` | `cuda` / `true` | Set `cpu` / `false` without a GPU |
| `USE_MASTER_ENGINE` | `true` | Route analysis through `ai_models/` |
| `FRAME_SAMPLE_RATE` | `5` | Analyse every N-th frame |
| `BATCH_SIZE` | `16` | Inference batch size |
| `SIMULATION_MODE` | `false` | Skip loading YOLO weights (for testing the API/UI without models) |
| `REDIS_URL` | `redis://localhost:6379` | Used by the stream consumer (`stream/main.py`) |
| `MINIO_ENDPOINT` / `MINIO_ACCESS_KEY` / `MINIO_SECRET_KEY` | — | Snapshot upload target for the stream consumer |

### `events-service` (environment variables, see `application.yml`)

| Variable | Default | Description |
|---|---|---|
| `DB_URL` / `DB_USER` / `DB_PASSWORD` | — | PostgreSQL connection |
| `REDIS_URL` | — | Source of the `detections` stream |
| `MINIO_ENDPOINT` | — | Docker-internal S3 endpoint, used for real GET/PUT |
| `MINIO_PUBLIC_ENDPOINT` | *(falls back to `MINIO_ENDPOINT`)* | Browser-reachable endpoint used only when generating presigned snapshot URLs |
| `MINIO_BUCKET` | `drishti-snapshots` | Snapshot bucket |

### `dashboard/.env`

| Variable | Default | Description |
|---|---|---|
| `VITE_API_BASE_URL` | *(empty)* | Leave empty with the Vite proxy; set to the API origin for a separate deployment |

---

## API reference

### events-service — `http://localhost:8081`

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/events` | List events, newest first. Query params: `cameraId`, `type`, `from`, `to`, `cursor` (keyset pagination token), `limit` (1-100, default 20) |
| `GET` | `/api/events/{id}` | One event, including a presigned snapshot URL |
| `GET` | `/api/cameras` | Camera list with status and last-seen time |
| `GET` | `/api/stats` | Aggregate counts |
| `GET` | `/actuator/health` | Service health |
| WebSocket | `/ws` (STOMP, topic `/topic/alerts`) | Live push of every newly-saved event |

### Legacy upload-api — `http://127.0.0.1:8000`

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Service health |
| `POST` | `/api/upload` | Upload a video (`multipart/form-data`, field `file`) |
| `POST` | `/api/analyze/{upload_id}` | Start background analysis |
| `GET` | `/api/analyze/{upload_id}/progress` | Poll progress |
| `GET` | `/api/analyze/{upload_id}/results` | Full analysis result JSON |
| `GET` | `/api/files/videos/{upload_id}` | Stream the uploaded video |
| `GET` | `/api/files/screenshots/{upload_id}/{filename}` | Event screenshot |

```bash
curl -F "file=@cctv.mp4" http://127.0.0.1:8000/api/upload
curl -X POST http://127.0.0.1:8000/api/analyze/<upload_id>
curl "http://localhost:8081/api/events?limit=20"
```

---

## AI models & training pipeline

Built during the hackathon; unchanged by this rewrite except where noted.

| Model | Purpose | Status | Classes / output |
|---|---|---|---|
| **A: Security Threats** | Weapons, people, vehicles | ✅ Trained (Phase 1, **frozen**) | Person, Handgun, Knife, Vehicle, Bus, Truck, Motorcycle |
| **B: Crowd Behaviour** | Density and crowd levels | ⏳ Heuristic fallback | Crowd, Dense_Crowd, Overcrowding |
| **C: Traffic Monitoring** | Vehicle flow and rash driving | ⏳ Uses Model A vehicles + tracker | Vehicle tracks, speed events |
| **D: Safety Monitoring** | Fire, smoke, masks | ⏳ Phase 1 class filter | Fire, Smoke, Mask, No_Mask |

- Model A weights live at `ai_models/Model_A_SecurityThreats/weights/best.pt`. **Do not retrain or overwrite them.**
- Threat priority: Handgun, Rifle, Fire, Accident and Violence are **critical**. Knife, Fighting and Overcrowding are **high**. Smoke and mask violations are **medium**.
- The Phase 1 training pipeline (`inference-worker/ml/`) is sized for an RTX 3050 6 GB /
  32 GB RAM / 10 GB dataset cap: `download_all.py` → `prepare_all.py` → `train.py`
  (YOLO11m, 100 epochs) → `validate.py` → `export.py` (ONNX + TorchScript).

See [ai_models/README.md](inference-worker/ai_models/README.md) and
[ml/README.md](inference-worker/ml/README.md) for full detail, and
[docs/MULTI_MODEL_ARCHITECTURE.md](docs/MULTI_MODEL_ARCHITECTURE.md) for how the models
merge into one threat score.

---

## Deployment

[docs/deploy.md](docs/deploy.md) walks through deploying the same `docker compose up
--build` stack to a single AWS EC2 instance with real S3 in place of MinIO, including an
honest note on which free-tier instance sizes can and can't run real YOLO inference.

---

## UI and theme

The interface uses an **"Olive Field"** theme: warm cream surfaces, deep olive accents
and soft sage highlights, calm rather than alarming — red, orange and green are reserved
for threat severity so an alert actually stands out.

<table>
  <tr>
    <td><img src="docs/screenshots/dashboard-light.png" alt="Dashboard, light mode" /></td>
    <td><img src="docs/screenshots/dashboard-dark.png" alt="Dashboard, dark mode" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Light</sub></td>
    <td align="center"><sub>Dark</sub></td>
  </tr>
</table>

All tokens are defined in [`dashboard/src/styles/theme.css`](dashboard/src/styles/theme.css).

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Dashboard shows **Backend Offline** | Check `GET /api/health` (upload-api, :8000) and `GET /actuator/health` (events-service, :8081) |
| `events-service` unhealthy for ~90s after `docker compose up` | Expected — JVM boot + Flyway migration under load has been observed up to ~90s; health check `start_period` is 100s |
| No live alerts arriving on the dashboard | Confirm `ingest-cpp` is publishing (`docker compose logs ingest-cpp`) and that `inference-worker` is consuming (`XINFO GROUPS frames` should show low `lag`) |
| CORS errors in the browser | Add your frontend origin to `CORS_ORIGINS` in `inference-worker/.env` |
| `CUDA out of memory` | Lower `BATCH_SIZE`, or set `DEVICE=cpu` / `USE_GPU=false` |
| Model A weights missing | Run `python -m ai_models.setup_models` after Phase 1 training |
| Testing the API/UI without model weights | Set `SIMULATION_MODE=true` in `inference-worker/.env` |

---

<div align="center">
<sub>DrishtiGuard · Safer journeys. Stronger security.</sub>
</div>
