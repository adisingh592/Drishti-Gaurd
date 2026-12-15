package com.drishtiguard.events.repository;

import com.drishtiguard.events.domain.Event;
import jakarta.persistence.criteria.Predicate;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.domain.Specification;

/** Builds the WHERE clause for EventRepository's filtered, keyset-paginated query. */
public final class EventSpecifications {

    private EventSpecifications() {}

    public static Specification<Event> filter(
            String cameraId, String type, Instant from, Instant to, Instant cursorCapturedAt, UUID cursorId) {
        return (root, query, cb) -> {
            List<Predicate> predicates = new ArrayList<>();
            if (cameraId != null) {
                predicates.add(cb.equal(root.get("cameraId"), cameraId));
            }
            if (type != null) {
                predicates.add(cb.equal(root.get("type"), type));
            }
            if (from != null) {
                predicates.add(cb.greaterThanOrEqualTo(root.get("capturedAt"), from));
            }
            if (to != null) {
                predicates.add(cb.lessThanOrEqualTo(root.get("capturedAt"), to));
            }
            if (cursorCapturedAt != null) {
                Predicate strictlyOlder = cb.lessThan(root.get("capturedAt"), cursorCapturedAt);
                Predicate sameInstantButLowerId =
                        cb.and(cb.equal(root.get("capturedAt"), cursorCapturedAt), cb.lessThan(root.get("id"), cursorId));
                predicates.add(cb.or(strictlyOlder, sameInstantButLowerId));
            }
            return cb.and(predicates.toArray(new Predicate[0]));
        };
    }
}
