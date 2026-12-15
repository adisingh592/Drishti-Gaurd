package com.drishtiguard.events.storage;

import com.drishtiguard.events.config.StorageProperties;
import java.time.Duration;
import java.time.Instant;
import org.springframework.stereotype.Service;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.presigner.model.GetObjectPresignRequest;

@Service
public class SnapshotUrlService {

    private final S3Presigner presigner;
    private final StorageProperties storageProperties;

    public SnapshotUrlService(S3Presigner presigner, StorageProperties storageProperties) {
        this.presigner = presigner;
        this.storageProperties = storageProperties;
    }

    /** A pre-signed GET URL for a snapshot key, valid for drishti.storage.presigned-url-ttl-minutes. */
    public PresignedSnapshot presign(String snapshotKey) {
        Duration ttl = Duration.ofMinutes(storageProperties.getPresignedUrlTtlMinutes());

        GetObjectRequest getObjectRequest =
                GetObjectRequest.builder().bucket(storageProperties.getBucket()).key(snapshotKey).build();

        GetObjectPresignRequest presignRequest =
                GetObjectPresignRequest.builder().signatureDuration(ttl).getObjectRequest(getObjectRequest).build();

        String url = presigner.presignGetObject(presignRequest).url().toString();
        return new PresignedSnapshot(url, Instant.now().plus(ttl));
    }

    public record PresignedSnapshot(String url, Instant expiresAt) {}
}
