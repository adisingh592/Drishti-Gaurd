package com.drishtiguard.events.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/**
 * A single detection event, written once by {@link com.drishtiguard.events.consumer.DetectionStreamListener}
 * and read many times through the REST API. The id is the detection's own
 * event_id (a UUID produced upstream by the inference worker) — reusing it as
 * the primary key is what makes "insert the same message twice" a no-op.
 */
@Entity
@Table(name = "events")
public class Event {

    @Id
    @Column(name = "id")
    private UUID id;

    @Column(name = "camera_id", nullable = false)
    private String cameraId;

    @Column(name = "type", nullable = false)
    private String type;

    @Column(name = "confidence", nullable = false)
    private double confidence;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "bbox", columnDefinition = "jsonb", nullable = false)
    private String bbox; // JSON array string "[x, y, w, h]" — stored as-is from the stream message

    @Column(name = "snapshot_key", nullable = false)
    private String snapshotKey;

    @Column(name = "captured_at", nullable = false)
    private Instant capturedAt;

    @Column(name = "detected_at", nullable = false)
    private Instant detectedAt;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    protected Event() {
        // JPA
    }

    public Event(
            UUID id,
            String cameraId,
            String type,
            double confidence,
            String bbox,
            String snapshotKey,
            Instant capturedAt,
            Instant detectedAt) {
        this.id = id;
        this.cameraId = cameraId;
        this.type = type;
        this.confidence = confidence;
        this.bbox = bbox;
        this.snapshotKey = snapshotKey;
        this.capturedAt = capturedAt;
        this.detectedAt = detectedAt;
    }

    public UUID getId() {
        return id;
    }

    public String getCameraId() {
        return cameraId;
    }

    public String getType() {
        return type;
    }

    public double getConfidence() {
        return confidence;
    }

    public String getBbox() {
        return bbox;
    }

    public String getSnapshotKey() {
        return snapshotKey;
    }

    public Instant getCapturedAt() {
        return capturedAt;
    }

    public Instant getDetectedAt() {
        return detectedAt;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }
}
