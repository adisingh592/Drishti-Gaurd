package com.drishtiguard.events.consumer;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;

import com.drishtiguard.events.api.dto.EventSummaryDto;
import com.drishtiguard.events.config.StreamProperties;
import com.drishtiguard.events.repository.CameraRepository;
import com.drishtiguard.events.repository.EventRepository;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.time.Instant;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase.Replace;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.data.redis.connection.stream.MapRecord;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.messaging.simp.SimpMessagingTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

/**
 * Verifies the exact behaviour Phase 2 asks for: redelivering the same
 * "detections" message (as Redis Streams' at-least-once delivery can do after
 * a crash-before-ack) must save the event once, not twice, and must not
 * broadcast the redelivered duplicate to WebSocket subscribers a second time.
 * Redis itself is mocked here — the thing under test is the save path against
 * a real Postgres, not Redis's own retry mechanics (covered on the Python side).
 */
@DataJpaTest
@AutoConfigureTestDatabase(replace = Replace.NONE)
@Testcontainers
class DetectionStreamListenerTest {

    @Container
    @ServiceConnection
    static PostgreSQLContainer<?> postgres = new PostgreSQLContainer<>("postgres:16");

    @Autowired
    private EventRepository eventRepository;

    @Autowired
    private CameraRepository cameraRepository;

    @Test
    void sameMessageDeliveredTwice_savesOneRow_andBroadcastsOnce() {
        StringRedisTemplate redisTemplate = mock(StringRedisTemplate.class, org.mockito.Answers.RETURNS_DEEP_STUBS);
        SimpMessagingTemplate messagingTemplate = mock(SimpMessagingTemplate.class);
        StreamProperties streamProperties = new StreamProperties();

        DetectionStreamListener listener = new DetectionStreamListener(
                cameraRepository,
                eventRepository,
                redisTemplate,
                messagingTemplate,
                streamProperties,
                new SimpleMeterRegistry());

        MapRecord<String, String, String> message = detectionRecord();

        listener.onMessage(message);
        listener.onMessage(message); // redelivery of the exact same message

        assertThat(eventRepository.count()).isEqualTo(1);
        verify(messagingTemplate, times(1)).convertAndSend(eq("/topic/alerts"), any(EventSummaryDto.class));
    }

    private MapRecord<String, String, String> detectionRecord() {
        long now = Instant.now().toEpochMilli();
        Map<String, String> fields = Map.of(
                "event_id", UUID.randomUUID().toString(),
                "camera_id", "cam1",
                "type", "Person",
                "confidence", "0.87",
                "bbox", "[10,20,30,40]",
                "snapshot_key", "cam1/42/snapshot.jpg",
                "captured_at", String.valueOf(now),
                "detected_at", String.valueOf(now));
        return MapRecord.create("detections", fields);
    }
}
