"""Entrypoint: `python -m stream.main`.

Scaled with `docker compose up --scale inference-worker=N` — each replica
picks its own consumer name (CONSUMER_NAME, default host:pid) and joins the
same "yolo-workers" consumer group, so Redis fans work out across them.
"""

from __future__ import annotations

import logging
import signal

import redis

from app.services.pipeline import get_detector
from stream.config import load_stream_config
from stream.consumer import StreamConsumer
from stream.storage import SnapshotStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
logger = logging.getLogger("drishti.stream.main")


def main() -> None:
    config = load_stream_config()
    # NOTE: decode_responses is deliberately left at its default (False) — the
    # "frames" stream carries raw JPEG bytes in a field, which decode_responses=True
    # would try (and fail) to decode as UTF-8.
    redis_client = redis.from_url(config.redis_url)

    detector = get_detector()  # reuses the exact Master Engine / YOLO code the FastAPI app uses
    snapshot_store = SnapshotStore(config)
    consumer = StreamConsumer(redis_client, detector, snapshot_store, config)

    def handle_signal(signum, _frame) -> None:
        logger.info("received signal %s, stopping after the current batch", signum)
        consumer.stop()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    consumer.run()


if __name__ == "__main__":
    main()
