import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reader import build_frame_fields, publish_frame


def test_build_frame_fields_matches_stream_contract():
    fields = build_frame_fields("cam1", 42, 1700000000000, b"\xff\xd8fake-jpeg")
    assert fields == {
        "camera_id": "cam1",
        "frame_id": "42",
        "captured_at": "1700000000000",
        "jpeg": b"\xff\xd8fake-jpeg",
    }


def test_build_frame_fields_frame_id_and_timestamp_are_strings():
    fields = build_frame_fields("cam1", 0, 0, b"")
    assert isinstance(fields["frame_id"], str)
    assert isinstance(fields["captured_at"], str)


def test_publish_frame_uses_approximate_maxlen_trim():
    redis_client = MagicMock()
    fields = build_frame_fields("cam1", 1, 123, b"jpeg-bytes")

    publish_frame(redis_client, "frames", 2000, fields)

    redis_client.xadd.assert_called_once_with("frames", fields, maxlen=2000, approximate=True)
