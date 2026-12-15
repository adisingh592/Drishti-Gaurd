package com.drishtiguard.events.api;

import com.drishtiguard.events.api.dto.EventDetailDto;
import com.drishtiguard.events.api.dto.EventListResponse;
import com.drishtiguard.events.service.EventService;
import io.swagger.v3.oas.annotations.Operation;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import java.time.Instant;
import java.util.UUID;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

@RestController
@RequestMapping("/api/events")
@Validated
public class EventController {

    private final EventService eventService;

    public EventController(EventService eventService) {
        this.eventService = eventService;
    }

    @GetMapping
    @Operation(summary = "List events, newest first, with optional filters and keyset-cursor pagination")
    public EventListResponse listEvents(
            @RequestParam(required = false) String cameraId,
            @RequestParam(required = false) String type,
            @RequestParam(required = false) Instant from,
            @RequestParam(required = false) Instant to,
            @RequestParam(required = false) String cursor,
            @RequestParam(defaultValue = "20") @Min(1) @Max(100) int limit) {
        return eventService.listEvents(cameraId, type, from, to, cursor, limit);
    }

    @GetMapping("/{id}")
    @Operation(summary = "Get one event, including a pre-signed snapshot URL")
    public EventDetailDto getEvent(@PathVariable UUID id) {
        return eventService
                .getEvent(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Event not found: " + id));
    }
}
