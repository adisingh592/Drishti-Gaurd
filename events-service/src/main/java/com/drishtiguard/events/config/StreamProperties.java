package com.drishtiguard.events.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "drishti.streams")
public class StreamProperties {

    private String detectionsStream = "detections";
    private String consumerGroup = "events-service";
    private String consumerName = "events-service-1";

    public String getDetectionsStream() {
        return detectionsStream;
    }

    public void setDetectionsStream(String detectionsStream) {
        this.detectionsStream = detectionsStream;
    }

    public String getConsumerGroup() {
        return consumerGroup;
    }

    public void setConsumerGroup(String consumerGroup) {
        this.consumerGroup = consumerGroup;
    }

    public String getConsumerName() {
        return consumerName;
    }

    public void setConsumerName(String consumerName) {
        this.consumerName = consumerName;
    }
}
