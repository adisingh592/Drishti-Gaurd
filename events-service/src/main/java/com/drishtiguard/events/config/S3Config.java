package com.drishtiguard.events.config;

import java.net.URI;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import software.amazon.awssdk.auth.credentials.AwsBasicCredentials;
import software.amazon.awssdk.auth.credentials.StaticCredentialsProvider;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.S3ClientBuilder;
import software.amazon.awssdk.services.s3.S3Configuration;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;

/**
 * One S3Client/S3Presigner pair, pointed at either MinIO (local/dev — set
 * drishti.storage.endpoint) or real AWS S3 (production — leave it unset, so
 * the SDK falls back to its normal endpoint + credential resolution).
 */
@Configuration
@EnableConfigurationProperties(StorageProperties.class)
public class S3Config {

    @Bean
    public S3Client s3Client(StorageProperties props) {
        var builder = S3Client.builder().region(Region.of(props.getRegion()));
        applyMinioOverrides(builder, props, props.getEndpoint());
        return builder.build();
    }

    @Bean
    public S3Presigner s3Presigner(StorageProperties props) {
        var builder = S3Presigner.builder().region(Region.of(props.getRegion()));
        // Presigned URLs are handed to a browser, not used by this service's own
        // calls, so they need the browser-reachable endpoint, not the internal one.
        applyMinioOverrides(builder, props, props.getEffectivePublicEndpoint());
        return builder.build();
    }

    private void applyMinioOverrides(Object builder, StorageProperties props, String endpoint) {
        if (!props.hasCustomEndpoint()) {
            return;
        }
        var credentials =
                StaticCredentialsProvider.create(AwsBasicCredentials.create(props.getAccessKey(), props.getSecretKey()));
        // MinIO needs path-style addressing (http://host:port/bucket/key) rather
        // than AWS's virtual-hosted style (http://bucket.host/key).
        var pathStyleConfig = S3Configuration.builder().pathStyleAccessEnabled(true).build();
        switch (builder) {
            case S3ClientBuilder b ->
                    b.endpointOverride(URI.create(endpoint))
                            .credentialsProvider(credentials)
                            .serviceConfiguration(pathStyleConfig);
            case S3Presigner.Builder b ->
                    b.endpointOverride(URI.create(endpoint))
                            .credentialsProvider(credentials)
                            .serviceConfiguration(pathStyleConfig);
            default -> throw new IllegalArgumentException("Unsupported builder: " + builder.getClass());
        }
    }
}
