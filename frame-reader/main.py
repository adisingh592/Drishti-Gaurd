"""Entrypoint: one thread per camera, each publishing to the shared "frames" stream.

Temporary stand-in for ingest-cpp/. A camera "source" is either a video file
path (looped forever, so a short test clip behaves like a continuous feed) or
an integer webcam index.
"""

from __future__ import annotations

import logging
import threading
import time

import cv2
import redis

from config import Camera, Config, load_config
from reader import build_frame_fields, now_ms, publish_frame

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
logger = logging.getLogger("frame_reader")


def open_capture(source: str) -> cv2.VideoCapture:
    # A plain integer string means "webcam index"; anything else is a file/URL.
    if source.isdigit():
        return cv2.VideoCapture(int(source))
    return cv2.VideoCapture(source)


def run_camera(camera: Camera, config: Config, redis_client: redis.Redis, stop_event: threading.Event) -> None:
    frame_id = 0
    frame_interval = 1.0 / config.target_fps if config.target_fps > 0 else 0.0
    cap = open_capture(camera.source)
    if not cap.isOpened():
        logger.error("camera=%s could not open source=%s", camera.camera_id, camera.source)
        return

    logger.info("camera=%s started source=%s", camera.camera_id, camera.source)
    while not stop_event.is_set():
        ret, frame = cap.read()
        if not ret:
            # Loop a finite video file so it behaves like a continuous camera feed.
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue

        h, w = frame.shape[:2]
        if w > config.resize_width:
            scale = config.resize_width / w
            frame = cv2.resize(frame, (config.resize_width, int(h * scale)))

        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, config.jpeg_quality])
        if not ok:
            continue

        fields = build_frame_fields(camera.camera_id, frame_id, now_ms(), buf.tobytes())
        publish_frame(redis_client, config.frames_stream, config.frames_maxlen, fields)
        frame_id += 1

        if frame_interval:
            time.sleep(frame_interval)

    cap.release()
    logger.info("camera=%s stopped", camera.camera_id)


def main() -> None:
    config = load_config()
    redis_client = redis.from_url(config.redis_url)
    stop_event = threading.Event()

    threads = [
        threading.Thread(target=run_camera, args=(camera, config, redis_client, stop_event), daemon=True)
        for camera in config.cameras
    ]
    for t in threads:
        t.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop_event.set()
        for t in threads:
            t.join(timeout=5)


if __name__ == "__main__":
    main()
