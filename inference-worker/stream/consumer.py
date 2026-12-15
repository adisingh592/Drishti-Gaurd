"""The Redis Streams consumer loop: XREADGROUP -> detect -> publish -> XACK,
plus XAUTOCLAIM-based recovery of frames an unresponsive worker left pending.
"""

from __future__ import annotations

import logging
import time
import uuid

import cv2
import numpy as np
import redis

from stream.config import StreamConfig
from stream.messages import bbox_xyxy_to_xywh, decode_frame_fields, encode_detection_fields

logger = logging.getLogger("drishti.stream.consumer")


def now_ms() -> int:
    return int(time.time() * 1000)


class StreamConsumer:
    def __init__(self, redis_client: "redis.Redis", detector, snapshot_store, config: StreamConfig) -> None:
        self.redis = redis_client
        self.detector = detector
        self.snapshots = snapshot_store
        self.config = config
        self._running = False

    def ensure_group(self) -> None:
        """Creates the consumer group if it doesn't exist yet. Idempotent."""
        try:
            self.redis.xgroup_create(
                self.config.frames_stream, self.config.consumer_group, id="0", mkstream=True
            )
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def _handle_frame(self, stream_id, raw_fields: dict) -> None:
        msg = decode_frame_fields(stream_id, raw_fields)
        frame = cv2.imdecode(np.frombuffer(msg.jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        detections = self.detector.detect_batch([frame], [msg.frame_id], fps=1.0) if frame is not None else []

        for det in detections:
            event_id = str(uuid.uuid4())
            key = self.snapshots.snapshot_key(msg.camera_id, msg.frame_id, event_id)
            self.snapshots.upload(key, msg.jpeg)
            fields = encode_detection_fields(
                event_id=event_id,
                camera_id=msg.camera_id,
                frame_id=msg.frame_id,
                captured_at=msg.captured_at,
                detected_at=now_ms(),
                type_=det.class_name,
                confidence=det.confidence,
                bbox_xywh=bbox_xyxy_to_xywh(det.bbox),
                snapshot_key=key,
            )
            self.redis.xadd(
                self.config.detections_stream, fields, maxlen=self.config.detections_maxlen, approximate=True
            )

        # The frame is only acked once every detection it produced is durably
        # published — if the worker dies mid-way through the loop above, this
        # line never runs and the frame stays pending for another worker to claim.
        self.redis.xack(self.config.frames_stream, self.config.consumer_group, msg.stream_id)

    def process_entries(self, entries: list) -> tuple[int, int]:
        processed, failed = 0, 0
        for stream_id, raw_fields in entries:
            try:
                self._handle_frame(stream_id, raw_fields)
                processed += 1
            except Exception:
                logger.exception("failed to process frame stream_id=%s", stream_id)
                failed += 1
        return processed, failed

    def claim_stale(self) -> int:
        _next_id, claimed, _deleted = self.redis.xautoclaim(
            self.config.frames_stream,
            self.config.consumer_group,
            self.config.consumer_name,
            min_idle_time=self.config.claim_idle_ms,
            start_id="0-0",
        )
        if claimed:
            logger.info("claimed %d stale frame(s)", len(claimed))
            self.process_entries(claimed)
        return len(claimed)

    def read_new(self) -> list:
        resp = self.redis.xreadgroup(
            self.config.consumer_group,
            self.config.consumer_name,
            {self.config.frames_stream: ">"},
            count=self.config.read_count,
            block=self.config.read_block_ms,
        )
        entries: list = []
        for _stream_name, stream_entries in resp or []:
            entries.extend(stream_entries)
        return entries

    def run_once(self, last_claim_at: float) -> float:
        now = time.monotonic()
        if now - last_claim_at >= self.config.claim_interval_s:
            self.claim_stale()
            last_claim_at = now
        entries = self.read_new()
        if entries:
            self.process_entries(entries)
        return last_claim_at

    def run(self) -> None:
        self.ensure_group()
        self._running = True
        last_claim_at = 0.0  # 0 forces a claim check on the very first iteration
        logger.info(
            "consumer=%s group=%s starting", self.config.consumer_name, self.config.consumer_group
        )
        while self._running:
            last_claim_at = self.run_once(last_claim_at)

    def stop(self) -> None:
        self._running = False
