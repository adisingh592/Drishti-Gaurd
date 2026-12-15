package com.drishtiguard.events.api.dto;

import com.drishtiguard.events.domain.Camera;
import java.time.Instant;

public record CameraDto(String id, String name, String location, String status, Instant lastSeenAt) {

    public static CameraDto from(Camera c) {
        return new CameraDto(c.getId(), c.getName(), c.getLocation(), c.getStatus(), c.getLastSeenAt());
    }
}
