package com.drishtiguard.events.api.dto;

import java.util.List;

public record EventListResponse(List<EventSummaryDto> items, String nextCursor) {}
