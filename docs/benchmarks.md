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
