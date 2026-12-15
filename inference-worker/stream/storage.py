"""Uploads detection snapshots to MinIO (or any S3-compatible store) via boto3."""

from __future__ import annotations

import logging

import boto3
from botocore.client import Config as BotoConfig
from botocore.exceptions import ClientError

from stream.config import StreamConfig

logger = logging.getLogger("drishti.stream.storage")


class SnapshotStore:
    def __init__(self, config: StreamConfig) -> None:
        self._bucket = config.minio_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=config.minio_endpoint,
            aws_access_key_id=config.minio_access_key,
            aws_secret_access_key=config.minio_secret_key,
            config=BotoConfig(signature_version="s3v4"),
        )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            logger.info("creating missing bucket %s", self._bucket)
            self._client.create_bucket(Bucket=self._bucket)

    def upload(self, key: str, jpeg_bytes: bytes) -> str:
        self._client.put_object(Bucket=self._bucket, Key=key, Body=jpeg_bytes, ContentType="image/jpeg")
        return key

    @staticmethod
    def snapshot_key(camera_id: str, frame_id: int, event_id: str) -> str:
        return f"{camera_id}/{frame_id}/{event_id}.jpg"
