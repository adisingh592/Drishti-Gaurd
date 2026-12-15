package com.drishtiguard.events.repository;

import com.drishtiguard.events.domain.Event;
import jakarta.transaction.Transactional;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

/**
 * {@link JpaSpecificationExecutor} backs the filtered, keyset-paginated list
 * query (see {@link EventSpecifications}) — a plain {@code @Query} with
 * {@code (:param IS NULL OR ...)} branches for each optional filter looks
 * simpler, but PostgreSQL's JDBC driver cannot infer a bind parameter's type
 * from an "IS NULL" check alone and rejects the query ("could not determine
 * data type of parameter"); a Specification just omits an absent filter from
 * the WHERE clause entirely instead of binding it as SQL NULL.
 */
@Repository
public interface EventRepository extends JpaRepository<Event, UUID>, JpaSpecificationExecutor<Event> {

    /**
     * Inserts a new event, or does nothing if its id (the detection's own
     * event_id) already exists. This is what makes reprocessing the same
     * Redis Streams message — expected under at-least-once delivery — safe:
     * the second attempt silently becomes a no-op instead of a duplicate row
     * or a constraint-violation exception.
     *
     * @return 1 if a row was actually inserted, 0 if it was already there.
     */
    @Modifying
    @Transactional
    @Query(
            value =
                    """
                    INSERT INTO events (id, camera_id, type, confidence, bbox, snapshot_key, captured_at, detected_at)
                    VALUES (:id, :cameraId, :type, :confidence, CAST(:bbox AS jsonb), :snapshotKey, :capturedAt, :detectedAt)
                    ON CONFLICT (id) DO NOTHING
                    """,
            nativeQuery = true)
    int insertIfAbsent(
            @Param("id") UUID id,
            @Param("cameraId") String cameraId,
            @Param("type") String type,
            @Param("confidence") double confidence,
            @Param("bbox") String bbox,
            @Param("snapshotKey") String snapshotKey,
            @Param("capturedAt") Instant capturedAt,
            @Param("detectedAt") Instant detectedAt);

    /** Both bounds are always supplied by the caller — see StatsService — so there's no optional-null-parameter issue here. */
    @Query(
            """
            SELECT e.type, COUNT(e) FROM Event e
            WHERE e.capturedAt >= :from AND e.capturedAt <= :to
            GROUP BY e.type
            """)
    List<Object[]> countByType(@Param("from") Instant from, @Param("to") Instant to);

    @Query(
            """
            SELECT e.cameraId, COUNT(e) FROM Event e
            WHERE e.capturedAt >= :from AND e.capturedAt <= :to
            GROUP BY e.cameraId
            """)
    List<Object[]> countByCamera(@Param("from") Instant from, @Param("to") Instant to);
}
