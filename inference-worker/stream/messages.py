"""Pure encode/decode helpers for the "frames" and "detections" streams.

See docs/stream_contract.md for the field list these implement. Kept free of
any Redis or detector calls so they're trivial to unit test.
"""

from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class FrameMessage:
    stream_id: str
    camera_id: str
    frame_id: int
    captured_at: int
    jpeg: bytes


def decode_frame_fields(stream_id: bytes | str, raw: dict) -> FrameMessage:
    """Decodes a raw XREADGROUP/XAUTOCLAIM entry (bytes keys/values) into a FrameMessage.

    Every field except `jpeg` is text; `jpeg` must stay raw bytes, which is why
    the Redis client for this stream must NOT use decode_responses=True.
    """

    def text(key: bytes) -> str:
        value = raw[key] if key in raw else raw[key.decode()]
        return value.decode("utf-8") if isinstance(value, bytes) else value

    def blob(key: bytes) -> bytes:
        value = raw[key] if key in raw else raw[key.decode()]
        return value if isinstance(value, bytes) else value.encode("latin-1")

    sid = stream_id.decode("utf-8") if isinstance(stream_id, bytes) else stream_id
    return FrameMessage(
        stream_id=sid,
        camera_id=text(b"camera_id"),
        frame_id=int(text(b"frame_id")),
        captured_at=int(text(b"captured_at")),
        jpeg=blob(b"jpeg"),
    )


def bbox_xyxy_to_xywh(bbox: tuple[float, float, float, float]) -> list[float]:
    x1, y1, x2, y2 = bbox
    return [x1, y1, x2 - x1, y2 - y1]


def encode_detection_fields(
    *,
    event_id: str,
    camera_id: str,
    frame_id: int,
    captured_at: int,
    detected_at: int,
    type_: str,
    confidence: float,
    bbox_xywh: list[float],
    snapshot_key: str,
) -> dict:
    return {
        "event_id": event_id,
        "camera_id": camera_id,
        "frame_id": str(frame_id),
        "captured_at": str(captured_at),
        "detected_at": str(detected_at),
        "type": type_,
        "confidence": str(confidence),
        "bbox": json.dumps(bbox_xywh),
        "snapshot_key": snapshot_key,
    }
