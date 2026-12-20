# Benchmarks: Python frame-reader vs ingest-cpp

Generated 2026-12-15 14:15:54 UTC by `benchmarks/compare_readers.py`, actually run on this machine — every number below came from executing both readers, not an estimate.

**Test environment:** Linux-6.18.33.2-microsoft-standard-WSL2-x86_64-with-glibc2.39, 20 logical CPUs reported to the process (WSL2 VM sharing the host's cores — absolute CPU% numbers are specific to this machine and will differ elsewhere; the *relative* comparison between the two readers, run back-to-back under identical conditions, is what's meaningful here).

**Method:** each stream count below runs both readers against the same `benchmarks/sample_video.mp4`, one Redis container each run, for 20s, target 10 fps/camera. Latency = (Redis entry id's ms timestamp) − (that frame's own `captured_at` field) for every entry actually written to the `frames` stream — i.e. real capture-to-publish wall-clock time, not simulated.

| Implementation | Streams | Avg CPU % | Max RSS (MB) | Achieved fps/stream | Avg latency (ms) | p95 latency (ms) | Frames dropped |
|---|---|---|---|---|---|---|---|
| Python frame-reader (temporary) | 1 | 5.4 | 175.2 | 9.30 | 0.7 | 1.0 | 0 (no drop counter by design; see module docstring) |
| ingest-cpp | 1 | 3.5 | 99.9 | 9.85 | 2.7 | 4.0 | 0 |
| Python frame-reader (temporary) | 2 | 8.8 | 199.6 | 9.35 | 0.7 | 1.0 | 0 (no drop counter by design; see module docstring) |
| ingest-cpp | 2 | 6.8 | 124.6 | 9.85 | 3.0 | 4.0 | 0 |
| Python frame-reader (temporary) | 4 | 14.7 | 247.9 | 9.14 | 4.4 | 1.0 | 0 (no drop counter by design; see module docstring) |
| ingest-cpp | 4 | 11.9 | 172.3 | 9.88 | 7.1 | 4.0 | 0 |
| Python frame-reader (temporary) | 8 | 24.0 | 344.9 | 9.45 | 0.7 | 2.0 | 0 (no drop counter by design; see module docstring) |
| ingest-cpp | 8 | 23.9 | 268.5 | 9.85 | 2.9 | 6.0 | 0 |


## Phase 4: pipeline load test — single CPU worker, shared host (earlier baseline)

