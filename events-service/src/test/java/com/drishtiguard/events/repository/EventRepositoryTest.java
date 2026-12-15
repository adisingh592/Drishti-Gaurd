package com.drishtiguard.events.repository;

import static org.assertj.core.api.Assertions.assertThat;

import com.drishtiguard.events.domain.Event;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase.Replace;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

/**
 * Exercises EventRepository's keyset pagination and filters against a real
 * Postgres (Testcontainers), the same engine production runs on — this is
 * exactly the kind of logic (JSONB casts, native ON CONFLICT, ORDER BY
 * matching an index) that an in-memory database can silently get wrong.
 */
@DataJpaTest
@AutoConfigureTestDatabase(replace = Replace.NONE)
@Testcontainers
class EventRepositoryTest {

    @Container
    @ServiceConnection
    static PostgreSQLContainer<?> postgres = new PostgreSQLContainer<>("postgres:16");

    @Autowired
    private EventRepository eventRepository;

    @Autowired
    private CameraRepository cameraRepository;

    private Instant base;

    @BeforeEach
    void setUp() {
        cameraRepository.upsertLastSeen("cam1", Instant.now());
        cameraRepository.upsertLastSeen("cam2", Instant.now());
        base = Instant.now().truncatedTo(ChronoUnit.MILLIS);
    }

    @Test
    void findPage_filtersByCameraIdAndType() {
        insertEvent("cam1", "Person", base);
        insertEvent("cam1", "Gun", base.plusSeconds(1));
        insertEvent("cam2", "Person", base.plusSeconds(2));

        List<Event> cam1Only = findPage("cam1", null, null, null, null, null, 10);
        assertThat(cam1Only).extracting(Event::getCameraId).containsOnly("cam1");

        List<Event> personOnly = findPage(null, "Person", null, null, null, null, 10);
        assertThat(personOnly).extracting(Event::getType).containsOnly("Person");
    }

    @Test
    void findPage_ordersNewestFirst_andKeysetCursorSkipsAlreadySeenRows() {
        UUID first = insertEvent("cam1", "Person", base);
        UUID second = insertEvent("cam1", "Person", base.plusSeconds(10));
        UUID third = insertEvent("cam1", "Person", base.plusSeconds(20));

        List<Event> page1 = findPage(null, null, null, null, null, null, 2);
        assertThat(page1).extracting(Event::getId).containsExactly(third, second);

        Event lastOfPage1 = page1.get(page1.size() - 1);
        List<Event> page2 =
                findPage(null, null, null, null, lastOfPage1.getCapturedAt(), lastOfPage1.getId(), 2);
        assertThat(page2).extracting(Event::getId).containsExactly(first);
    }

    @Test
    void findPage_filtersByCapturedAtRange() {
        insertEvent("cam1", "Person", base);
        insertEvent("cam1", "Person", base.plusSeconds(100));

        List<Event> inRange = findPage(null, null, base.minusSeconds(1), base.plusSeconds(1), null, null, 10);
        assertThat(inRange).hasSize(1);
        assertThat(inRange.get(0).getCapturedAt()).isEqualTo(base);
    }

    private UUID insertEvent(String cameraId, String type, Instant capturedAt) {
        UUID id = UUID.randomUUID();
        eventRepository.insertIfAbsent(
                id, cameraId, type, 0.9, "[1,2,3,4]", cameraId + "/0/" + id + ".jpg", capturedAt, capturedAt);
        return id;
    }

    private List<Event> findPage(
            String cameraId, String type, Instant from, Instant to, Instant cursorCapturedAt, UUID cursorId, int limit) {
        Sort sort = Sort.by(Sort.Direction.DESC, "capturedAt").and(Sort.by(Sort.Direction.DESC, "id"));
        return eventRepository
                .findAll(
                        EventSpecifications.filter(cameraId, type, from, to, cursorCapturedAt, cursorId),
                        PageRequest.of(0, limit, sort))
                .getContent();
    }
}
