# Benchmarks

## Baseline

Measured by `benchmarks/baseline.py` on 2026-12-15 08:30 UTC, against the pre-rewrite upload-and-analyze
pipeline (`inference-worker/app/services/pipeline.py`). "Per camera" below means
per analyzed video source — there is no live multi-camera ingestion yet; that
distinction starts to matter once `ingest-cpp` lands.

- Source: `baseline:sample_video.mp4`
- Frames processed: 160
- Wall time: 63.16s

| Metric | avg | p50 | p95 |
|---|---|---|---|
| Frames/sec (throughput) | 2.53 | — | — |
| YOLO inference latency (ms) | 318.9 | 317.9 | 345.1 |
| Capture-to-result latency (ms) | 6306.4 | 6307.0 | 6739.5 |

```
source: baseline:sample_video.mp4
frames processed: 160  wall time: 63.16s

metric                             avg       p50       p95
frames/sec (throughput)           2.53
YOLO inference latency (ms)      318.9     317.9     345.1
capture-to-result latency (ms)    6306.4    6307.0    6739.5
```
