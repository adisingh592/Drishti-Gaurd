from unittest.mock import MagicMock, call

import cv2
import numpy as np
import pytest
import redis as redis_module

from app.services.yolo_detector import FrameDetection
from stream.config import StreamConfig
from stream.consumer import StreamConsumer


def _tiny_jpeg_bytes() -> bytes:
    img = np.zeros((4, 4, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def _frame_fields(frame_id: int = 1) -> dict:
    return {
        b"camera_id": b"cam1",
        b"frame_id": str(frame_id).encode(),
        b"captured_at": b"1700000000000",
        b"jpeg": _tiny_jpeg_bytes(),
    }


def _config() -> StreamConfig:
    return StreamConfig(
        redis_url="redis://unused",
        frames_stream="frames",
        detections_stream="detections",
        consumer_group="yolo-workers",
        consumer_name="test-consumer",
        detections_maxlen=100,
        read_count=8,
        read_block_ms=10,
        claim_idle_ms=30000,
        claim_interval_s=10,
        minio_endpoint="http://unused",
        minio_access_key="x",
        minio_secret_key="x",
        minio_bucket="bucket",
        minio_secure=False,
    )


class StubDetector:
    def __init__(self, detections: list[FrameDetection]) -> None:
        self._detections = detections

    def detect_batch(self, frames, frame_numbers, fps):
        return list(self._detections)


class StubSnapshotStore:
    def __init__(self) -> None:
        self.uploaded: list[tuple[str, bytes]] = []

    def upload(self, key: str, jpeg_bytes: bytes) -> str:
        self.uploaded.append((key, jpeg_bytes))
        return key

    @staticmethod
    def snapshot_key(camera_id: str, frame_id: int, event_id: str) -> str:
        return f"{camera_id}/{frame_id}/{event_id}.jpg"


def test_handle_frame_acks_after_publishing_all_detections():
    detections = [
        FrameDetection(1, 0.0, "Person", 0.9, (0, 0, 1, 1)),
        FrameDetection(1, 0.0, "Gun", 0.95, (1, 1, 2, 2)),
    ]
    redis_client = MagicMock()
    consumer = StreamConsumer(redis_client, StubDetector(detections), StubSnapshotStore(), _config())

    consumer._handle_frame(b"1-0", _frame_fields())

    assert redis_client.xadd.call_count == 2
    redis_client.xack.assert_called_once_with("frames", "yolo-workers", "1-0")

    # The ack must come after both detections were published, not before.
    xadd_calls = [c for c in redis_client.mock_calls if c[0] == "xadd"]
    xack_calls = [c for c in redis_client.mock_calls if c[0] == "xack"]
    assert redis_client.mock_calls.index(xadd_calls[-1]) < redis_client.mock_calls.index(xack_calls[0])


def test_handle_frame_with_zero_detections_still_acks():
    redis_client = MagicMock()
    consumer = StreamConsumer(redis_client, StubDetector([]), StubSnapshotStore(), _config())

    consumer._handle_frame(b"1-0", _frame_fields())

    redis_client.xadd.assert_not_called()
    redis_client.xack.assert_called_once_with("frames", "yolo-workers", "1-0")


def test_handle_frame_does_not_ack_if_publish_fails():
    detections = [FrameDetection(1, 0.0, "Person", 0.9, (0, 0, 1, 1))]
    redis_client = MagicMock()
    redis_client.xadd.side_effect = RuntimeError("redis down")
    consumer = StreamConsumer(redis_client, StubDetector(detections), StubSnapshotStore(), _config())

    with pytest.raises(RuntimeError):
        consumer._handle_frame(b"1-0", _frame_fields())

    redis_client.xack.assert_not_called()


def test_process_entries_counts_processed_and_failed():
    redis_client = MagicMock()
    consumer = StreamConsumer(redis_client, StubDetector([]), StubSnapshotStore(), _config())
    good = (b"1-0", _frame_fields(1))
    bad = (b"2-0", {b"camera_id": b"cam1"})  # missing required fields -> decode error

    processed, failed = consumer.process_entries([good, bad])

    assert processed == 1
    assert failed == 1


def test_claim_stale_uses_configured_idle_threshold_and_processes_claimed():
    redis_client = MagicMock()
    redis_client.xautoclaim.return_value = (b"0-0", [(b"3-0", _frame_fields(3))], [])
    consumer = StreamConsumer(redis_client, StubDetector([]), StubSnapshotStore(), _config())

    claimed_count = consumer.claim_stale()

    redis_client.xautoclaim.assert_called_once_with(
        "frames", "yolo-workers", "test-consumer", min_idle_time=30000, start_id="0-0"
    )
    assert claimed_count == 1
    redis_client.xack.assert_called_once_with("frames", "yolo-workers", "3-0")


def test_ensure_group_ignores_busygroup_error():
    redis_client = MagicMock()
    redis_client.xgroup_create.side_effect = redis_module.ResponseError("BUSYGROUP Consumer Group name already exists")
    consumer = StreamConsumer(redis_client, StubDetector([]), StubSnapshotStore(), _config())

    consumer.ensure_group()  # must not raise


def test_ensure_group_reraises_other_errors():
    redis_client = MagicMock()
    redis_client.xgroup_create.side_effect = redis_module.ResponseError("some other failure")
    consumer = StreamConsumer(redis_client, StubDetector([]), StubSnapshotStore(), _config())

    with pytest.raises(redis_module.ResponseError):
        consumer.ensure_group()
