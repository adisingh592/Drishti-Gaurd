package com.drishtiguard.events.api.dto;

import com.fasterxml.jackson.annotation.JsonRawValue;
import com.drishtiguard.events.domain.Event;
import java.time.Instant;
import java.util.UUID;

/** List-view shape — deliberately has no presigned URL; see EventDetailDto for why. */
public record EventSummaryDto(
        UUID id,
        String cameraId,
        String type,
        double confidence,
        @JsonRawValue String bbox,
        String snapshotKey,
        Instant capturedAt,
        Instant detectedAt) {

    public static EventSummaryDto from(Event e) {
        return new EventSummaryDto(
                e.getId(),
                e.getCameraId(),
                e.getType(),
                e.getConfidence(),
                e.getBbox(),
                e.getSnapshotKey(),
                e.getCapturedAt(),
                e.getDetectedAt());
    }
}
