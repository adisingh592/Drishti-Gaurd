package com.drishtiguard.events.config;

import com.drishtiguard.events.consumer.DetectionStreamListener;
import java.time.Duration;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.connection.RedisConnection;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.data.redis.connection.stream.MapRecord;
import org.springframework.data.redis.connection.stream.ReadOffset;
import org.springframework.data.redis.connection.stream.StreamOffset;
import org.springframework.data.redis.stream.StreamMessageListenerContainer;
import org.springframework.data.redis.stream.StreamMessageListenerContainer.StreamMessageListenerContainerOptions;
import org.springframework.data.redis.connection.stream.Consumer;

@Configuration
@EnableConfigurationProperties(StreamProperties.class)
public class RedisConfig {

    private static final Logger log = LoggerFactory.getLogger(RedisConfig.class);

    @Bean
    public StreamMessageListenerContainer<String, MapRecord<String, String, String>> streamMessageListenerContainer(
            RedisConnectionFactory connectionFactory,
            StreamProperties streamProperties,
            DetectionStreamListener detectionStreamListener) {

        ensureConsumerGroup(connectionFactory, streamProperties);

        StreamMessageListenerContainerOptions<String, MapRecord<String, String, String>> options =
                StreamMessageListenerContainerOptions.builder()
                        .pollTimeout(Duration.ofSeconds(2))
                        .build();

        StreamMessageListenerContainer<String, MapRecord<String, String, String>> container =
                StreamMessageListenerContainer.create(connectionFactory, options);

        container.receive(
                Consumer.from(streamProperties.getConsumerGroup(), streamProperties.getConsumerName()),
                StreamOffset.create(streamProperties.getDetectionsStream(), ReadOffset.lastConsumed()),
                detectionStreamListener);

        container.start();
        return container;
    }

    /**
     * Creates the "events-service" consumer group on the "detections" stream the
     * first time this service starts (MKSTREAM so it also creates the stream if
     * no inference worker has written to it yet). Safe to call on every startup:
     * Redis rejects a duplicate group with BUSYGROUP, which we just ignore —
     * the same idea as {@code ensure_group()} in the Python stream consumer.
     */
    private void ensureConsumerGroup(RedisConnectionFactory connectionFactory, StreamProperties props) {
        try (RedisConnection connection = connectionFactory.getConnection()) {
            connection.streamCommands()
                    .xGroupCreate(props.getDetectionsStream().getBytes(), props.getConsumerGroup(), ReadOffset.from("0"), true);
        } catch (Exception e) {
            if (isBusyGroup(e)) {
                log.debug("Consumer group '{}' already exists on stream '{}'", props.getConsumerGroup(), props.getDetectionsStream());
            } else {
                throw e;
            }
        }
    }

    // Spring wraps the real Lettuce error in a RedisSystemException whose own
    // message is just "Error in execution" — BUSYGROUP only shows up on the
    // nested cause, so it has to be checked across the whole chain.
    private boolean isBusyGroup(Throwable e) {
        for (Throwable t = e; t != null; t = t.getCause()) {
            if (t.getMessage() != null && t.getMessage().contains("BUSYGROUP")) {
                return true;
            }
        }
        return false;
    }
}
