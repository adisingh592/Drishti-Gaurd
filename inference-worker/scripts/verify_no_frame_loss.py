"""Manual resilience drill for Phase 1: publish frames, run 3 worker processes,
hard-kill one mid-stream, and check whether every frame still gets processed.

Not a pytest test — it spawns real OS subprocesses and takes real wall-clock
time (model "loading", claim intervals). Run it directly:

    python scripts/verify_no_frame_loss.py

Requires a reachable Redis (REDIS_URL) and an S3-compatible endpoint
(MINIO_ENDPOINT) — e.g. `moto_server -p 5001` stands in for MinIO here, since
no real MinIO/Docker is available in this environment. Workers run with
SIMULATION_MODE=true so they exercise the real streaming/consumer code without
needing GPU model weights loaded three times over.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import redis

WORKER_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKER_ROOT))

NUM_FRAMES = 60
NUM_WORKERS = 3
FRAMES_STREAM = "verify_frames"
DETECTIONS_STREAM = "verify_detections"
GROUP = "verify-workers"
CLAIM_IDLE_MS = 3000
CLAIM_INTERVAL_S = 1


def tiny_jpeg() -> bytes:
    img = np.zeros((4, 4, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def worker_env(name: str, redis_url: str, minio_endpoint: str) -> dict:
    env = os.environ.copy()
    env.update(
        REDIS_URL=redis_url,
        FRAMES_STREAM=FRAMES_STREAM,
        DETECTIONS_STREAM=DETECTIONS_STREAM,
        CONSUMER_GROUP=GROUP,
        CONSUMER_NAME=name,
        CLAIM_IDLE_MS=str(CLAIM_IDLE_MS),
        CLAIM_INTERVAL_S=str(CLAIM_INTERVAL_S),
        READ_BLOCK_MS="500",
        MINIO_ENDPOINT=minio_endpoint,
        MINIO_ACCESS_KEY="testing",
        MINIO_SECRET_KEY="testing",
        MINIO_BUCKET="verify-snapshots",
        SIMULATION_MODE="true",
        USE_MASTER_ENGINE="false",
        ENABLE_WEAPON_SCAN="false",
    )
    return env


def main() -> None:
    redis_url = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379")
    minio_endpoint = os.environ.get("MINIO_ENDPOINT", "http://127.0.0.1:5001")
    r = redis.from_url(redis_url)

    print(f"Cleaning up any previous run's streams ({FRAMES_STREAM}, {DETECTIONS_STREAM})...")
    r.delete(FRAMES_STREAM, DETECTIONS_STREAM)

    print(f"Publishing {NUM_FRAMES} frames to '{FRAMES_STREAM}'...")
    jpeg = tiny_jpeg()
    for frame_id in range(NUM_FRAMES):
        r.xadd(FRAMES_STREAM, {"camera_id": "cam1", "frame_id": str(frame_id), "captured_at": str(frame_id), "jpeg": jpeg})

    print(f"Starting {NUM_WORKERS} worker processes...")
    procs = [
        subprocess.Popen(
            [sys.executable, "-m", "stream.main"],
            cwd=str(WORKER_ROOT),
            env=worker_env(f"worker-{i+1}", redis_url, minio_endpoint),
        )
        for i in range(NUM_WORKERS)
    ]

    try:
        time.sleep(2.0)  # let them start consuming
        victim = procs[0]
        print(f"Hard-killing worker-1 (pid={victim.pid}) mid-stream...")
        victim.kill()

        deadline = time.monotonic() + 30
        lag, pending = None, None
        while time.monotonic() < deadline:
            groups = r.xinfo_groups(FRAMES_STREAM)
            info = next(g for g in groups if g["name"] == GROUP.encode())
            lag, pending = info.get("lag"), info["pending"]
            print(f"  lag={lag} pending={pending}")
            if lag == 0 and pending == 0:
                break
            time.sleep(1.0)

        stream_len = r.xlen(FRAMES_STREAM)
        detections_count = r.xlen(DETECTIONS_STREAM)
        print()
        print(f"frames published:   {NUM_FRAMES}")
        print(f"frames in stream:   {stream_len}")
        print(f"final lag:          {lag}")
        print(f"final pending:      {pending}")
        print(f"detections written: {detections_count}")

        if lag == 0 and pending == 0:
            print("\nRESULT: PASS - every published frame was delivered and acked, despite killing a worker.")
        else:
            print("\nRESULT: FAIL - some frames were never fully processed within the timeout.")
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    main()
