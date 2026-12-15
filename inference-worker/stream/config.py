"""Environment-variable config for the Redis Streams consumer worker.

The YOLO model path itself is deliberately NOT duplicated here — it's already
configured via CUSTOM_MODEL_PATH / USE_MASTER_ENGINE in app.config.Settings
(see inference-worker/.env), and app.services.pipeline.get_detector() reuses
that exact settings object. This file only covers the streaming-specific
pieces: Redis, stream names, consumer-group tuning, and MinIO.
"""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass


@dataclass(frozen=True)
class StreamConfig:
    redis_url: str
    frames_stream: str
    detections_stream: str
    consumer_group: str
    consumer_name: str
    detections_maxlen: int

    read_count: int
    read_block_ms: int

    claim_idle_ms: int
    claim_interval_s: float

    minio_endpoint: str
    minio_access_key: str
    minio_secret_key: str
    minio_bucket: str
    minio_secure: bool


def _default_consumer_name() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def load_stream_config() -> StreamConfig:
    return StreamConfig(
        redis_url=os.environ.get("REDIS_URL", "redis://localhost:6379"),
        frames_stream=os.environ.get("FRAMES_STREAM", "frames"),
        detections_stream=os.environ.get("DETECTIONS_STREAM", "detections"),
        consumer_group=os.environ.get("CONSUMER_GROUP", "yolo-workers"),
        consumer_name=os.environ.get("CONSUMER_NAME", _default_consumer_name()),
        detections_maxlen=int(os.environ.get("DETECTIONS_MAXLEN", "5000")),
        read_count=int(os.environ.get("READ_COUNT", "8")),
        read_block_ms=int(os.environ.get("READ_BLOCK_MS", "2000")),
        claim_idle_ms=int(os.environ.get("CLAIM_IDLE_MS", "30000")),
        claim_interval_s=float(os.environ.get("CLAIM_INTERVAL_S", "10")),
        minio_endpoint=os.environ.get("MINIO_ENDPOINT", "http://localhost:9000"),
        minio_access_key=os.environ.get("MINIO_ACCESS_KEY", "minioadmin"),
        minio_secret_key=os.environ.get("MINIO_SECRET_KEY", "minioadmin"),
        minio_bucket=os.environ.get("MINIO_BUCKET", "drishti-snapshots"),
        minio_secure=os.environ.get("MINIO_SECURE", "false").lower() == "true",
    )
