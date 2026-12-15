package com.drishtiguard.events.consumer;

import com.drishtiguard.events.api.dto.EventSummaryDto;
import com.drishtiguard.events.config.StreamProperties;
import com.drishtiguard.events.domain.Event;
import com.drishtiguard.events.repository.CameraRepository;
import com.drishtiguard.events.repository.EventRepository;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Duration;
import java.time.Instant;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.connection.stream.MapRecord;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.stream.StreamListener;
import org.springframework.messaging.simp.SimpMessagingTemplate;
import org.springframework.stereotype.Component;

/**
 * Reads the "detections" stream as consumer group "events-service". For each
 * message: upsert the camera, insert the event (a no-op if we've already seen
 * this event_id), broadcast to WebSocket subscribers only when the insert was
 * genuinely new, then XACK.
 *
 * <p>Acking happens last and only on success. If anything above throws, the
 * exception propagates out of {@link #onMessage}, Spring's container logs it
 * and moves on, and the message is left unacked in the group's pending list —
 * the same at-least-once contract the Python stream consumer uses: a crash
 * mid-processing means reprocessing, never silent loss.
 */
@Component
public class DetectionStreamListener implements StreamListener<String, MapRecord<String, String, String>> {

    private static final Logger log = LoggerFactory.getLogger(DetectionStreamListener.class);

    private final CameraRepository cameraRepository;
    private final EventRepository eventRepository;
    private final StringRedisTemplate redisTemplate;
    private final SimpMessagingTemplate messagingTemplate;
    private final StreamProperties streamProperties;
    private final MeterRegistry meterRegistry;

    public DetectionStreamListener(
            CameraRepository cameraRepository,
            EventRepository eventRepository,
            StringRedisTemplate redisTemplate,
            SimpMessagingTemplate messagingTemplate,
            StreamProperties streamProperties,
            MeterRegistry meterRegistry) {
        this.cameraRepository = cameraRepository;
        this.eventRepository = eventRepository;
        this.redisTemplate = redisTemplate;
        this.messagingTemplate = messagingTemplate;
        this.streamProperties = streamProperties;
        this.meterRegistry = meterRegistry;
    }

    @Override
    public void onMessage(MapRecord<String, String, String> message) {
        DetectionMessage detection = DetectionMessage.from(message.getValue());

        cameraRepository.upsertLastSeen(detection.cameraId(), Instant.now());

        int inserted = eventRepository.insertIfAbsent(
                detection.eventId(),
                detection.cameraId(),
                detection.type(),
                detection.confidence(),
                detection.bbox(),
                detection.snapshotKey(),
                detection.capturedAt(),
                detection.detectedAt());

        if (inserted == 1) {
            recordSaveLatency(detection.detectedAt());
            broadcast(detection);
        } else {
            log.debug("Duplicate detection {} redelivered — skipping broadcast, already saved", detection.eventId());
        }

        redisTemplate.opsForStream().acknowledge(streamProperties.getConsumerGroup(), message);
    }

    private void recordSaveLatency(Instant detectedAt) {
        meterRegistry.timer("drishti.events.detection_to_saved_latency").record(Duration.between(detectedAt, Instant.now()));
    }

    private void broadcast(DetectionMessage detection) {
        Event event = new Event(
                detection.eventId(),
                detection.cameraId(),
                detection.type(),
                detection.confidence(),
                detection.bbox(),
                detection.snapshotKey(),
                detection.capturedAt(),
                detection.detectedAt());
        messagingTemplate.convertAndSend("/topic/alerts", EventSummaryDto.from(event));
    }
}
