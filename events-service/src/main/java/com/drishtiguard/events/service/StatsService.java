package com.drishtiguard.events.service;

import com.drishtiguard.events.api.dto.StatsResponse;
import com.drishtiguard.events.repository.EventRepository;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;

@Service
public class StatsService {

    private final EventRepository eventRepository;

    public StatsService(EventRepository eventRepository) {
        this.eventRepository = eventRepository;
    }

    public StatsResponse getStats(Instant from, Instant to) {
        // The repository queries always need concrete bounds — see EventRepository's
        // Javadoc on why an optional-null bind parameter breaks on Postgres — so an
        // absent "from"/"to" is widened here to the full range instead.
        Instant effectiveFrom = from != null ? from : Instant.EPOCH;
        Instant effectiveTo = to != null ? to : Instant.now();

        Map<String, Long> byType = toMap(eventRepository.countByType(effectiveFrom, effectiveTo));
        Map<String, Long> byCamera = toMap(eventRepository.countByCamera(effectiveFrom, effectiveTo));
        return new StatsResponse(from, to, byType, byCamera);
    }

    private Map<String, Long> toMap(List<Object[]> rows) {
        Map<String, Long> result = new LinkedHashMap<>();
        for (Object[] row : rows) {
            result.put((String) row[0], (Long) row[1]);
        }
        return result;
    }
}
