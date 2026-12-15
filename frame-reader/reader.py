"""Pure helpers for building and publishing "frames" stream messages.

Kept free of any camera/OpenCV logic so they're trivial to unit test; main.py
does the actual frame capture and calls into these.
"""

from __future__ import annotations

import time


def build_frame_fields(camera_id: str, frame_id: int, captured_at_ms: int, jpeg: bytes) -> dict:
    """Builds the exact field set documented in docs/stream_contract.md."""
    return {
        "camera_id": camera_id,
        "frame_id": str(frame_id),
        "captured_at": str(captured_at_ms),
        "jpeg": jpeg,
    }


def publish_frame(redis_client, stream: str, maxlen: int, fields: dict) -> bytes:
    """XADDs with approximate MAXLEN trimming so the stream stays memory-bounded."""
    return redis_client.xadd(stream, fields, maxlen=maxlen, approximate=True)


def now_ms() -> int:
    return int(time.time() * 1000)
