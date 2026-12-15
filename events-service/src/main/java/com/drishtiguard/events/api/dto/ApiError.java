package com.drishtiguard.events.api.dto;

import java.time.Instant;
import java.util.List;

/** Consistent error shape for every 4xx/5xx response this service returns. */
public record ApiError(Instant timestamp, int status, String error, String message, String path, List<String> fieldErrors) {

    public static ApiError of(int status, String error, String message, String path) {
        return new ApiError(Instant.now(), status, error, message, path, null);
    }

    public static ApiError validation(String path, List<String> fieldErrors) {
        return new ApiError(Instant.now(), 400, "Bad Request", "Validation failed", path, fieldErrors);
    }
}
