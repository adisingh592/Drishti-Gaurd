package com.drishtiguard.events.api.dto;

import java.time.Instant;
import java.util.Map;

public record StatsResponse(Instant from, Instant to, Map<String, Long> byType, Map<String, Long> byCamera) {}
