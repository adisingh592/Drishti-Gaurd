package com.drishtiguard.events.service;

import com.drishtiguard.events.api.dto.EventDetailDto;
import com.drishtiguard.events.api.dto.EventListResponse;
import com.drishtiguard.events.api.dto.EventSummaryDto;
import com.drishtiguard.events.domain.Event;
import com.drishtiguard.events.repository.EventRepository;
import com.drishtiguard.events.repository.EventSpecifications;
import com.drishtiguard.events.storage.SnapshotUrlService;
import com.drishtiguard.events.storage.SnapshotUrlService.PresignedSnapshot;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.stereotype.Service;

@Service
public class EventService {

    private final EventRepository eventRepository;
    private final SnapshotUrlService snapshotUrlService;

    public EventService(EventRepository eventRepository, SnapshotUrlService snapshotUrlService) {
        this.eventRepository = eventRepository;
        this.snapshotUrlService = snapshotUrlService;
    }

    public EventListResponse listEvents(String cameraId, String type, Instant from, Instant to, String cursor, int limit) {
        PageCursor decoded = cursor == null ? null : PageCursor.decode(cursor);
        Instant cursorCapturedAt = decoded == null ? null : decoded.capturedAt();
        UUID cursorId = decoded == null ? null : decoded.id();

        Specification<Event> spec = EventSpecifications.filter(cameraId, type, from, to, cursorCapturedAt, cursorId);
        Sort sort = Sort.by(Sort.Direction.DESC, "capturedAt").and(Sort.by(Sort.Direction.DESC, "id"));

        // Fetch one extra row so we can tell "there is a next page" from "this was the last row".
        List<Event> rows = eventRepository.findAll(spec, PageRequest.of(0, limit + 1, sort)).getContent();

        boolean hasNext = rows.size() > limit;
        List<Event> page = hasNext ? rows.subList(0, limit) : rows;

        String nextCursor = null;
        if (hasNext) {
            Event last = page.get(page.size() - 1);
            nextCursor = new PageCursor(last.getCapturedAt(), last.getId()).encode();
        }

        List<EventSummaryDto> items = page.stream().map(EventSummaryDto::from).toList();
        return new EventListResponse(items, nextCursor);
    }

    public Optional<EventDetailDto> getEvent(UUID id) {
        return eventRepository.findById(id).map(this::toDetail);
    }

    private EventDetailDto toDetail(Event e) {
        PresignedSnapshot snapshot = snapshotUrlService.presign(e.getSnapshotKey());
        return new EventDetailDto(
                e.getId(),
                e.getCameraId(),
                e.getType(),
                e.getConfidence(),
                e.getBbox(),
                e.getSnapshotKey(),
                snapshot.url(),
                snapshot.expiresAt(),
                e.getCapturedAt(),
                e.getDetectedAt());
    }
}
