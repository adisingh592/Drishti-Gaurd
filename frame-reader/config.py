"""Environment-variable config for the (temporary) Python frame reader.

This whole service is a stand-in for the future ingest-cpp/ — it exists so
Phase 1 can exercise the Redis Streams pipeline before the C++ ingest service
is written. Every setting that would differ between "a real camera" and "a
test video file" lives here, nowhere else.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Camera:
    camera_id: str
    source: str  # a video file path, or an integer webcam index as a string


@dataclass(frozen=True)
class Config:
    redis_url: str
    frames_stream: str
    frames_maxlen: int
    jpeg_quality: int
    resize_width: int
    target_fps: float
    cameras: tuple[Camera, ...]


def _parse_cameras(raw: str) -> tuple[Camera, ...]:
    """CAMERAS is JSON: [{"camera_id": "cam1", "source": "video.mp4"}, ...]."""
    items = json.loads(raw)
    return tuple(Camera(camera_id=i["camera_id"], source=i["source"]) for i in items)


def load_config() -> Config:
    default_cameras = json.dumps(
        [{"camera_id": "cam1", "source": "/samples/sample_video.mp4"}]
    )
    return Config(
        redis_url=os.environ.get("REDIS_URL", "redis://localhost:6379"),
        frames_stream=os.environ.get("FRAMES_STREAM", "frames"),
        frames_maxlen=int(os.environ.get("FRAMES_MAXLEN", "2000")),
        jpeg_quality=int(os.environ.get("JPEG_QUALITY", "80")),
        resize_width=int(os.environ.get("RESIZE_WIDTH", "640")),
        target_fps=float(os.environ.get("TARGET_FPS", "10")),
        cameras=_parse_cameras(os.environ.get("CAMERAS", default_cameras)),
    )
