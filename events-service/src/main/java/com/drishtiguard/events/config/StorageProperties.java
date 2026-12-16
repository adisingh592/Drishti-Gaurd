package com.drishtiguard.events.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "drishti.storage")
public class StorageProperties {

    /** Empty/unset -> real AWS S3 defaults; set -> MinIO (or any S3-compatible endpoint). */
    private String endpoint;

    /**
     * The endpoint a browser can actually reach to download a presigned snapshot
     * URL. Inside Docker, {@code endpoint} is the container-network hostname
     * (e.g. http://minio:9000), which only this service can resolve — a browser
     * on the host needs the published port instead (e.g. http://localhost:9000).
     * Falls back to {@code endpoint} when unset, so production (real S3) is
     * unaffected.
     */
    private String publicEndpoint;

    private String accessKey;
    private String secretKey;
    private String bucket;
    private String region = "us-east-1";
    private int presignedUrlTtlMinutes = 10;

    public String getEndpoint() {
        return endpoint;
    }

    public void setEndpoint(String endpoint) {
        this.endpoint = endpoint;
    }

    public String getPublicEndpoint() {
        return publicEndpoint;
    }

    public void setPublicEndpoint(String publicEndpoint) {
        this.publicEndpoint = publicEndpoint;
    }

    String getEffectivePublicEndpoint() {
        return (publicEndpoint != null && !publicEndpoint.isBlank()) ? publicEndpoint : endpoint;
    }

    public String getAccessKey() {
        return accessKey;
    }

    public void setAccessKey(String accessKey) {
        this.accessKey = accessKey;
    }

    public String getSecretKey() {
        return secretKey;
    }

    public void setSecretKey(String secretKey) {
        this.secretKey = secretKey;
    }

    public String getBucket() {
        return bucket;
    }

    public void setBucket(String bucket) {
        this.bucket = bucket;
    }

    public String getRegion() {
        return region;
    }

    public void setRegion(String region) {
        this.region = region;
    }

    public int getPresignedUrlTtlMinutes() {
        return presignedUrlTtlMinutes;
    }

    public void setPresignedUrlTtlMinutes(int presignedUrlTtlMinutes) {
        this.presignedUrlTtlMinutes = presignedUrlTtlMinutes;
    }

    boolean hasCustomEndpoint() {
        return endpoint != null && !endpoint.isBlank();
    }
}
