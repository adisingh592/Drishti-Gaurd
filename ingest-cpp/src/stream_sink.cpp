#include "ingest/stream_sink.hpp"

#include <sw/redis++/redis++.h>

namespace ingest {

struct RedisStreamSink::Impl {
  explicit Impl(const std::string& url) : redis(url) {}
  sw::redis::Redis redis;
};

RedisStreamSink::RedisStreamSink(const std::string& redis_url) : impl_(std::make_unique<Impl>(redis_url)) {}

RedisStreamSink::~RedisStreamSink() = default;

void RedisStreamSink::xadd(const std::string& stream, long long maxlen,
                            const std::vector<std::pair<std::string, std::string>>& fields) {
  // "*" lets Redis assign the entry id; approximate (true) MAXLEN trimming
  // matches the Python reader's XADD, so Redis trims in cheap big chunks
  // instead of scanning/trimming exactly on every write.
  impl_->redis.xadd(stream, "*", fields.begin(), fields.end(), maxlen, /*approx=*/true);
}

}  // namespace ingest
