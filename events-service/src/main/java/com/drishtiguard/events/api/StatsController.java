package com.drishtiguard.events.api;

import com.drishtiguard.events.api.dto.StatsResponse;
import com.drishtiguard.events.service.StatsService;
import io.swagger.v3.oas.annotations.Operation;
import java.time.Instant;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/stats")
public class StatsController {

    private final StatsService statsService;

    public StatsController(StatsService statsService) {
        this.statsService = statsService;
    }

    @GetMapping
    @Operation(summary = "Event counts grouped by type and by camera, over an optional time range")
    public StatsResponse getStats(
            @RequestParam(required = false) Instant from, @RequestParam(required = false) Instant to) {
        return statsService.getStats(from, to);
    }
}
