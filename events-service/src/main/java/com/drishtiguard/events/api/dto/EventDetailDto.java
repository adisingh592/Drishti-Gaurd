package com.drishtiguard.events.api.dto;

import com.fasterxml.jackson.annotation.JsonRawValue;
import java.time.Instant;
import java.util.UUID;

/**
 * Single-event shape — the only one that carries a presigned snapshot URL.
 * The list endpoint deliberately uses {@link EventSummaryDto} instead: presigning
 * is an S3 round trip per URL, and a 100-row page would mean 100 of them for
 * snapshots most callers never open.
 */
public record EventDetailDto(
        UUID id,
        String cameraId,
        String type,
        double confidence,
        @JsonRawValue String bbox,
        String snapshotKey,
        String snapshotUrl,
        Instant snapshotUrlExpiresAt,
        Instant capturedAt,
        Instant detectedAt) {}
