package com.drishtiguard.events.consumer;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

/**
 * One row from the Redis "detections" stream, decoded per the field contract
 * in docs/stream_contract.md. {@code frame_id} is part of that contract but
 * isn't stored in Postgres, so it's not kept here.
 */
record DetectionMessage(
        UUID eventId,
        String cameraId,
        String type,
        double confidence,
        String bbox,
        String snapshotKey,
        Instant capturedAt,
        Instant detectedAt) {

    static DetectionMessage from(Map<String, String> fields) {
        return new DetectionMessage(
                UUID.fromString(fields.get("event_id")),
                fields.get("camera_id"),
                fields.get("type"),
                Double.parseDouble(fields.get("confidence")),
                fields.get("bbox"),
                fields.get("snapshot_key"),
                Instant.ofEpochMilli(Long.parseLong(fields.get("captured_at"))),
                Instant.ofEpochMilli(Long.parseLong(fields.get("detected_at"))));
    }
}
