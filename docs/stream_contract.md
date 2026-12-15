# Redis Streams contract (Phase 1)

This is the wire contract between the frame producer (today: `frame-reader/`,
temporary Python; later: `ingest-cpp/`) and the frame consumers (`inference-worker`
running `stream/main.py`). Keeping this documented and letting each side encode/decode
independently — rather than sharing Python code between them — matters because
`frame-reader` is explicitly temporary and will be replaced by a C++ service that
can't import Python modules anyway.

## Stream `frames`

Written by the frame producer with `XADD frames MAXLEN ~ <N> * field value ...`.
`~` (approximate trimming) is used instead of exact trimming so Redis doesn't have
to scan/trim precisely on every write — it trims in big chunks, which is cheaper
and the few extra entries it keeps briefly don't matter for a bounded live stream.

| Field | Type | Meaning |
|---|---|---|
| `camera_id` | UTF-8 string | Stable per-camera identifier |
| `frame_id` | UTF-8 string (integer) | Monotonic per-camera sequence number, starting at 0 |
| `captured_at` | UTF-8 string (integer) | Epoch milliseconds when the frame was captured |
| `jpeg` | raw bytes | JPEG-encoded frame |

## Stream `detections`

Written by the inference worker, one message per detected object (a frame with
zero detections writes nothing). `XADD detections MAXLEN ~ <N> * field value ...`.

| Field | Type | Meaning |
|---|---|---|
| `event_id` | UTF-8 string (UUID4) | Unique id for this detection |
| `camera_id` | UTF-8 string | Copied from the source frame |
| `frame_id` | UTF-8 string (integer) | Copied from the source frame |
| `captured_at` | UTF-8 string (integer) | Copied from the source frame (epoch ms) |
| `detected_at` | UTF-8 string (integer) | Epoch ms when this detection was produced |
| `type` | UTF-8 string | Detected class name (e.g. `Person`, `Gun`) |
| `confidence` | UTF-8 string (float) | Detector confidence, 0–1 |
| `bbox` | UTF-8 string (JSON) | `[x, y, w, h]` — top-left + size, pixels |
| `snapshot_key` | UTF-8 string | Object key of the uploaded JPEG snapshot in MinIO/S3 |

## Consumer group

- Group name: `yolo-workers`, created on stream `frames` (`XGROUP CREATE ... MKSTREAM`).
- Each worker process picks its own consumer name (defaults to `hostname:pid`) so
  multiple replicas never collide.
- A worker reads with `XREADGROUP GROUP yolo-workers <consumer> COUNT n BLOCK b STREAMS frames >`.
- **A worker acks a frame (`XACK`) only after every detection for that frame has
  been published to `detections` and its snapshot uploaded.** If the worker dies
  before that, the message stays pending and unacked.
- Every `CLAIM_INTERVAL_S` seconds (and once at startup), a worker runs
  `XAUTOCLAIM frames yolo-workers <consumer> <CLAIM_IDLE_MS> 0-0` to take over any
  message that's been pending (claimed by some consumer, never acked) for more than
  `CLAIM_IDLE_MS` (default 30000) — i.e. a frame whose original worker likely died.
  Claimed messages are processed exactly like freshly-read ones.

This is **at-least-once delivery**: if a worker crashes after publishing a
detection but before acking, another worker will later reprocess the same frame
and publish the same detection again (with a new `event_id`). The system tolerates
duplicate detections; it does not tolerate losing a frame. See
[docs/MULTI_MODEL_ARCHITECTURE.md](MULTI_MODEL_ARCHITECTURE.md) for why ack-after-publish,
not ack-after-read, is the ordering that makes this true.
