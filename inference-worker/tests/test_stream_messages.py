from stream.messages import bbox_xyxy_to_xywh, decode_frame_fields, encode_detection_fields


def test_decode_frame_fields_roundtrip_bytes_keys():
    raw = {
        b"camera_id": b"cam1",
        b"frame_id": b"42",
        b"captured_at": b"1700000000000",
        b"jpeg": b"\xff\xd8\xff\xe0fake-jpeg-bytes",
    }
    msg = decode_frame_fields(b"1700000000000-0", raw)

    assert msg.stream_id == "1700000000000-0"
    assert msg.camera_id == "cam1"
    assert msg.frame_id == 42
    assert msg.captured_at == 1700000000000
    assert msg.jpeg == b"\xff\xd8\xff\xe0fake-jpeg-bytes"


def test_decode_frame_fields_jpeg_stays_raw_bytes_not_utf8_decoded():
    raw = {
        b"camera_id": b"cam1",
        b"frame_id": b"0",
        b"captured_at": b"0",
        b"jpeg": bytes([0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10]),  # not valid UTF-8
    }
    msg = decode_frame_fields(b"0-1", raw)
    assert isinstance(msg.jpeg, bytes)
    assert msg.jpeg[0] == 0xFF


def test_bbox_xyxy_to_xywh():
    assert bbox_xyxy_to_xywh((10.0, 20.0, 50.0, 80.0)) == [10.0, 20.0, 40.0, 60.0]


def test_encode_detection_fields_matches_stream_contract():
    fields = encode_detection_fields(
        event_id="abc-123",
        camera_id="cam1",
        frame_id=42,
        captured_at=1700000000000,
        detected_at=1700000000500,
        type_="Gun",
        confidence=0.94,
        bbox_xywh=[10.0, 20.0, 40.0, 60.0],
        snapshot_key="cam1/42/abc-123.jpg",
    )
    assert fields == {
        "event_id": "abc-123",
        "camera_id": "cam1",
        "frame_id": "42",
        "captured_at": "1700000000000",
        "detected_at": "1700000000500",
        "type": "Gun",
        "confidence": "0.94",
        "bbox": "[10.0, 20.0, 40.0, 60.0]",
        "snapshot_key": "cam1/42/abc-123.jpg",
    }
