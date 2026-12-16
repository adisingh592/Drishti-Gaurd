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


## Phase 4: pipeline load test (ingest-cpp -> inference-worker -> events-service -> WebSocket)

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

This hit Postgres directly (no caching layer) and stayed well under the healthcheck's own timeout at every percentile, with zero errors across the full ramp — the read path has comfortable headroom at this concurrency.
