import boto3
import pytest
from moto import mock_aws

from stream.config import StreamConfig
from stream.storage import SnapshotStore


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
        minio_endpoint="https://s3.amazonaws.com",
        minio_access_key="testing",
        minio_secret_key="testing",
        minio_bucket="drishti-snapshots-test",
        minio_secure=True,
    )


def test_snapshot_key_format():
    key = SnapshotStore.snapshot_key("cam1", 42, "event-abc")
    assert key == "cam1/42/event-abc.jpg"


@mock_aws
def test_upload_creates_bucket_if_missing_and_stores_object():
    config = _config()
    store = SnapshotStore(config)

    key = store.upload("cam1/1/evt.jpg", b"fake-jpeg-bytes")

    assert key == "cam1/1/evt.jpg"
    client = boto3.client("s3", region_name="us-east-1")
    body = client.get_object(Bucket=config.minio_bucket, Key=key)["Body"].read()
    assert body == b"fake-jpeg-bytes"