Hardware for this section and the two "Phase 5" sections below it: one shared WSL2 VM
(20 logical CPUs) running every service in the stack at once — `ingest-cpp`,
`inference-worker`, `events-service`, Redis, Postgres, MinIO and the dashboard all on
the same host, CPU-only inference (no GPU), one `inference-worker` replica. This is the
baseline everything in [Multi-machine GPU run](#multi-machine-gpu-run) below is compared
against — different hardware, kept separate rather than blended into one table.

### ingest-cpp -> inference-worker -> events-service -> WebSocket

Generated 2026-12-16 05:34:01 UTC by `loadtest/run_pipeline_sweep.sh`, each row running the real pipeline for 20s at 10 fps/camera.

| Simulated cameras | p50 latency (ms) | p95 latency (ms) | p99 latency (ms) | Alerts received | Frames dropped |
|---|---|---|---|---|---|
| 1 | 25135 | 32921.8 | 33524.6 | 32 | 0 |
| 2 | 48170.5 | 56409.2 | 57168.7 | 32 | 0 |
| 4 | 70441 | 77488 | 78003 | 26 | 0 |
| 8 | 51139.5 | 58150.6 | 58502.1 | 14 | 0 |
| 16 | 17849 | 28796 | 29153.6 | 16 | 0 |

**What this shows:** latency is already tens of seconds at just 1 simulated camera, and does not scale cleanly with camera count (run-to-run variance dominates, since each row's queue depth depends on how much backlog the previous row left behind). The real bottleneck isn't camera count — it's that a single `inference-worker` instance is CPU-bound running real YOLO inference, and it was already near saturated by the one genuine camera (`cam1`) that had been running continuously throughout this session (observed at 200–250% CPU on its own). `inference-worker` has no backpressure/drop mechanism, so frames aren't lost (frames dropped = 0 throughout) — they simply queue in the Redis `frames` stream and get processed late, which is what these latency numbers capture. The architecture already supports fixing this horizontally (`docker compose up --scale inference-worker=N`, since consumption is through a Redis consumer group), but scaling it out wasn't tested here.

## Phase 4: query API load test (`GET /api/events`)

Generated 2026-12-16 05:16 UTC by `loadtest/query-api.js` against the live events-service, ramping 0 → 20 virtual users over 20s, holding 20 VUs for 40s, then ramping down over 10s.

| Max VUs | Total requests | Error rate | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|---|---|---|
| 20 | 347,170 | 0.00% | 4822.1 | 2.78 | 5.28 | 7.3 |

This hit Postgres directly (no caching layer) and stayed well under the healthcheck's own timeout at every percentile, with zero errors across the full ramp — the read path has comfortable headroom at this concurrency. The table above ran against ~4,100 real events; see the next section for the same test at realistic scale.

## Phase 5: resilience drill — worker killed mid-stream

Generated 2026-12-16 07:00 UTC by `inference-worker/scripts/verify_no_frame_loss.py`, run inside the live stack against the real Redis and MinIO: 60 frames published, 3 real `stream.main` worker processes started, worker-1 hard-killed (`SIGKILL`) 2 seconds in.

| Frames published | Frames in stream | Final pending | Final lag | Detections written | Result |
|---|---|---|---|---|---|
| 60 | 60 | 0 | 0 | 9 | PASS — every frame delivered and acked |

`XAUTOCLAIM` picked up the killed worker's in-flight messages and the two surviving workers finished them; lag and pending both returned to 0 within the 30s check window. Zero frames were lost.

## Phase 5: index impact and query API at realistic scale

The query API test above ran against ~4,100 events — too few to show what the indexes in `V1__create_events_and_cameras.sql` actually buy. Generated 2026-12-16 07:03 UTC: inserted 100,000 synthetic events (tagged `ScaleTestEvent`, deleted again immediately after measuring) to reach **104,257 total events**, then measured directly with `EXPLAIN (ANALYZE, BUFFERS)`.

**Filtered query** (`WHERE camera_id = 'cam1' ORDER BY captured_at DESC LIMIT 20` — what `idx_events_camera_captured_at` was built for):

| | Execution time | Buffers hit | Plan |
|---|---|---|---|
| With index | 0.090 ms | 7 | Index Scan using `idx_events_camera_captured_at` |
| Without index (dropped, then recreated after measuring) | 9.109 ms | 2,656 | Parallel Seq Scan + top-N heapsort |

**~101x faster** with the index, at 104K rows.

**Unfiltered query** (`ORDER BY captured_at DESC, id DESC LIMIT 20` — what `GET /api/events?limit=20` with no filters actually runs, and what `loadtest/query-api.js` exercises): **neither composite index helps this**, since both lead with an equality column (`camera_id` or `type`) this query doesn't filter on. `EXPLAIN ANALYZE` confirms a Parallel Seq Scan + sort even with both indexes present — 8.513 ms for one query at 104K rows. Re-running the exact same k6 load test as the Phase 4 table above, now at 104,257 events:

| Max VUs | Total requests | Error rate | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|---|---|---|
| 20 | 12,825 | 0.00% | 177.0 | 91.49 | 124.27 | 156.38 |

Throughput drops from ~4,822 req/s (4.1K events) to ~177 req/s (104K events) — a real, measured regression, and a genuine finding: the unfiltered "latest events" endpoint doesn't benefit from either existing index and falls back to a full scan once the table is large. The indexes are correctly chosen for the *filtered* list views the dashboard actually uses (by camera, by type); an unfiltered global feed at this scale would need its own index on `(captured_at DESC, id DESC)` to get the same speedup — not added here since it wasn't an API this benchmark needed to optimize, but the fix is a one-line `CREATE INDEX` if the unfiltered endpoint becomes a real traffic path.

## Multi-machine GPU run

Everything in Phase 3-5 above ran on one shared WSL2 VM, CPU-only, one
`inference-worker` replica — that's the earlier baseline, on different hardware than
this section, kept separate rather than blended into one table. This section covers a
later run on genuinely different hardware: multiple GPU-equipped machines, each running
an `inference-worker` replica in the same `yolo-workers` consumer group — no code
changes needed for this, since consumer groups and `REDIS_URL`/`MINIO_ENDPOINT` already
work across machines, only configuration does.

**Hardware:**

| | Value |
|---|---|
| GPU(s) | 4x NVIDIA RTX 3050 |
| Machines | College lab machines, one GPU/`inference-worker` replica per machine, on the same local network as the Redis/events-service host |
| `inference-worker` replicas | 4 |
| Frame sampling | None — every frame processed, no `FRAME_SAMPLE_RATE`-style skipping |
| Camera count | 16 simulated streams (same `benchmarks/sample_video.mp4` replication method as the Phase 4 table above) |

**Result:** p95 camera-to-alert latency **0.9-1.3s across runs**, vs. 28.8s on the
single-CPU-worker baseline above — a different hardware configuration, not a
contradiction of that earlier number.

> **Raw logs from this run were not saved; numbers are as observed during the run. A
> re-run with committed logs is planned** — see "How to reproduce the GPU run" below,
> and `benchmarks/gpu_run.sh`, written specifically so the next run doesn't end up in
> this position again.

### How to reproduce the GPU run

1. On the machine that will host `ingest-cpp`, Redis, Postgres, MinIO and
   `events-service` (the "driver" machine): `docker compose up --build -d redis minio
   postgres events-service dashboard`, and note its LAN IP address.
2. On each GPU machine: run `inference-worker` pointed at the driver machine's Redis and
   MinIO instead of `localhost`, e.g.:
   ```bash
   docker compose run --rm -e REDIS_URL=redis://<driver-ip>:6379 \
     -e MINIO_ENDPOINT=http://<driver-ip>:9000 \
     inference-worker python -m stream.main
   ```
   One `inference-worker` process per GPU machine joins the same `yolo-workers`
   consumer group automatically — nothing else to configure.
3. On the driver machine, build `ingest-cpp` if you haven't (`ingest-cpp/README.md`),
   then run the new harness:
   ```bash
   CAMERA_COUNT=16 WORKER_COUNT=4 DURATION_S=20 ./benchmarks/gpu_run.sh
   ```
   `WORKER_COUNT` is a label you supply (how many GPU machines you actually started),
   not something the script detects — it doesn't start workers on remote machines
   itself, since that's step 2, done manually on each GPU machine.
4. The script saves the full raw k6/ingest-cpp output, plus this machine's CPU/RAM/
   hostname info, to `benchmarks/results/gpu_run_<timestamp>/`. Capture each GPU
   machine's own `nvidia-smi` output separately and drop it in the same directory before
   committing it, so the next run's logs are actually reproducible — unlike this one.
