package com.drishtiguard.events.repository;

import com.drishtiguard.events.domain.Camera;
import jakarta.transaction.Transactional;
import java.time.Instant;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

@Repository
public interface CameraRepository extends JpaRepository<Camera, String> {

    /**
     * Creates the camera on first sight, or just bumps last_seen_at if it's
     * already known. Runs before the event insert in the same transaction so
     * the event's camera_id foreign key is always satisfied.
     */
    @Modifying
    @Transactional
    @Query(
            value =
                    """
                    INSERT INTO cameras (id, status, last_seen_at)
                    VALUES (:id, 'active', :seenAt)
                    ON CONFLICT (id) DO UPDATE SET last_seen_at = EXCLUDED.last_seen_at
                    """,
            nativeQuery = true)
    void upsertLastSeen(@Param("id") String id, @Param("seenAt") Instant seenAt);
}
